"""Run only via lab.py follow in a newly seeded local QA database."""

from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import json, sys, threading, datetime, subprocess as sp, hashlib
from concurrent.futures import ThreadPoolExecutor
from office_client import Client, sql, key, pin, passed, results

out = Path(sys.argv[1])
out.mkdir()


def write(name, obj):
    p = out / (name + ".json")
    assert not p.exists()
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", "utf8")


def plus(day, k):
    return str(datetime.date.fromisoformat(day) + datetime.timedelta(days=k))


def sha(v):
    return hashlib.sha256(
        json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")
    ).hexdigest()


def head(s):
    return "acts/" + s["source"]["act"]


def doc(s):
    return "dossiers/" + s["source"]["caseId"]


def cmd(action, track, **data):
    return dict(action=action, track=track, data=data)


def read(who, s):
    r = who.req("GET", head(s) + "/flow")
    v = r.json()
    assert v["etag"] == r.headers["ETag"] and v["sourceSha"] == sha(v["source"])
    return v


def put(who, s, action, track, expect=200, **data):
    path = {"registration": "register", "fiscal": "fiscal/situation-h"}.get(track, "publication")
    r = who.send("POST", head(s) + "/" + path, cmd(action, track, **data), expect, tag=s["etag"])
    if expect != 200:
        return r
    v = read(who, s)
    assert (
        v["seq"] == s["seq"] + 1 == r["seq"]
        and r["eventSha"] == v["last"]
        and r["stage"] == v["stage"]
        and r["tag"] == v["etag"]
    )
    return v


def archive(who, s, on=True, expect=200):
    return who.post(
        doc(s) + "/archive", {"archived": on, "generation": who.get(doc(s))["generation"]}, expect
    )


def holdings(who, x):
    return {c["source"]["ref"][-4:]: c for c in who.get("flow")["items"]}[x]


def series(who, kind, e=200, **kwargs):
    q = {"from": t, "to": t, "kind": kind, **kwargs}
    p = who.post("flow/period", q, e)
    if e == 200:
        assert p["sha"] == sha({k: x for k, x in p.items() if k != "sha"}) and p["count"] == len(p["rows"])
    return p


a, b, v, r, x, xv, a2 = [
    Client(s)
    for s in (
        "oran.writer",
        "oran.writer2",
        "oran.reviewer",
        "oran.reader",
        "tlemcen.writer",
        "tlemcen.reviewer",
        "oran.writer",
    )
]
Client().get("flow", 401)
items = a.get("flow")["items"]
assert len(items) == 12 and sum(not j["archived"] for j in items) == 11
by = {j["source"]["ref"][-4:]: read(a, j) for j in items}
s = by["0002"]
t = s["today"]
due = plus(t, 7)
y = plus(t, -1)
reg = "registration"
fis = "fiscal"
p = head(s) + "/register"
ws = head(s) + "/fiscal/situation-h"
origin = s
assert (
    s["source"]["state"] == "approved"
    and s["stage"] == "ready"
    and s["source"]["ledger"]["paid"] == "34732500"
    and sum(j["stage"] == "ready" for j in items) == 1
)
base = {"due": due, "channels": ["chahr", "nrg", "press"], "checked": True}
start = cmd("open", reg, **base)
begin = key()
assert (
    "posting" in by["0014"]["holds"]
    and by["0005"]["holds"] == ["balance", "pending"]
    and set(by["0006"]["holds"]) == {"approval", "balance", "pending"}
)
passed("Eleven active contracts and one archived; only the fully paid approved case 0002 is eligible")
r.get("flow", 403)
r.get(head(s) + "/flow", 403)
r.get(ws, 403)
series(r, "publication", 403)
x.get(head(s) + "/flow", 404)
x.send("POST", p, start, 404, tag=s["etag"])
r.send("POST", p, start, 403, tag=s["etag"])
assert len(x.get("flow")["items"]) == 2
passed("Authentication, reader denial and office separation for board, file, sheet and command")
for label in ("0001", "0003", "0005", "0006", "0007", "0014"):
    m = by[label]
    put(a, m, "open", reg, 409, **base)
assert sql("select count(*) from ax.filings") == "0"
a.get(ws, 409)
passed("Missing approval, proof, posting, outstanding amount, pending instrument and archive stop opening")
for k, tag, expect in [
    (False, s["etag"], 400),
    (key(), None, 428),
    (key(), "wrong", 400),
    (key(), '"fl1.X"', 412),
]:
    a.send("POST", p, start, expect, tag=tag, k=k)
