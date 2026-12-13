"""Private acceptance only: two local HTTP servers, same fresh disposable PostgreSQL database."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import base64, hashlib, json, os, sys, time, subprocess as sp, statistics, threading, secrets, tempfile

sys.path.insert(0, "tests")
from office_client import Client, sql, key, results, passed, run, pin

mode = sys.argv[1]
out = Path(sys.argv[2])
out.mkdir(mode=0o700)
assert mode in ("api", "files", "chain") and os.environ["PGDATABASE"] == "ax_" + mode + "_qa"
root = Path("../archive")
ink = root / "samples/ink"
cases = {c["key"]: c for c in json.loads((ink / "index.json").read_text())}


def dump(name, obj):
    with (out / (name + ".json")).open("x") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sample(k):
    return (ink / cases[k]["file"]).read_bytes()


def enc(b):
    return base64.b64encode(b).decode("ascii")


users = [
    Client(login)
    for login in (
        "oran.writer",
        "oran.writer2",
        "oran.reviewer",
        "oran.reader",
        "tlemcen.writer",
        "oran.writer",
    )
]
a, b, v, r, x, a2 = users
Q = "archive/search"


def board(who=a, q="", phrase=False, expect=200):
    return who.post(Q, {"term": q, "phrase": phrase}, expect)


def hits(q="", phrase=False, who=a):
    return board(who, q, phrase)["items"]


def ids(q="", phrase=False, who=a):
    return {i["source"]["key"] for i in hits(q, phrase, who)}


first = board()
folders = {int(f["ref"].split("-")[-1]): f for f in first["folders"]}
initial = {m["source"]["key"]: m for m in first["items"]}


def folder(i):
    return "dossiers/" + folders[i]["id"]


def base(i):
    return folder(i) + "/scans"


def link(m):
    return "dossiers/" + m["folder"] + "/scans/" + m["id"]


def view(path, who=a):
    y = who.req("GET", path)
    s = y.json()
    events = s["record"]["events"]
    assert y.headers["ETag"] == s["tag"] == '"axr1.' + events[-1]["sha"] + '"'
    return s


def event(who, path, tag, op, expect=200, k=None, **data):
    return who.send("POST", path + "/events", {"op": op, "data": data}, expect=expect, tag=tag, k=k)


def settings(lang="ara+fra"):
    return {"lang": lang, "layout": "auto", "turn": 0, "deskew": True}


def payload(k):
    z = cases[k]
    return {
        "from": "sample",
        "source": k,
        "title": z["title"],
        "kind": z["kind"],
        "settings": settings(z["lang"]),
    }


def add(k, who=a, req=None):
    path = base(cases[k]["slot"])
    s = who.req("POST", path, payload(k), 202, k=req)
    z = s.json()
    assert z["tag"] == s.headers["ETag"] and z["n"] == 1 and z["state"] == "queued"
    return path + "/" + z["id"], z


def worker():
    run("php", "bin/scan.php", "--once")


def maintenance(reindex=False):
    return json.loads(run("php", "bin/verify-archive.php", *(["--reindex"] if reindex else [])))


def raw(path, who=a):
    r = who.req("GET", path + "/original")
    assert (
        r.headers["X-Bytes-SHA256"] == sha(r.content)
        and r.headers["X-Content-Type-Options"] == "nosniff"
        and "attachment;" in r.headers["Content-Disposition"]
        and "default-src 'none'" in r.headers["Content-Security-Policy"]
    )
    return r.content


def multi(task):
    start = threading.Barrier(2)

    def runone(w):
        start.wait()
        return task(w, w is a2)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(runone, [a, a2]))


def act():
    return "acts/" + a.get(folder(2))["act"]["id"]


def backup():
    assert not maintenance()["pending"]
    target = "ax_recover_" + mode + "_qa"
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.axpdb"
        pw = secrets.token_hex(16) + " خزانة مستقلة"

        def call(save, secret=pw, fail=False, dest=p):
            e = dict(os.environ)
            if not save:
                e.update(PGDATABASE=target, AX_PG_DATABASE=target)
            pr = sp.run(
                [
                    sys.executable,
                    "-B",
                    "../archive/tools/custody.py",
                    "protect" if save else "recover",
                    str(dest),
                ],
                input=(secret + "\n") * (1 + int(save)),
                capture_output=True,
                text=True,
                env=e,
                timeout=35,
            )
            if fail:
                assert pr.returncode != 0 and secret not in pr.stderr
                return
            assert pr.returncode == 0, pr.stderr[:720]
            return json.loads(pr.stdout)

        src = call(True)
        cipher = p.read_bytes()
        assert (
            cipher[:8] == b"AXR1-PG!"
            and "الياسمين".encode() not in cipher
            and p.stat().st_mode & 0o077 == 0
            and src["fileSha256"] == sha(cipher)
        )
        call(True, fail=True)
        assert p.read_bytes() == cipher
        call(False, pw + ".", True)
        changed = Path(tmp) / "tamper.axpdb"
        changed.write_bytes(cipher[:-1] + bytes([cipher[-1] ^ 1]))
        call(False, fail=True, dest=changed)
        assert sql(f"select count(*) from pg_database where datname='{target}'") == "0"
        passed(
            "AES-GCM envelope exclusive write and permissions; incorrect passphrase and changed byte do not create a database"
        )
        fresh = call(False)
        assert (
            fresh["proof"] == src["proof"]
            and fresh["restoredSessions"] == 0
            and fresh["fileSha256"] == sha(cipher)
        )
        call(False, fail=True)
        assert int(sql("select count(*) from ax_auth.sessions")) > 0
        dump("restore", fresh)
        passed(
            "Cold backup: same custody, contract and tracking roots in a new database; no session/throttle replay or overwrite"
        )


if mode == "api":
    assert (
        len(folders) == 14
        and len(initial) == 5
        and initial["jasmine"]["state"] == "approved"
        and len(board(x)["folders"]) == 2
        and ids(who=x) == {"cedar"}
    )
    board(Client(), expect=401)
    board(r, expect=403)
    m = initial["jasmine"]
    path = link(m)
    z = view(path)
    for user, status in ((r, 403), (x, 404)):
        user.get(path, status)
        user.get(path + "/original", status)
        user.post(base(2), payload("receipt"), status)
    assert not ids("الياسمين", who=x)
    assert (
        x.get("dossiers/" + board(x)["folders"][0]["id"] + "/scans/" + m["id"], 404)["code"]
        == "NOT_FOUND"
    )
    passed("Auth, reader restriction, office scoping on list, search, original and dossier link")
    assert (
        first["allowFiles"] is False
        and not folders[2]["missing"]
        and folders[4]["missing"] == ["buyerId", "title"]
        and folders[1]["archived"]
    )
    for kind in ("scan", "evidence"):
        assert (
            a.post(base(2), {**payload("receipt"), "from": kind, "source": "item"}, 403)["code"]
            == "FILES_DISABLED"
        )
    a.post(base(3), payload("receipt"), 404)
    a.post(base(2), payload("garden"), 404)
    a.post(base(1), payload("plan"), 409)
    v.post(base(2), payload("receipt"), 403)
    for patch in (
        {"office": "oran"},
        {"actor": "writer"},
        {"kind": "draft"},
        {"settings": settings("foo")},
        {"title": " "},
        {"from": "other"},
        {"extra": "field"},
    ):
        a.post(base(2), {**payload("receipt"), **patch}, 422)
    a.post(base(2), payload("receipt"), 400, k=False)
    passed(
        "Checklist from the intake; demo cannot ingest bytes, an external case, a forged office or an archived addition"
    )
    assert raw(path) == sample("jasmine") and m["sha"] == sha(sample("jasmine"))
    ev = z["record"]["events"]
    assert (
        ev[1]["data"]["pages"][0]["lines"][3][-1][0] == "27"
        and "عمارة 17" in ev[2]["data"]["pages"][0]
        and "jasmine" not in ids("عمارة 27", True)
        and "jasmine" in ids("عمارة 17", True)
    )
    assert (
        "jasmine" in ids("بِطَاقَة وْصْف")
        and "jasmine" in ids("بِطَاقَة وصف", True)
        and "jasmine" not in ids("بطاقة شقة", True)
    )
    assert {"jasmine", "reglement"} <= ids("۹۳۵۰۰۰۰") and {"jasmine", "reglement"} <= ids("٩٣٥٠٠٠٠")
    assert (
        ids("9 350 000", True) == {"jasmine", "reglement"}
        and ids("reglement") == {"reglement"}
        and ids("COPROPRIÉTÉ") == {"reglement"}
        and hits("copropriete")[0]["page"] == 1
    )
    for bad in ["---", "x " * 80 + "y", "a\nb", " سطر", "س" * 111]:
        board(a, bad, expect=422)
    assert len(hits("ال")) >= 3
    passed(
        "Exact hash, preserved OCR mistake 27, corrected search 17, marks, phrases, accents, short words and localized digit groups"
    )
    prior = maintenance()
    assert prior["documents"] == 6 and prior["approved"] == 3 and prior["storedPages"] == 7
    count = sql(
        "select count(*) from pg_class c join pg_namespace n on c.relnamespace=n.oid where n.nspname='ax' and c.relkind='r' and relforcerowsecurity and relrowsecurity"
    )
    assert int(count) >= 40 and sql("SELECT count(*) FROM ax.scan_docs", "ax_limited") == "0"
    assert sql("SET ax.office='oran';SELECT count(*) FROM ax.scan_docs", "ax_limited") == "5"
    assert sql("SET ax.office='tlemcen';SELECT count(*) FROM ax.scan_log", "ax_limited") == "4"
    assert (
        sql(
            "select count(*) from pg_indexes where schemaname='ax' and indexname='scan_terms_gin' and indexdef like '%USING gin%'"
        )
        == "1"
    )
    for tab in ["scan_docs", "scan_log", "scan_previews"]:
        assert sql(f"select has_table_privilege('ax_limited','ax.{tab}','UPDATE,DELETE')") == "f"
        try:
            sql("begin;delete from ax." + tab + ";rollback")
        except sp.CalledProcessError:
            pass
        else:
            raise AssertionError("append only")
    passed("Five forced-RLS archive tables, restricted SQL role, immutable rows and GIN projection")
    p = base(2)
    same = key()
    before = a.get(act() + "/document")
    money = a.get(act() + "/finance/export")
    n = a.get(folder(2))["generation"]
    q = payload("receipt")
    pair = multi(lambda w, other: w.req("POST", p, q, 202, k=same, second=other))
    assert (
        pair[0].json() == pair[1].json()
        and pair[0].headers["X-Command-Id"] == pair[1].headers["X-Command-Id"]
    )
    new = pair[0].json()
    f = p + "/" + new["id"]
    assert a.post(p, {**q, "title": "إيصال معدل"}, 409, k=same)["code"] == "KEY_REUSE"
    assert (
        a.post(p, q, 409)["code"] == "ARC_DUPLICATE" and sql("select count(*) from ax.scan_docs") == "7"
    )
    passed(
        "Same command on two listeners commits once; same intent replays, changed intent and same bytes are rejected"
    )
    op = "cancel"
    d = {"reason": "طلب استئناف من صاحب الملف"}
    for tag, e in [(None, 428), ("tag", 400), ('"axr1.x"', 412)]:
        problem = event(a, f, tag, op, e, **d)
    event(v, f, new["tag"], op, 403, **d)
    event(a, f, new["tag"], op, 422, reason="x")
    event(a, f, new["tag"], "read", 422, **d)
    event(a, f, new["tag"], "submit", 409, pages=["جهد"], checked=True)
    t = event(a, f, new["tag"], op, **d)
    contract = [
        ["Query", {"term": "عمارة 17", "phrase": True}],
        ["Board", first],
        ["Open", z],
        ["Intake", q],
        ["Receipt", new],
        ["Edit", {"op": op, "data": d}],
        ["Problem", problem],
        ["Receipt", t],
        ["Open", view(f)],
        ["Board", board()],
    ]
    sp.run(
        ["node", "../archive/tests/contract.mjs", str(out / "contract.json")],
        check=True,
        text=True,
        input=json.dumps(contract, ensure_ascii=False),
        timeout=16,
    )
    worker()
    assert view(f)["tag"] == t["tag"]
    t = event(a, f, t["tag"], "retry", **d, settings=settings("ara"))
    assert t["state"] == "queued"
    worker()
    s = view(f)
    t = s["tag"]
    assert (
        s["record"]["events"][-1]["op"] == "read"
        and s["record"]["events"][-1]["data"]["pages"][0]["angle"] == 280
    )
    assert raw(f) == sample("receipt") and a.post(p, q, 202, k=same) == new
    passed(
        "Status and If-Match guards (428, 400, 412, 409); cancel, reasoned retry, automatic skew correction and receipt replay after OCR"
    )
    text = "إشعار باستلام نسخة للتدريب فقط\nالتصحيح في محافظة بئر الجير"
    body = {"checked": True, "pages": [text]}
    for bad in (
        {"checked": False},
        {"pages": [" "]},
        {"pages": []},
        {"pages": [text, text]},
        {"pages": ["a" * 14001]},
    ):
        event(a, f, t, "submit", 422, **{**body, **bad})
    event(v, f, t, "submit", 403, **body)
    pair = multi(
        lambda w, other: w.req(
            "POST", f + "/events", {"op": "submit", "data": body}, [200, 412], tag=t, second=other
        )
    )
    assert sorted(e.status_code for e in pair) == [200, 412]
    tag = view(f)["tag"]
    assert "receipt" in ids("محافظة")
    passed(
        "Full-page confirmation required; two different requests targeting one tag result in one change and one stale reply"
    )
    event(a, f, tag, "approve", 403, checked=True)
    event(v, f, tag, "approve", 422, checked=False)
    t = event(v, f, tag, "return", reason="استكمال مطابقة الصفحة بالكامل")
    assert t["state"] == "returned"
    t = event(b, f, t["tag"], "submit", **body)
    t = event(v, f, t["tag"], "approve", checked=True)
    assert t["state"] == "approved"
    event(a, f, t["tag"], "retry", 409, **d, settings=settings("ara"))
    t = event(v, f, t["tag"], "hold", **d)
    assert not ids("محافظة") and "receipt" not in ids("إشعار استلام مائل", True)
    assert raw(f) == sample("receipt")
    t = event(v, f, t["tag"], "restore", **d)
    assert t["state"] == "returned" and "receipt" in ids("محافظة")
    t = event(a, f, t["tag"], "submit", **body)
    t = event(v, f, t["tag"], "approve", checked=True)
    t = event(v, f, t["tag"], "reopen", **d)
    assert t["state"] == "returned"
    assert len([e for e in view(f)["record"]["events"] if e["op"] == "submit"]) == 3
    passed(
        "Independent return, three submissions, approval, hold out of search, restore without approval and reviewer reopening"
    )
    assert (
        a.get(act() + "/document") == before
        and a.get(act() + "/finance/export") == money
        and a.get(folder(2))["generation"] == n
    )
    assert all("محافظة" not in json.dumps(e, ensure_ascii=False) for e in a.get(folder(2))["events"])
    passed(
        "No change to the contract, finance or intake generation; no transcriptions in the general audit"
    )
    revoke = {"member": "writer", "allow": False}
    assert a.get(folder(2))["owner"] != "writer"
    v.post(folder(2) + "/assignments", revoke)
    assert not hits("محافظة") and not ids("reglement") and len(board()["folders"]) == 13
    a.get(f, 404)
    a.get(f + "/original", 404)
    a.post(p, q, 404, k=same)
    v.post(folder(2) + "/assignments", {**revoke, "allow": True})
    assert a.post(p, q, 202, k=same) == new
    passed("Reassignment changes results and snippets before request-key replay and original download")
    f2, u = add("mix")
    v.post(folder(2) + "/assignments", revoke)
    worker()
    assert view(f2, v)["record"]["events"][-1]["data"]["code"] == "ARC_DENIED"
    v.post(folder(2) + "/assignments", {**revoke, "allow": True})
    u = event(a, f2, view(f2)["tag"], "retry", **d, settings=settings())
    sql(
        "update ax.scan_jobs set phase='running',attempts=1,started=now()-interval '95 seconds' where paper_id='"
        + u["id"]
        + "' and seq=3"
    )
    multi(lambda w, second: worker())
    assert (
        len(view(f2)["record"]["events"]) == 4
        and "mix" in ids("copie du plan", True)
        and sql("select attempts from ax.scan_jobs where paper_id='" + u["id"] + "' and seq=3") == "2"
    )
    passed(
        "Lost assignment blocks queued reading; two workers reclaim an expired lease but publish the mixed page exactly once"
    )
    fj, job = add("avis")
    sql(
        "update ax.scan_jobs set phase='running',attempts=3,started=now()-interval '95 seconds' where paper_id='"
        + job["id"]
        + "'"
    )
    worker()
    assert view(fj)["record"]["events"][-1]["data"]["code"] == "ARC_INTERRUPTED"
    passed("Three expired attempts stop with an explicit failure and no preview")
    duo, j = add("duo")
    worker()
    z = view(duo)
    assert (
        len(z["photos"]) == 2
        and raw(duo) == sample("duo")
        and "duo" in ids("Basilic الريحان")
        and not ids("Basilic الريحان", True)
    )
    event(a, duo, z["tag"], "submit", 422, checked=True, pages=["الصفحة الأولى"])
    passed("Raster-only bilingual PDF: multi-key cross-page search; a phrase cannot bridge two pages")
    before = maintenance()
    m = initial["jasmine"]
    sql("update ax.scan_index set texts='[]'::jsonb where paper_id='" + m["id"] + "'")
    assert a.get(path, 409)["code"] == "ARC_INDEX"
    try:
        maintenance()
    except sp.CalledProcessError:
        pass
    else:
        raise AssertionError("index check")
    assert maintenance(True) == before == maintenance() and "jasmine" in ids("عمارة 17", True)
    passed(
        "Damaged derived index detected and regenerated to the exact pre-test root from the immutable log"
    )
    times = []
    for j in range(24):
        t = time.perf_counter()
        hits(["مكتب", "تَسْوِيَة", "COPROPRIÉTÉ", "921/2026", "٩٣٥٠٠٠٠", "174"][j % 6])
        times.append(round((time.perf_counter() - t) * 1000, 2))
    dump(
        "latency",
        {
            "unit": "ms",
            "mode": "sequential loopback HTTP, synthetic, no browser",
            "n": len(times),
            "documentsInOffice": len(hits()),
            "values": times,
            "median": statistics.median(times),
            "p95nearest": sorted(times)[22],
        },
    )
    print("Search HTTP median/p95", statistics.median(times), sorted(times)[22])
    passed("Twenty-four timed local assigned searches: Arabic, French and digit terms")
    backup()
elif mode == "files":
    assert first["allowFiles"] and first["scannerConfigured"]
    m = cases["duo"]
    p = base(3)
    body = {**payload("duo"), "from": "scan", "source": enc(sample("duo"))}
    for source in [
        "bad!",
        enc(b"%PDF-1.4\n" + b"0" * 125),
        enc(b"not a file " * 88),
        enc(b"x" * 4000001),
    ]:
        a.post(p, {**body, "source": source}, 422)
    a.post(p, {**body, "source": enc(b"a" * 4050000)}, 413)
    passed("Loopback-only raw ingestion: bounded JSON/base64, media sniffing, length limits, PDF tail")
    add0 = a.post(p, body, 202)
    f = p + "/" + add0["id"]
    assert raw(f) == sample("duo")
    a.post(p, payload("duo"), 409)
    worker()
    assert len(view(f)["photos"]) == 2
    passed("Private PDF and public sample bytes deduplicate in the same dossier, not by title or origin")

    def evidence(k, slot=4):
        path = folder(slot)
        data = {
            "name": "scan.png",
            "content": enc(sample(k)),
            "key": "title",
            "generation": a.get(path)["generation"],
        }
        ack = a.post(path + "/evidence", data, 201)
        assert ack["id"] == folders[slot]["id"]
        return dict(
            generation=ack["generation"],
            id=next(t["id"] for t in a.get(path)["proofs"] if t["key"] == "title"),
        )

    assert folders[4]["missing"] == ["buyerId", "title"]
    e = evidence("receipt")
    link4 = board()["folders"][3]
    assert link4["missing"] == ["buyerId"] and link4["evidence"][0]["id"] == e["id"]
    src = {**payload("receipt"), "from": "evidence", "source": e["id"]}
    a.post(base(3), src, 404)
    u = a.post(base(4), src, 202)
    fp = base(4) + "/" + u["id"]
    worker()
    assert raw(fp) == sample("receipt") and len(view(fp)["photos"]) == 1
    before = len(hits())
    other = evidence("mix")
    assert len(hits()) == before - 1 and u["id"] not in [j["id"] for j in hits("استلام")]
    a.get(fp, 404)
    a.get(fp + "/original", 404)
    a.post(base(4), src, 404)
    passed(
        "Active proof linked to the same intake only; checklist updates, replacement hides the stale source and extracts"
    )
    u = a.post(base(4), {**src, "source": other["id"]}, 202)
    a.post(
        folder(4) + "/evidence/withdraw",
        {"generation": other["generation"], "key": "title", "id": other["id"]},
    )
    worker()
    assert (
        sql("select card->>'problem' from ax.scan_index where paper_id='" + u["id"] + "'") == "ARC_DENIED"
        and board()["folders"][3]["missing"] == folders[4]["missing"]
    )
    passed("Withdrawal while queued suppresses the reading and restores the missing proof alert")
    import fitz

    for reason in ["ARC_PROTECTED", "ARC_PAGES", "ARC_DECODE"]:
        if reason == "ARC_DECODE":
            raw_pdf = b"%PDF-1.7\n" + b"broken " * 12 + b"%%EOF\n"
        else:
            with fitz.open() as doc:
                for _ in range(6 if reason == "ARC_PAGES" else 1):
                    doc.new_page()
                raw_pdf = doc.tobytes(
                    **(
                        {"encryption": fitz.PDF_ENCRYPT_AES_256, "user_pw": "lab", "owner_pw": "owner"}
                        if reason == "ARC_PROTECTED"
                        else {}
                    )
                )
        u = a.post(p, {**body, "source": enc(raw_pdf)}, 202)
        worker()
        fail = view(p + "/" + u["id"])
        assert not fail["photos"] and fail["record"]["events"][-1]["data"]["code"] == reason, (
            reason,
            fail["record"]["events"][-1]["data"],
        )
        passed("No partial index or preview on " + reason)
    count = len(hits())
    g = a.get(folder(4))["generation"]
    for flag, code, err in [("QA-DECLINED", 422, "ARC_AV_BLOCK"), ("QA-NOANSWER", 503, "ARC_AV_OFFLINE")]:
        specimen = enc(b"%PDF-1.7\n" + flag.encode() * 4500 + b"%%EOF\n")
        assert a.post(p, {**body, "source": specimen}, code)["code"] == err
        assert (
            a.post(
                folder(4) + "/evidence",
                dict(generation=g, key="title", content=specimen, name="exercise.pdf"),
                code,
            )["code"]
            == err
        )
    assert len(hits()) == count and a.get(folder(4))["generation"] == g
    passed(
        "Local scan gate protocol test double: FOUND and non-OK block both upload paths without writes. No malware test or antivirus claim"
    )
    u = a.post(base(5), {**body, "source": enc(sample("avis")), "settings": settings("fra")}, 202)
    worker()
    assert "surface" in str(view(base(5) + "/" + u["id"])).lower() and raw(
        base(5) + "/" + u["id"]
    ) == sample("avis")
    passed("JPEG through the private upload path, French model, SHA256 and deskew")
    backup()
else:
    doc = act()
    s = a.get(doc + "/flow")
    t = s["today"]
    assert s["stage"] == "ready" and not folders[2]["flow"]

    def post(who, action, track, **kw):
        global s
        name = {"registration": "register", "chahr": "publication", "fiscal": "fiscal/situation-h"}[track]
        who.send("POST", doc + "/" + name, dict(action=action, track=track, data=kw), tag=s["etag"])
        s = who.get(doc + "/flow")

    post(a, "open", "registration", due=t, channels=["chahr"], checked=True)
    for j, k in enumerate(("registration", "chahr"), 1):
        post(a, "file", k, day=t, ref=f"SIM-AXR2-X{j}", desk="مكتب التدريب", due=t)
        post(a, "record", k, day=t, index=str(102 + j), ref=f"SIM-AXR2-Y{j}", due=t)
        post(v, "verify", k, checked=True, due=t)
    q = board()["folders"][1]["flow"]
    assert s["seq"] == 7 and q["seq"] == 7 and q["kinds"] == ["refs"]

    def put(kind="refs", pin=None, e=202):
        return a.post(
            base(2),
            {
                **payload("reglement"),
                "from": kind,
                "source": pin or s["last"],
                "title": "إحالة المتابعة " + kind,
            },
            e,
        )

    put("work", e=409)
    put(pin="a" * 64, e=409)
    firstref = put()
    path = base(2) + "/" + firstref["id"]
    assert raw(path) == a.req("GET", doc + "/flow/prints/7/refs/pdf").content
    passed(
        "Seven real Flow transitions; only the current server-rendered references PDF is eligible, not draft work or an obsolete pin"
    )
    post(a, "draft", "fiscal", checked=True, paperSha=s["paperReady"]["sha"], ref="SIM-AXR2-H1", due=t)
    post(v, "verify", "fiscal", checked=True)
    worker()
    j = view(path)
    assert j["stale"] and j["record"]["events"][-1]["data"]["code"] == "ARC_DENIED"
    a.get(path + "/original", 409)
    passed(
        "A newer filing while waiting makes the first copy historical: worker withholds OCR and original download stops"
    )
    approved = s.copy()
    d = put("work")
    work = base(2) + "/" + d["id"]
    data = raw(work)
    assert data == a.req("GET", doc + "/flow/prints/9/work/pdf").content
    worker()
    j = view(work)
    assert len(j["photos"]) == 1 and not j["stale"] and a.get(doc + "/flow") == approved, j["record"][
        "events"
    ][-1]["op"]
    dump(
        "linked",
        {
            "fileSha256": sha(data),
            "flowTip": s["last"],
            "scanTip": j["tag"],
            "shaInEvent": j["record"]["events"][-1]["data"]["sha"],
            "words": sum(len(z) for z in j["record"]["events"][-1]["data"]["pages"][0]["lines"]),
        },
    )
    passed(
        "Fiscal worksheet PDF is regenerated from the approved Flow head, byte-identical to its print route and OCR does not change it"
    )
    book = a.get(doc + "/finance")
    cash = book["payments"][0]
    quote = book["posted"]
    v.post(
        doc + "/payments/" + cash["paymentId"] + "/events",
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
    assert (
        not board()["folders"][1]["flow"]
        and view(work)["stale"]
        and d["id"] not in {m["id"] for m in hits("إحالة المتابعة")}
    )
    a.get(work + "/original", 409)
    event(a, work, j["tag"], "submit", 409, checked=True, pages=["موقوف"])
    put("work", e=409)
    passed(
        "Reversal freezes the prior link, search and new approvals, with retained history and no fee mutation from OCR"
    )
    assert any(q["kind"] == "drift" and q["folder"] == folders[2]["id"] for q in board(v)["reminders"])
    assert not any(q["kind"] == "drift" for q in board(a)["reminders"])
    passed("A changed payment basis alerts only the assigned reviewer, not the writer")

    # New fully synthetic sale. Reuse the acknowledged 0015 path from Flow tests, not its captured data.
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
                did + "/evidence",
                {"generation": who.get(did)["generation"], "sample": True, "key": name},
                201,
            )
        h = who.post(
            did + "/acts",
            {"generation": who.get(did)["generation"], "templateVersionId": "sale.flat.v1_2"},
            201,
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
        study = who.post(act + "/fees/calculate", {**pin(h), "scheme": "study", "units": 1})["entry"][
            "data"
        ]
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
        who.post(
            act + "/payments", {**link, "method": "cash", "expectedSeq": 3, "amountMinor": "31630000"}
        )
        res = who.get(act + "/flow")
        assert res["stage"] == "ready"
        return res

    s = create_sale(a, v)
    doc = "acts/" + s["source"]["act"]
    t = s["today"]
    folder15 = "dossiers/" + s["source"]["caseId"]
    assert (
        s["source"]["ref"] == "ACT-2026-0015"
        and not board()["folders"][-1]["missing"]
        and len(a.get(folder15)["proofs"]) == 3
    )
    passed(
        "A new sale 0015: dossier, three sample proofs, template, submit and approve, incomplete study blocked, LAB-B paid 316300 DZD"
    )
    assert {x["folder"] for x in board()["reminders"] if x["kind"] == "cheque"} == {
        folders[5]["id"],
        folders[6]["id"],
    }

    def pending(who, channel):
        return any(
            i["kind"] == channel and i["folder"] == s["source"]["caseId"] for i in board(who)["reminders"]
        )

    post(a, "open", "registration", due=t, channels=["chahr"], checked=True)
    for j, k in enumerate(("registration", "chahr"), 1):
        assert pending(a, k) and not pending(v, k)
        post(a, "file", k, day=t, ref=f"SIM-AXR15-X{j}", desk="مكتب التدريب", due=t)
        post(a, "record", k, day=t, index=str(200 + j), ref=f"SIM-AXR15-Y{j}", due=t)
        assert pending(v, k) and not pending(a, k)
        post(v, "verify", k, checked=True, due=t)
    post(a, "draft", "fiscal", checked=True, paperSha=s["paperReady"]["sha"], ref="SIM-AXR15-H1", due=t)
    assert pending(v, "fiscal") and not pending(a, "fiscal")
    post(v, "verify", "fiscal", checked=True)
    assert s["seq"] == 9 and not pending(v, "fiscal") and s["stage"] == "done"
    passed(
        "Registration, chahr and worksheet: all nine transitions, deadline recipients change with responsibility and close on review"
    )
    price = a.get(doc + "/finance/export")
    head = a.get(doc + "/document")
    reg = a.get(doc + "/flow")
    orig = a.req("GET", doc + "/flow/prints/9/work/pdf").content
    job = a.post(
        folder15 + "/scans",
        {
            **payload("reglement"),
            "from": "work",
            "source": s["last"],
            "title": "ورقة إعداد البيع التجريبي",
        },
        202,
    )
    paper = folder15 + "/scans/" + job["id"]

    def close(e):
        return a.post(
            folder15 + "/archive", {"archived": True, "generation": a.get(folder15)["generation"]}, e
        )

    assert close(409)["code"] == "ARC_PENDING"
    assert raw(paper) == orig
    worker()
    z = view(paper)
    ocr = z["record"]["events"][-1]
    assert len(z["photos"]) == 1 and ocr["op"] == "read" and ocr["data"]["sha"] == sha(orig)
    assert (
        reg == a.get(doc + "/flow")
        and head == a.get(doc + "/document")
        and price == a.get(doc + "/finance/export")
    )
    passed(
        "Closing waits for the in-flight reading. The real fiscal print, OCR source and stored bytes match. No change to the contract, quote or settlement"
    )
    # Known parallel training text stands in for a typist, only *after* the engine has committed its result.
    text = a.req("GET", doc + "/flow/prints/9/work/txt").content.decode("utf-8-sig").strip()
    assert "SIM-AXR15-H1" in text
    draft = event(a, paper, z["tag"], "submit", checked=True, pages=[text])
    ok = event(v, paper, draft["tag"], "approve", checked=True)
    assert ok["state"] == "approved" and [i["id"] for i in hits("SIM-AXR15-H1", True)] == [job["id"]]
    assert any(i["id"] == job["id"] for i in hits("٣١٦٣٠٠"))
    passed(
        "After OCR only: simulated correction from the parallel print TXT and independent review. French and Arabic digit content searchable"
    )
    close(200)
    card = next(c for c in hits("SIM-AXR15-H1", True) if c["id"] == job["id"])
    assert card["tag"] == ok["tag"] and a.get(folder15)["archived"] and raw(paper) == orig
    event(v, paper, ok["tag"], "reopen", 409, reason="دورة مراجعة داخلية أخرى")
    assert view(paper)["tag"] == ok["tag"]
    proof = {
        "ref": reg["source"]["ref"],
        "trainingOnly": True,
        "simulatedReview": "parallel TXT after OCR",
        "priceDZD": 8500000,
        "paidMinor": reg["source"]["ledger"]["paid"],
        "flowTip": reg["last"],
        "ledgerTip": reg["source"]["ledger"]["tip"],
        "filings": reg["seq"],
        "fileSha256": sha(orig),
        "ocrWords": sum(len(z) for z in ocr["data"]["pages"][0]["lines"]),
        "submittedTextSha": sha(text.encode()),
        "scanTip": ok["tag"],
        "closed": True,
    }
    dump("sale", proof)
    passed(
        "Closed sale is still retrievable by current text with identical original, but its transcript is locked"
    )
    backup()
dump("result", {"suite": mode, "ok": results, "count": len(results), "audit": maintenance()})
print("PASS", mode, len(results))
