"""AXF/1 integration: synthetic cases only, checked against a native disposable PG database."""

import hashlib, io, json, threading, subprocess as sp, datetime
from concurrent.futures import ThreadPoolExecutor
from docx import Document
from office_client import Client, sql, root, results, passed, pin, key

qa = root / "qa"
qa.mkdir(exist_ok=True)
a, b, v, r, x = [
    Client(n)
    for n in (
        "oran.writer",
        "oran.writer2",
        "oran.reviewer",
        "oran.reader",
        "tlemcen.writer",
    )
]


def make(who, price="225000", date="2026-07-01"):
    f = dict(
        type="flat",
        sellers=[dict(kind="person", name="بائع التدريب", share="1/1")],
        buyer=dict(kind="person", name="مشترية التدريب"),
        price=price,
        date=date,
        address="إقامة الاختبار",
        city="وهران",
        area="72.50",
        titleNo="LAB-FEE",
        delivery="2027-02-01",
    )
    d = who.post("dossiers", {"form": f}, 201)
    head = who.post(
        "dossiers/" + d["id"] + "/acts",
        {"generation": 1, "templateVersionId": "sale.flat.v1_2"},
        201,
    )
    return "dossiers/" + d["id"], "acts/" + head["id"], head


def quotes(who, path, head, scheme="lab", units=1, expect=200, **kw):
    return who.post(
        path + "/fees/calculate",
        {**pin(head), "scheme": scheme, "units": units, **kw},
        expect,
    )


def post(q, h, n):
    return {
        **pin(h),
        "confirmTraining": True,
        "quoteId": q["quoteId"],
        "quoteSha": q["quoteSha"],
        "expectedSeq": n,
    }


def race(path, body, clients=(a, b), shared=False):
    barrier = threading.Barrier(2)
    one = key()

    def request(i):
        barrier.wait(6)
        return clients[i].req(
            "POST", path, body, (200, 409), k=one if shared else None, second=i == 1
        )

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(request, [0, 1]))


def entry(p):
    return p["entry"]["data"]


def amounts(n):
    state = a.get(act + "/finance")
    assert state["seq"] == n
    port = next(i for i in a.get("finance")["items"] if i["actId"] == h["id"])
    assert {k: port[k] for k in state["summary"]} == state["summary"] or (
        len(port["cheques"]) > 1 and port["amounts"] == state["balance"]["total"]
    )
    return state["balance"]["total"]


def change(
    client,
    p,
    action,
    n,
    expect=200,
    reason="المخالصة التجريبية",
    evidence="QA-41",
    **kw,
):
    return client.post(
        f"{act}/payments/{p['paymentId']}/events",
        {
            **link,
            "action": action,
            "evidence": evidence,
            "version": p["version"],
            "expectedSeq": n,
            **({"reason": reason} if action != "settle" else {}),
            **kw,
        },
        expect,
    )


def binary(seq, kind="receipt"):
    path = f"{act}/finance/prints/{seq}/{kind}/"
    paper = a.get(path + "view")
    docx = a.req("GET", path + "docx")
    assert hashlib.sha256(docx.content).hexdigest() == docx.headers["X-Bytes-SHA256"]
    doc = Document(io.BytesIO(docx.content))
    text = [p.text for p in doc.paragraphs]
    view = paper["view"]
    assert (
        view["notice"] in text[0]
        and "Simulation" in text[0]
        and view["title"] == text[1]
    )
    for i, s in enumerate(view["sections"]):
        assert (
            s["head"] == text[i * 2 + 2]
            and "".join(r["text"] for r in s["runs"]) == text[i * 2 + 3]
        )
    assert "تدريب" in doc.sections[0].footer.paragraphs[0].text
    return docx.content, "\n".join(text)


assert len(a.get("finance")["catalog"]) == 3
r.get("finance", 403)
r.post("finance/words", {"amountMinor": "1"}, 403)
assert (
    a.post("finance/words", {"amountMinor": "32192500"})["words"]["fr"]
    == "trois cent vingt et un mille neuf cent vingt-cinq dinars"
)
a.post("finance/words", {"amountMinor": 500}, 422)
passed("Authorized amount-to-words service and three immutable training schedules")
file, act, h = make(a, "٨ ٥٠٠ ٠٠٠,٠٠", "2026-06-30")
x.get(act + "/finance", 404)
v.post(file + "/assignments", {"member": "reader", "allow": True})
r.get(act + "/finance", 403)
quotes(r, act, h, expect=403)
quotes(v, act, h, expect=403)
for pair in [
    {"price": "0"},
    {"totalMinor": "1"},
    {"date": "2026-07-01"},
    {"rulesId": "lab.b"},
    {"scheme": "law"},
    {"units": 51},
]:
    quotes(a, act, h, expect=422, **pair)