for f in ["actor", "office", "memberId"]:
    a.send("POST", p, {**start, f: "writer"}, 422, tag=s["etag"])
v.send("POST", p, start, 403, tag=s["etag"])
a.send("POST", head(s) + "/publication", start, 422, tag=s["etag"])
passed("Required retry key and If-Match (400/428/412); identity overrides, wrong roles and routes refused")
for patch in [
    {"channels": []},
    {"channels": ["press"]},
    {"channels": ["chahr", "chahr"]},
    {"channels": ["chahr", "press", "nrg"]},
    {"due": "2026-02-29"},
    {"due": y},
    {"due": plus(t, 367)},
    {"checked": False},
    {"paid": "1"},
]:
    put(a, s, "open", reg, 422, **{**base, **patch})
assert read(a, s) == s
passed(
    "Manual planning only: validated channels, consent, civil dates, horizon and immutable monetary inputs"
)


def race(pairs):
    bar = threading.Barrier(2)

    def post(i):
        who, tag, path, data, k = pairs[i]
        bar.wait(timeout=5)
        return who.req("POST", path, data, (200, 409, 412), tag=tag, k=k, second=i == 1)

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(post, [0, 1]))


responses = race([(actor, s["etag"], p, start, begin) for actor in (a, a2)])
assert all(res.status_code == 200 for res in responses) and responses[0].json() == responses[1].json()
s = read(a, s)
assert s["seq"] == 1 and s["stage"] == "registration"
assert (
    a.send("POST", p, cmd("open", reg, **{**base, "due": t}), 409, k=begin, tag=origin["etag"])["code"]
    == "KEY_REUSE"
)
passed("Two HTTP servers, same user and same key create one filing and one repeatable receipt")
v.post(doc(s) + "/assignments", dict(member="writer", allow=False))
a.get(head(s) + "/flow", 404)
a.send("POST", p, start, 404, tag=origin["etag"], k=begin)
assert not any(f["source"]["caseId"] == s["source"]["caseId"] for f in a.get("flow")["items"])
v.post(doc(s) + "/assignments", dict(member="writer", allow=True))
assert a.send("POST", p, start, tag=origin["etag"], k=begin) == responses[0].json()
passed("Current assignment is enforced before replay; restoring assignment restores the same response")
assert archive(a, s, True, 409)["code"] == "FLOW_OPEN"
for action, track, fields in [
    ("verify", reg, {"checked": True, "due": t}),
    ("record", reg, dict(day=t, ref="SIM-FI-003", index="11", due=t)),
    ("file", "press", dict(day=t, ref="SIM-PP-003", desk="تدريب الهيئة", due=t)),
    ("draft", fis, dict(ref="SIM-ZZ-01", checked=True, paperSha="f" * 64, due=t)),
    ("open", reg, base),
]:
    put(v if action == "verify" else a, s, action, track, 409, **fields)
passed("A tracked file cannot be archived, reopened as a duplicate or advanced out of order")
file = dict(day=t, ref="SIM-EN-0002", desk="مصلحة التسجيل التدريبية", due=t)
for patch in [
    {"day": y},
    {"day": plus(t, 1)},
    {"ref": "REAL-98"},
    {"ref": "SIM-FI-أ"},
    {"desk": "=0+1"},
    {"desk": "وهران\u202eفي"},
]:
    put(a, s, "file", reg, 422, **{**file, **patch})
rr = race([(client, s["etag"], p, cmd("file", reg, **file), key()) for client in (a, b)])
assert sorted(z.status_code for z in rr) == [200, 412]
s = read(a, s)
assert s["seq"] == 2
passed("Two distinct concurrent filings serialize on the dossier; the stale writer receives 412")
put(a, s, "returned", reg, 422, reason="  ", day=t, due=t)
s = put(a, s, "returned", reg, reason="إعادة ضبط فهرس العينة", day=t, due=t)
assert s["current"]["slots"][reg]["state"] == "returned" and series(a, reg)["count"] == 0
put(a, s, "file", reg, 409, **file)
s = put(a, s, "file", reg, **{**file, "ref": "SIM-EN-02B"})
assert s["current"]["slots"][reg]["attempts"] == 2 and s["log"][1]["data"]["ref"] == "SIM-EN-0002"
passed("External return requires a reason, retains the first deposit and requires a new reference")
record = dict(day=t, ref="SIM-RG-0201", index="12/6", due=due)
for field, val in [
    ("index", "0"),
    ("index", "2/0"),
    ("index", "-3"),
    ("day", "2024-02-30"),
    ("ref", file["ref"]),
]:
    put(a, s, "record", reg, 409 if field == "ref" else 422, **{**record, field: val})
s = put(a, s, "record", reg, **record)
assert series(a, reg)["count"] == 0
put(a, s, "verify", reg, 403, checked=True, due=due)
put(v, s, "verify", reg, 422, checked=False, due=due)
s = put(v, s, "correct", reg, reason="إعادة التحقق من الفهرس", due=due)
assert s["current"]["slots"][reg]["result"] is None
s = put(a, s, "record", reg, **{**record, "index": "12/9", "ref": "SIM-RG-0202"})
s = put(v, s, "verify", reg, checked=True, due=t)
assert s["stage"] == "publication" and s["jobs"] == base["channels"]
regrows = series(a, reg)
assert (
    regrows["count"] == 1
    and regrows["rows"][0]["index"] == "12/9"
    and regrows["rows"][0]["reference"] == "SIM-RG-0202"
)
passed(
    "Unreviewed results excluded; internal correction preserves the submission, requires a fresh reference and independent review"
)
assert series(a, "publication")["count"] == series(a, fis)["count"] == 0
# Open all three branches before closing any; the last approval alone enables work papers.
for i, k in enumerate(("press", "chahr", "nrg"), 1):
    s = put(b, s, "file", k, day=t, ref=f"SIM-FL-{i}", desk="جهة تدريبية " + str(i), due=t)
assert all(s["current"]["slots"][k]["state"] == "filed" for k in base["channels"])
passed("Independent concurrent land, newspaper and bulletin tracks; no rows on submission alone")
for i, k in enumerate(("chahr", "nrg", "press"), 1):
    s = put(a, s, "record", k, day=t, index=str(220 + i), ref=f"SIM-CO-{i}", due=t)
    if i < 3:
        put(v, s, "verify", k, 422, checked=True, due=t)
        s = put(v, s, "verify", k, checked=True)
        assert s["stage"] == "publication" and s["paperReady"] is None
    else:
        put(v, s, "verify", k, 422, checked=True)
        s = put(v, s, "verify", k, checked=True, due=due)
    assert (
        series(a, k)["count"] == 1 and series(a, "publication")["count"] == i and series(a, fis)["count"] == 0
    )
assert s["stage"] == "worksheet" and len(s["paperReady"]["publications"]) == 3
passed("Only verified channel rows count; the last chosen channel opens a dated preparatory sheet")
assert s["paperReady"]["officialForm"] is False and s["paperReady"]["signature"] is False


def printing(who, m, kind, form, status=200, seq=None):
    name = head(m) + f"/flow/prints/{m['seq'] if seq is None else seq}/{kind}/{form}"
    res = who.req("GET", name, expect=status)
    if status == 200:
        want = {
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "zip": "application/zip",
            "txt": "text/plain",
        }
        assert res.headers["Content-Type"].split(";")[0] == want[form]
        assert res.headers["X-Bytes-SHA256"] == hashlib.sha256(res.content).hexdigest()
        assert (
            res.headers["Content-Disposition"].startswith("attachment;")
            and "no-store" in res.headers["Cache-Control"]
        )
        return res.content
    assert "X-Bytes-SHA256" not in res.headers and "binary" not in res.json()


printing(a, s, "work", "pdf", 409)
printing(v, s, "refs", "txt")
printing(b, s, "refs", "zip", 409, seq=s["seq"] - 1)
printing(b, s, "refs", "png", 422)
printing(r, s, "refs", "pdf", 403)
printing(x, s, "refs", "docx", 404)
passed(
    "Reference copy only after all chosen channels are verified; wrong sequence, extension, role and office refused"
)
prep = dict(ref="SIM-HH-010", paperSha=s["paperReady"]["sha"], due=due, checked=True)
put(a, s, "draft", fis, 412, **{**prep, "paperSha": "0" * 64})
put(a, s, "draft", fis, 422, **{**prep, "taxRate": 1})
a.get(ws, 409)
s = put(b, s, "draft", fis, **prep)
a.get(ws, 409)
assert series(v, fis)["count"] == 0
s = put(v, s, "correct", fis, due=t, reason="تدقيق رمز ورقة التمرين")
assert s["current"]["paper"] is None
put(b, s, "draft", fis, 409, **prep)
s = put(a, s, "draft", fis, **{**prep, "ref": "SIM-HH-011"})
s = put(v, s, "verify", fis, checked=True)
sheet = a.get(ws)
assert s["stage"] == "done" and sheet["paper"] == s["paperReady"] and sheet["workRef"] == "SIM-HH-011"
passed(
    "H preparation has no rate override, no official-form claim, no early reviewed export and a traceable corrected work reference"
)
for name in (reg, "publication", "press", "nrg", "chahr"):
    write("period-" + name, series(a, name))