assert a.get(act + "/finance")["seq"] == 0
passed(
    "Assigned readers, reviewers, other office, overrides, unknown schedule and quantity limits"
)
qpath = act + "/fees/calculate"
body = {**pin(h), "scheme": "study", "units": 1}
k = key()
a.post(qpath, body, 400, k=False)
m = a.post(qpath, body, k=k)
assert a.post(qpath, body, k=k) == m
assert a.post(qpath, {**body, "scheme": "lab"}, 409, k=k)["code"] == "KEY_REUSE"
q = entry(m)
c = q["calculation"]
assert (
    c["basisMinor"] == "850000000"
    and c["subtotalMinor"] == "32192500"
    and c["totalMinor"] is None
    and c["missing"] == ["unit.price"]
)
assert a.post(act + "/fees/post", post(q, h, 1), 422)["code"] == "INCOMPLETE"
assert amounts(1)["total"] == "0"
passed(
    "Study §3.5: 321925.00 subtotal, no unit price, idempotent estimate, posting forbidden"
)
q = entry(quotes(a, act, h))
assert q["calculation"]["reference"] == "LAB-A"
old = h
h = a.send(
    "PATCH",
    act + "/document",
    {
        "entries": [
            {"key": "date", "value": "2026-07-01"},
            {"key": "price", "value": "225000"},
        ]
    },
    tag=h["etag"],
)
assert a.post(act + "/fees/post", post(q, h, 2), 409)["code"] == "STALE_PIN"
assert quotes(a, act, old, expect=409)["code"] == "STALE_PIN"
h = a.get(act)
q = entry(quotes(a, act, h))
assert (
    q["calculation"]["reference"] == "LAB-B"
    and q["calculation"]["totalMinor"] == "1000000"
)
assert [j["calculation"]["reference"] for j in a.get(act + "/finance")["quotes"]] == [
    "LAB-B",
    "LAB-A",
    "STUDY-3.5",
]
passed(
    "Effective-date boundary and historical pin: old estimate preserved, stale post and recalculation refused"
)
postpath = act + "/fees/post"
data = post(q, h, 3)
a.post(postpath, {**data, "confirmTraining": False}, 422)
a.post(postpath, {**data, "quoteSha": "b" * 64}, 409)
twin = race(postpath, data)
assert sorted(t.status_code for t in twin) == [200, 409]
assert amounts(4)["outstanding"] == "1000000"
assert quotes(a, act, h, expect=409)["code"] == "MONEY_STATE"
assert a.get(act)["state"] == "draft"
passed(
    "Two-server concurrent posting: exactly one 200, one 409; explicit training consent and quote digest"
)
for field, value in [("date", "2026-09-01"), ("price", "300000")]:
    assert (
        a.send(
            "PATCH",
            act + "/document",
            {"entries": [{"key": field, "value": value}]},
            409,
            tag=h["etag"],
        )["code"]
        == "POSTED_BASIS"
    )
assert (
    a.post(
        act + "/restorations",
        {**pin(h), "fromRevisionId": old["revisionId"], "reason": "اختبار القيود"},
        409,
    )["code"]
    == "POSTED_BASIS"
)
h = a.send(
    "PATCH",
    act + "/document",
    {"entries": [{"key": "titleNo", "value": "LAB-XX"}]},
    tag=h["etag"],
)
h = a.get(act)
assert (
    h["ordinal"] == 3
    and a.get(act + "/finance")["posted"]["calculation"]["ordinal"] == 2
)
assert (
    a.post(
        file + "/archive",
        {"archived": True, "generation": a.get(file)["generation"]},
        409,
    )["code"]
    == "OPEN_BALANCE"
)
passed(
    "Posting freezes price and date including restore but not other edits; open balance prevents archive"
)
link = {"quoteId": q["quoteId"], "quoteSha": q["quoteSha"]}
pp = act + "/payments"