series(a, "bad", 422)
series(a, reg, 422, to=plus(t, 366))
series(a, reg, 422, to=y)
series(a, reg, 422, **{"from": "2026-02-29"})
assert series(a, fis, **{"from": y, "to": y})["count"] == 0 and series(a, fis, to=plus(t, 365))["count"] == 1
report = series(a, fis)
assert (
    report["count"] == 1
    and report["totals"] == s["source"]["ledger"]["quote"]["amounts"]
    and report["basis"] == "verified-registration-day"
)
passed(
    "366 days inclusive maximum, correct period basis and exact centime totals once per contract, not per channel"
)
write("multi", s)
write("multi-period", report)
write("multi-axf", a.get(head(s) + "/finance/export"))
write("multi-sheet", sheet)


def checkprints(m, label):
    src = (out / (label + ".json")).read_bytes()
    for kind in ("work", "refs"):
        z = printing(v, m, kind, "zip")
        with ZipFile(BytesIO(z)) as bundle:
            assert len(bundle.namelist()) == 5 and bundle.testzip() is None
            trace = json.loads(bundle.read("trace.json"))
            assert (
                trace["trainingOnly"]
                and not trace["signature"]
                and trace["selection"] == kind + ":" + str(m["seq"])
            )
            assert trace["source"]["sha256"] == hashlib.sha256(src).hexdigest()
            assert trace["documents"][0]["entrySha"] == m["last"]
            for form in ("docx", "txt", "pdf"):
                binary = printing(a, m, kind, form)
                (entry,) = [x for x in bundle.namelist() if x.endswith("." + form)]
                assert bundle.read(entry) == binary
                if form == "txt":
                    t = binary.decode("utf8")
                    assert m["last"] in t and m["source"]["ledger"]["tip"] in t and "بلا أثر مالي" in t
                    assert (m["current"]["paper"]["sha"] in t) == (kind == "work")
        (out / (label + "-" + kind + ".zip")).write_bytes(z)


checkprints(s, "multi")
passed(
    "Both bilingual sets match separate PDF, Word and UTF-8 downloads with byte digests, exact source and filing head"
)
assert len(s["log"]) == 21 and s["current"]["paper"]["registration"]["index"] == "12/9"
archive(a, s)
s = read(a, s)
assert s["archived"] and series(a, fis)["rows"][0]["archived"]
put(v, s, "withdraw", reg, 409, reason="دورة تمثيلية")
archive(a, s, False)
s = read(a, s)
assert not s["archived"] and s["stage"] == "done"
passed(
    "Archiving and restoring a completed lab case preserves registrations without reopening its filing history"
)


def create_sale(who, reviewer):
    form = dict(
        type="flat",
        sellers=[dict(kind="person", name="بائع العينة", share="1/1")],
        buyer=dict(kind="person", name="مشترية العينة"),
        price="8500000",
        date="2026-07-01",
        address="إقامة الاختبار",
        city="وهران",
        area="72.50",
        titleNo="SIM-IM-150",
        delivery="2027-07-01",
    )
    did = "dossiers/" + who.post("dossiers", {"form": form}, 201)["id"]
    for name in ("sellerId", "buyerId", "title"):
        who.post(
            did + "/evidence", {"generation": who.get(did)["generation"], "sample": True, "key": name}, 201
        )
    h = who.post(
        did + "/acts", {"generation": who.get(did)["generation"], "templateVersionId": "sale.flat.v1_2"}, 201
    )
    act = "acts/" + h["id"]
    for actor, action in [(who, "submit"), (reviewer, "approve")]:
        h = who.get(act)
        actor.post(
            act + "/reviews",
            {**pin(h), "action": action, "reason": "", "expectedStateVersion": h["stateVersion"]},
        )
    h = who.get(act)
    assert h["state"] == "approved"
    assert who.get(act + "/flow")["holds"] == ["posting"]
    study = who.post(act + "/fees/calculate", {**pin(h), "scheme": "study", "units": 1})["entry"]["data"]
    assert study["calculation"]["totalMinor"] is None

    def post(q, seq):
        return {
            **pin(h),
            "quoteId": q["quoteId"],
            "quoteSha": q["quoteSha"],
            "expectedSeq": seq,
            "confirmTraining": True,
        }

    who.post(act + "/fees/post", post(study, 1), 422)
    q = who.post(act + "/fees/calculate", {**pin(h), "scheme": "lab", "units": 1})["entry"]["data"]
    assert q["calculation"]["totalMinor"] == "31630000"
    who.post(act + "/fees/post", post(q, 2))
    assert who.get(act + "/flow")["holds"] == ["balance"]
    link = {k: q[k] for k in ("quoteId", "quoteSha")}
    who.post(act + "/payments", {**link, "method": "cash", "expectedSeq": 3, "amountMinor": "31630000"})
    res = who.get(act + "/flow")
    assert res["stage"] == "ready"
    return res


fresh = create_sale(a, v)
assert fresh["source"]["ref"].endswith("0015")
assert a.get(doc(fresh))["proofs"]
passed(
    "New sale: intake, three proofs, draft, review and independent approval; study blocked, LAB-B posted, 316300 DZD paid"
)


def short(w, rev, o, mark, first=False):
    o = put(w, o, "open", reg, due=t, channels=["chahr"], checked=True)
    if first:
        err = put(w, o, "file", reg, 409, **file)
        assert err["code"] == "FLOW_REF" and read(w, o) == o
    for j, k in enumerate((reg, "chahr"), 1):
        o = put(w, o, "file", k, day=t, ref=f"SIM-{mark}-X{j}", desk="مكتب التدريب", due=t)
        o = put(w, o, "record", k, day=t, index=str(102 + j), ref=f"SIM-{mark}-Y{j}", due=t)
        o = put(rev, o, "verify", k, checked=True, due=t)
    o = put(w, o, "draft", fis, checked=True, paperSha=o["paperReady"]["sha"], ref=f"SIM-{mark}-H1", due=t)
    return put(rev, o, "verify", fis, checked=True)


fresh = short(a, v, fresh, "OO15", True)
assert fresh["seq"] == 9
archive(a, fresh)
fresh = read(a, fresh)
both = series(v, fis)
assert (
    both["count"] == 2 and both["totals"]["total"] == "66362500" and both["totals"]["price"] == "1785000000"
)
write("new-sale", fresh)
write("new-sale-axf", a.get(head(fresh) + "/finance/export"))
write("new-sale-sheet", a.get(head(fresh) + "/fiscal/situation-h"))
write("two-period", both)
checkprints(fresh, "new-sale")
passed(
    "Read-only archived work and reference copies agree with both authenticated downloads and their own source"
)
passed(
    "Single-channel route through registration, publication, work review and archive; cross-file duplicate deposit rolls back including audit"
)
v.post(doc(s) + "/assignments", dict(member="writer", allow=False))
assert series(a, fis)["count"] == 1 and series(b, fis)["count"] == 2
v.post(doc(s) + "/assignments", dict(member="writer", allow=True))
assert series(a, fis) == both
passed("Period scope changes with assignment, even after approval and archiving")


def reverse(o):
    book = a.get(head(o) + "/finance")
    cash = book["payments"][0]
    quote = book["posted"]
    a.post(head(o) + "/payments/" + cash["paymentId"] + "/events", dict(action="reverse"), 403)
    v.post(
        head(o) + "/payments/" + cash["paymentId"] + "/events",
        dict(
            quoteId=quote["quoteId"],
            quoteSha=quote["quoteSha"],
            action="reverse",
            expectedSeq=book["seq"],
            version=cash["version"],
            reason="تراجع اصطناعي عن سداد سابق",
            evidence="SIM-BK-03",
        ),
    )