def cash(n, amount="400000"):
    return {**link, "expectedSeq": n, "method": "cash", "amountMinor": amount}


for extra in [
    {"amountMinor": "0"},
    {"amountMinor": "-5"},
    {"amountMinor": "10.0"},
    {"amountMinor": 100},
    {"instrument": "QA1"},
    {"method": "cheque", "instrument": "QA1"},
    {"method": "transfer", "instrument": "?"},
    {"method": "card"},
]:
    a.post(pp, {**cash(4), **extra}, 422)
a.post(pp, {**cash(4), "amountMinor": "1000001"}, 409)
v.post(pp, cash(4), 403)
assert amounts(4)["available"] == "1000000"
passed(
    "Invalid payments leave no audit, balance or sequence change; exact unit, positive and allocation guards"
)
# Same key sent to separate HTTP workers, same actor; one response is replayed.
b2 = Client("oran.writer2")
both = race(pp, cash(4), (b, b2), True)
assert (
    all(t.status_code == 200 for t in both)
    and both[0].json() == both[1].json()
    and both[0].headers["X-Command-Id"] == both[1].headers["X-Command-Id"]
)
first = entry(both[0].json())
assert (
    first["delta"] == "400000"
    and first["receiptNo"].startswith("RC-ORAN-")
    and amounts(5)["outstanding"] == "600000"
)
passed(
    "Simultaneous cash retry, same identity and key: exactly one movement and one receipt"
)
ch = {
    **cash(5, "600000"),
    "method": "cheque",
    "instrument": "bank-xy-0001",
    "due": "2026-12-15",
}
twin = race(pp, ch)
assert sorted(t.status_code for t in twin) == [200, 409]
cheque = entry(next(t.json() for t in twin if t.ok))
assert cheque["instrument"] == "BANK-XY-0001"
assert amounts(6) == {
    "total": "1000000",
    "paid": "400000",
    "pending": "600000",
    "available": "0",
    "outstanding": "600000",
}
a.get(act + "/finance/prints/6/receipt/docx", 422)
a.post(pp, cash(6, "1"), 409)
passed(
    "Concurrent cheque with distinct keys: one reservation, no receipt and no reduction of outstanding"
)
change(v, cheque, "reject", 6, 403)
change(a, cheque, "reject", 6, 422, reason=" ")
change(a, cheque, "reject", 6, 422, evidence="")
change(a, cheque, "reject", 6, 409, version=3)
rejected = entry(change(a, cheque, "reject", 6))
assert rejected["delta"] == "0" and amounts(7)["available"] == "600000"
change(a, rejected, "settle", 7, 409)
assert a.post(pp, {**ch, "expectedSeq": 7}, 409)["code"] == "DUPLICATE_INSTRUMENT"
passed(
    "Rejection needs evidence, reason and version; permanent instrument uniqueness despite rejection"
)
extra, other, alt = make(a)
altq = entry(quotes(a, other, alt))
a.post(other + "/fees/post", post(altq, alt, 1))
before = a.get(extra)["events"]
altch = {
    **ch,
    "instrument": "BANK-XY-0001",
    "quoteId": altq["quoteId"],
    "quoteSha": altq["quoteSha"],
    "expectedSeq": 2,
}
assert a.post(other + "/payments", altch, 409)["code"] == "DUPLICATE_INSTRUMENT"
assert a.get(other + "/finance")["seq"] == 2 and a.get(extra)["events"] == before
_, foreign, xf = make(x)
xfq = entry(quotes(x, foreign, xf))
x.post(foreign + "/fees/post", post(xfq, xf, 1))
x.post(
    foreign + "/payments",
    {**altch, "quoteId": xfq["quoteId"], "quoteSha": xfq["quoteSha"]},
)
assert len(x.get("finance")["items"]) == 1
passed(
    "Same normalized tool across files rejected atomically, separate tenant allowed to reuse its own namespace"
)
wire = {**cash(7, "600000"), "method": "transfer", "instrument": "QA-REP-0001"}
replay_key = key()
response = b.post(pp, wire, k=replay_key)
p = entry(response)
assert amounts(8)["paid"] == "400000"
change(b, p, "settle", 8, 422, evidence="")
paid = entry(change(b, p, "settle", 8))
assert paid["state"] == "cleared" and paid["delta"] == "600000"
assert amounts(9)["outstanding"] == "0"
change(a, paid, "reject", 9, 409)
assert b.post(pp, wire, k=replay_key) == response
passed(
    "Replacement transfer needs clearing proof; receipt replay survives newer ledger versions; no silent rejection"
)
raw, text = binary(9)
assert (
    "ستة آلاف دينار" in text
    and "six mille dinars" in text
    and paid["receiptNo"] in text
)
v.post(file + "/assignments", {"member": "writer2", "allow": False})
b.get(act + "/finance", 404)
b.get(act + "/finance/prints/9/receipt/docx", 404)
b.get(act + "/finance/export", 404)
b.post(pp, wire, 404, k=replay_key)
assert not any(f["actId"] == h["id"] for f in b.get("finance")["items"])
v.post(file + "/assignments", {"member": "writer2", "allow": True})
assert b.post(pp, wire, k=replay_key) == response
passed(
    "Reauthorization before money replay, statement, dashboard and binary receipt download"
)
g = a.get(file)["generation"]
a.post(file + "/archive", {"generation": g, "archived": True})
change(v, paid, "reverse", 9, 409)
export_path = act + "/finance/export"
r.get(export_path, 403)
x.get(export_path, 404)
historical = v.get(export_path)
assert (
    historical["ledger"]["balance"]["total"]["outstanding"] == "0"
    and len(historical["entries"]) == 9
)
now = datetime.date.today()
archive_period = {
    "from": (now - datetime.timedelta(days=2)).isoformat(),
    "to": (now + datetime.timedelta(days=1)).isoformat(),
    "method": "transfer",
}
archived = a.post("finance/register", archive_period)
assert [s["receiptNo"] for s in archived["rows"] if s["actId"] == h["id"]] == [
    paid["receiptNo"]
]
passed(
    "Archived settlement remains in the Algiers register, while only entitled profiles can export its full journal"
)
a.post(file + "/archive", {"generation": g + 1, "archived": False})
change(a, paid, "reverse", 9, 403)
change(v, paid, "reverse", 9, 422, reason="")
change(v, paid, "reverse", 9, 422, evidence="")
reverse = entry(change(v, paid, "reverse", 9))
assert reverse["delta"] == "-600000" and reverse["against"] == paid["receiptNo"]
change(v, reverse, "reverse", 10, 409)
assert amounts(10)["outstanding"] == "600000"
assert binary(9)[0] == raw
passed(
    "Archive blocks new write; reviewer-only signed counter-entry, preserved historical bytes and reopened balance"
)
rv, void = binary(10)
card, statement = binary(10, "card")
assert paid["receiptNo"] in void and "Contrepassation" in void
assert (
    "ناقص ستة آلاف دينار" in void
    and "moins six mille dinars" in void
    and "− 850,00 DZD" in void
    and "− 5\u202f150,00 DZD" in void
)
assert (
    "Fiche de paiement" in statement
    and "10\u202f000,00 DZD" in statement
    and "4\u202f000,00 DZD" in statement
    and "6\u202f000,00 DZD" in statement
)
assert "Rejeté" in statement and "Contrepassé" in statement and "Réglé" in statement
assert a.get(act + "/finance")["balance"]["office"]["outstanding"] == "85000"
assert a.get(act + "/finance")["balance"]["third"]["outstanding"] == "515000"
passed(
    "Bilingual DOCX card and reversal match every source paragraph and split 850.00 / 5150.00 outstanding"
)
# Two simultaneous intents for the last instalment: both valid locally, only one may commit.
altdata = {**altch, "instrument": "QA-B-005", "amountMinor": "1000000"}
pair = race(other + "/payments", altdata)
assert sorted(t.status_code for t in pair) == [200, 409]
tp = entry(next(t.json() for t in pair if t.ok))
settle = {k: altdata[k] for k in ["quoteId", "quoteSha"]}
settle.update(expectedSeq=3, action="settle", version=1, evidence="QA-555")
path = other + "/payments/" + tp["paymentId"] + "/events"
pair = race(path, settle)
assert sorted(t.status_code for t in pair) == [200, 409]
assert a.get(other + "/finance")["balance"]["total"]["outstanding"] == "0"
passed("Concurrent final reservation and concurrent cheque clearing each commit once")
for command, why in [
    ("UPDATE ax.money_journal SET seq=seq", "APPEND_ONLY"),
    ("UPDATE ax.rule_versions SET legal_ref=legal_ref", "APPEND_ONLY"),
    ("DELETE FROM ax.postings", "APPEND_ONLY"),
    ("DELETE FROM ax.payment_events", "APPEND_ONLY"),
    ("DELETE FROM ax.payments", "APPEND_ONLY"),
    ("UPDATE ax.payments SET state='reversed'", "MONEY_PROJECTION_ONLY"),
    (
        "INSERT INTO ax.rule_versions SELECT office_id,'dup',legal_ref,valid_from,valid_to,rule_sha,spec||'{\"id\":\"dup\"}'::jsonb,scheme,type_version_id FROM ax.rule_versions LIMIT 1",
        "RULE_OVERLAP",
    ),
]:
    try:
        sql("BEGIN;" + command + ";ROLLBACK;")
        raise AssertionError(command)
    except sp.CalledProcessError as ex:
        assert why in ex.stderr, ex.stderr