old = s
reverse(s)
s = read(a, s)
assert (
    s["drift"]
    and s["stage"] == "stale"
    and s["paperReady"] is None
    and s["current"]["paper"] is not None
    and s["jobs"] == []
)
assert series(a, fis)["count"] == series(a, reg)["count"] == series(a, "publication")["count"] == 1
assert series(a, fis)["totals"]["total"] == "31630000"
a.get(ws, 409)
put(v, old, "withdraw", reg, 412, reason="إيقاف تدريبي")
put(a, s, "open", reg, 409, **base)
assert archive(a, s, True, 409)["code"] == "OPEN_BALANCE"
printing(v, s, "refs", "pdf", 409)
printing(v, s, "work", "docx", 409)
write("drift", s)
write("drift-axf", a.get(head(s) + "/finance/export"))
write("after-period", series(a, fis))
passed(
    "A later financial reversal suppresses reviewed exports and all current rows without deleting previous evidence"
)
put(a, s, "withdraw", reg, 403, reason="تمرين داخلي")
put(v, s, "withdraw", reg, 422, reason=" ")
s = put(v, s, "withdraw", reg, reason="إيقاف التدريب بعد عكس التحصيل")
assert s["stage"] == "blocked" and s["cycles"] == 1
book = a.get(head(s) + "/finance")
quote = book["posted"]
a.post(
    head(s) + "/payments",
    dict(
        quoteId=quote["quoteId"],
        quoteSha=quote["quoteSha"],
        method="cash",
        expectedSeq=book["seq"],
        amountMinor=book["balance"]["total"]["outstanding"],
    ),
)
s = read(a, s)
assert s["stage"] == "ready" and archive(a, s, True, 409)["code"] == "FLOW_OPEN"
s = put(a, s, "open", reg, **base)
assert s["cycles"] == 2 and s["current"]["paper"] is None
assert put(b, s, "file", reg, 409, **file)["code"] == "FLOW_REF"
passed(
    "Only a reviewer may withdraw with a reason; repayment can start a new cycle without recycling references"
)
h = a.get(head(s))
v.post(
    head(s) + "/reviews",
    {**pin(h), "action": "reopen", "expectedStateVersion": h["stateVersion"], "reason": "تمرين تدقيق المرجع"},
)
changed = read(a, s)
assert changed["drift"] and changed["source"]["state"] == "draft"
put(a, changed, "file", reg, 409, **{**file, "ref": "SIM-OP-711"})
for actor, op in [(a, "submit"), (v, "approve")]:
    h = a.get(head(s))
    actor.post(
        head(s) + "/reviews",
        {**pin(h), "action": op, "expectedStateVersion": h["stateVersion"], "reason": ""},
    )
assert read(v, s)["drift"] and not read(v, s)["holds"]
write("reopened", read(v, s))
write("reopened-axf", v.get(head(s) + "/finance/export"))
passed("Reopening invalidates even an unchanged revision; re-approval alone cannot reactivate a stale cycle")
other = create_sale(x, xv)
other = short(x, xv, other, "OO15")
assert other["source"]["office"] == "tlemcen" and series(x, fis)["count"] == 1
assert (
    series(x, fis)["rows"][0]["workRef"] == series(a, fis)["rows"][0]["workRef"]
    and series(x, fis)["rows"][0]["act"] != series(a, fis)["rows"][0]["act"]
)
a.get(head(other) + "/flow", 404)
passed("The second office may use the same synthetic references but cannot see the other history or totals")
# Check actual limited-role selection directly on the disposable cluster; never reach a live database.
counts = sql("select count(*) from ax.filings where office_id='oran'")
assert int(counts) == s["seq"] + fresh["seq"]
assert sql("select count(*) from ax.filings", "ax_limited") == "0"
assert (
    sql("begin;set local ax.office='tlemcen';select count(*) from ax.filings;rollback", "ax_limited") == "9"
)
assert (
    sql("select relrowsecurity and relforcerowsecurity from pg_class where oid='ax.filings'::regclass") == "t"
)
for action in ["UPDATE", "DELETE", "TRUNCATE"]:
    assert sql("select has_table_privilege('ax_limited','ax.filings','" + action + "')") == "f"
for op in ["update ax.filings set seq=seq", "delete from ax.filings"]:
    try:
        sql("begin;set local ax.office='oran';" + op + ";rollback")
    except sp.CalledProcessError as e:
        assert "APPEND_ONLY" in e.stderr
    else:
        raise AssertionError("append only")
passed("PostgreSQL forced tenant policies, no update/delete/truncate grants and immutable event triggers")
assert sql("select count(*) from ax.audit_events where action='FilingRecorded'") == str(int(counts) + 9)
assert sql("select count(distinct command_id) from ax.filings") == str(int(counts) + 9)
passed("Each committed event maps to one command and one audit event; rejected operations left no extras")
write(
    "result",
    dict(
        trainingOnly=True,
        passed=len(results),
        groups=results,
        filings=int(counts) + 9,
        initialContracts=len(items),
        activeContracts=11,
        counts=[len(series(a, m)["rows"]) for m in (reg, "publication", fis)],
        multiLog=old["seq"],
        newSaleLog=fresh["seq"],
    ),
)
print("API PASS", len(results), "groups")