assert sql("SELECT count(*) FROM ax.money_journal", "ax_limited") == "0"
assert (
    sql(
        "SELECT count(*) FROM ax.payment_events e JOIN ax.payments p USING(office_id,payment_id) JOIN ax.postings t USING (office_id,quote_id) WHERE t.act_id='"
        + h["id"]
        + "'"
    )
    == "6"
)
passed(
    "Database append-only facts, projection-only updates, overlap guard, empty default tenant and six payment events"
)
period = {
    "from": (datetime.date.today() - datetime.timedelta(days=60)).isoformat(),
    "to": (datetime.date.today() + datetime.timedelta(days=1)).isoformat(),
    "method": "all",
}
r.post("finance/register", period, 403)
a.post("finance/register", {**period, "to": "2025-02-29"}, 422)
a.post("finance/register", {**period, "to": "2099-01-01"}, 422)
reg = a.post("finance/register", period)
assert len(reg["rows"]) == 8, reg["sums"]
assert (
    sum(int(x["amount"]) for x in reg["rows"])
    == int(reg["sums"]["net"])
    == int(reg["sums"]["office"]) + int(reg["sums"]["third"])
)
assert (
    reg["sums"]["reversed"] == "600000"
    and len([x for x in reg["rows"] if x["against"]]) == 1
)
vreg = v.post("finance/register", {**period, "method": "transfer"})
assert len(vreg["rows"]) == 2 and vreg["sums"]["net"] == "0"
assert (
    not x.post("finance/register", period)["rows"]
    and not r.get("workspace")["reminders"]
)
assert len(a.get("workspace")["reminders"]) == 2
passed(
    "Signed settlement register, range validation, method filter, role restrictions, reminders and tenant separation"
)
v.post(file + "/assignments", {"member": "writer2", "allow": False})
assert not any(
    i["dossier"] == file.split("/")[-1]
    for i in b.post("finance/register", period)["rows"]
)
v.post(file + "/assignments", {"member": "writer2", "allow": True})
passed("Independent dossier ACL also filters the register on every read")
snapshot = v.get(export_path)
assert (
    snapshot["entries"][:-1] == historical["entries"]
    and snapshot["ledger"]["seq"] == 10
)
assert not {"doc", "cdm", "head", "actor", "session", "token", "catalog"}.intersection(
    snapshot
) and "بائع التدريب" not in json.dumps(snapshot, ensure_ascii=False)
assert (
    snapshot["ledger"]["last"] == snapshot["entries"][-1]["sha"]
    and snapshot["entries"][-1]["previous"] == historical["ledger"]["last"]
    and len(snapshot["sha"]) == 64
)
passed(
    "Authorized export contains a verifiable prefix, projection and unchanged archive history without CDM or party names"
)
meta = {
    "passed": len(results),
    "tests": results,
    "example": {
        "total": "1000000",
        "paid": "400000",
        "outstanding": "600000",
        "officeOpen": "85000",
        "thirdOpen": "515000",
        "seq": 10,
        "revision": 2,
        "head": 3,
    },
    "artifacts": {},
}
for name, data in [("receipt", raw), ("reversal", rv), ("card", card)]:
    (qa / ("finance-" + name + ".docx")).write_bytes(data)
    meta["artifacts"][name] = {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "paragraphs": len(Document(io.BytesIO(data)).paragraphs),
    }
(qa / "finance-http.json").write_text(
    json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
)
print("Finance HTTP:", len(results), "groups passed")
