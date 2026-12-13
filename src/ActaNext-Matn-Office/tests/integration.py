"""HTTP acceptance suite for our OWN disposable, isolated training deployment only.
Run before launching a background worker. No external HTTP targets or user files.
"""

from pathlib import Path
import os, subprocess as sp, uuid, threading, requests, time, io, json, base64, hashlib, copy, zipfile
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from docx import Document

root = Path(__file__).resolve().parents[1]
os.chdir(root)
base = os.environ["AX_QA_URL"]
secondary = os.environ["AX_QA_SECOND"]
assert urlparse(secondary).hostname in ("127.0.0.1", "localhost")
assert (
    urlparse(base).hostname in ("127.0.0.1", "localhost")
    and os.environ["AX_DEMO"] == "1"
    and os.environ["PGDATABASE"] == os.environ["AX_PG_DATABASE"]
    and os.environ["PGDATABASE"].endswith("_qa")
)


def run(*cmd, **kw):
    return sp.run(cmd, check=True, capture_output=True, text=True, **kw).stdout.strip()


def sql(s, user=None):
    return run("psql", "-XAtq", "-v", "ON_ERROR_STOP=1", *(["-U", user] if user else []), "-c", s)


def key():
    return "qa_" + uuid.uuid4().hex


results = []


def passed(label):
    results.append(label)
    print("OK %02d" % len(results), label, flush=True)


class Client:
    def __init__(self, name=""):
        self.name = name
        self.s = requests.Session()
        self.s.trust_env = False
        if name:
            self.s.headers["Authorization"] = (
                "Bearer " + self.send("POST", "session", {"login": name})["token"]
            )

    def req(self, method, path, body=None, expect=200, tag=None, k=None, raw=None, second=False):
        headers = {}
        if method not in ["GET", "DELETE"] and k is not False:
            headers["Idempotency-Key"] = k or key()
        if tag is not None:
            headers["If-Match"] = tag
        if raw is not None:
            headers["Content-Type"] = "application/json"
        resp = self.s.request(
            method,
            (secondary if second else base) + "/" + path,
            json=body,
            data=raw,
            headers=headers,
            timeout=12,
            allow_redirects=False,
        )
        assert resp.headers.get("X-Command-Id")
        assert resp.status_code in ([expect] if isinstance(expect, int) else expect), (
            self.name,
            method,
            path,
            resp.status_code,
            resp.text[:450],
        )
        return resp

    def send(self, *args, **kw):
        return self.req(*args, **kw).json()

    def get(self, path, expect=200):
        return self.send("GET", path, expect=expect)

    def post(self, path, body, expect=200, k=None):
        return self.send("POST", path, body, expect, k=k)


def pin(h):
    return {k: h[k] for k in ("revisionId", "contentSha256")}


def trans(client, h, action, expect=200, reason="", override=None):
    return client.post(
        act + "/reviews",
        {
            **pin(h),
            "action": action,
            "expectedStateVersion": override or h["stateVersion"],
            "reason": reason,
        },
        expect,
    )


def rendering(client, h, exp=202, **more):
    return client.post(
        act + "/renders",
        {
            **pin(h),
            "purpose": "review",
            "layoutVersionId": "review.ar.v1",
            "locales": ["ar"],
            "format": "docx",
            **more,
        },
        exp,
    )


def job(j):
    return a.get("jobs/" + j["id"])


def once():
    run("php", "bin/worker.php", "--once")


def submitter(i, client, tag, k, value, barrier):
    barrier.wait(4)
    return client.req(
        "PATCH",
        docpath,
        {"entries": [{"key": "seller", "value": value}]},
        (200, 412),
        tag,
        k,
        second=i == 1,
    )


def proof(client, kind, **fields):
    return client.post(
        file + "/evidence", {"key": kind, "generation": client.get(file)["generation"], **fields}, 201
    )


def csum(data):
    return hashlib.sha256(data).hexdigest()


def test_word(doc, data, ordinal):
    v = json.loads(
        run(
            "node",
            "--input-type=module",
            "-e",
            "import {reviewView} from './domain/document.mjs';import {readFileSync} from 'node:fs';console.log(JSON.stringify(reviewView(JSON.parse(readFileSync(0)))))",
            input=json.dumps(doc),
        )
    )
    expect = [v["notice"] + "   •   " + v["ref"] + "   •   مراجعة " + str(ordinal), v["title"]]
    for s in v["sections"]:
        expect += [s["head"], "".join(r["text"] for r in s["runs"])]
    w = Document(io.BytesIO(data))
    assert [p.text for p in w.paragraphs] == expect
    assert v["notice"] in w.sections[-1].footer.paragraphs[0].text
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        for n in z.namelist():
            ET.fromstring(z.read(n))
        assert z.read("word/document.xml").count(b"<w:bidi/>") >= len(expect) and b"w:bCs" in z.read(
            "word/document.xml"
        )
        assert not any("vba" in n.lower() or b'TargetMode="External"' in z.read(n) for n in z.namelist())
    return len(expect)


assert sql("select count(*) from ax.jobs where status in ('pending','running')") == "0", (
    "Stop other workers, clear own pending queue first"
)
no = Client()
no.get("workspace", 401)
no.post("session", {"login": "missing"}, 401)
no.send("POST", "session", expect=400, raw='{"login":"a","lo\\u0067in":"b"}')
for token in ["9.8", "9007199254740992", "-0", "1e3", '"\\u0000"']:
    no.send("POST", "session", expect=400, raw='{"login":' + token + "}")
passed("Unauthenticated access, duplicate escaped JSON keys, non-profile numbers and NUL rejected")
a = Client("oran.writer")
b = Client("oran.writer2")
v = Client("oran.reviewer")
reader = Client("oran.reader")
x = Client("tlemcen.writer")
x2 = Client("tlemcen.writer2")
xv = Client("tlemcen.reviewer")
assert a.get("workspace")["user"]["office"] == "oran" and not reader.get("workspace")["files"]
assert (
    a.get("act-types")["items"][0]["id"] == "sale.v1"
    and len(a.get("act-types/sale.v1/templates")["items"]) == 3
)
assert (
    sql(
        "select count(*) from pg_class where relnamespace='ax'::regnamespace and relkind='r' and not (relrowsecurity and relforcerowsecurity)"
    )
    == "0"
)
assert sql("select count(*) from ax.dossiers", "ax_limited") == "0"
assert (
    int(sql("begin;set local ax.office='oran';select count(*) from ax.dossiers;commit", "ax_limited"))
    > 0
)
passed("Two offices, active demo members, manifests, mandatory RLS and empty default scope")
form = {
    "type": "flat",
    "sellers": [
        {"kind": "person", "name": "عبد القادر عابد", "share": "١/٣"},
        {"kind": "person", "name": "عبد القادر عابد", "share": "٢/٣"},
    ],
    "buyer": {"kind": "person", "name": "جميلة التجريبية"},
    "date": "2026-12-12",
    "address": "إقامة الربيع، عمارة التجربة 5، وهران",
    "titleNo": "LAB-248-SIM",
    "area": "٩٢,٥٠",
    "price": "٨٬٥٠٠٬٠٠٠",
    "delivery": "2027-01-13",
    "city": "وهران",
}
reader.post("dossiers", {"form": form}, 403)
a.post("dossiers", {"form": form, "officeId": "tlemcen"}, 422)
req = key()
created = a.post("dossiers", {"form": form}, 201, k=req)
file = "dossiers/" + created["id"]
repeat = a.req("POST", "dossiers", {"form": form}, 201, k=req)
assert (
    created == repeat.json()
    and repeat.headers["X-Command-Id"] == a.get(file)["events"][0]["details"]["command"]
)
a.post("dossiers", {"form": dict(form, area="55")}, 409, k=req)
for z in (x, x2, xv, reader):
    z.get(file, 404)
assert all(f["id"] != created["id"] for f in x.get("workspace")["files"])
passed("Replay create, different intent blocked and cross-file visibility absent")
ff = a.get(file)
assert ff["generation"] == 1
badform = copy.deepcopy(form)
badform["sellers"][0]["share"] = "2/3"
a.send("PUT", file + "/intake", {"form": badform, "generation": 1})
a.send("PUT", file + "/intake", {"form": form, "generation": 1}, 409)
a.post(file + "/acts", {"generation": 2, "templateVersionId": "sale.flat.v1_2"}, 422)
assert a.get(file)["act"] is None
a.send("PUT", file + "/intake", {"form": form, "generation": 2})
a.post(file + "/acts", {"generation": 3, "templateVersionId": "sale.land.v1_1"}, 422)
h = a.post(file + "/acts", {"generation": 3, "templateVersionId": "sale.flat.v1_2"}, 201)
act = "acts/" + h["id"]
docpath = act + "/document"
assert h["ordinal"] == 1 and a.get(file)["form"]["area"] == "92.5"
a.post(file + "/acts", {"generation": 4, "templateVersionId": "sale.flat.v1_2"}, 409)
passed("Intake version conflict, mismatched model, invalid shares and second act rejected")
r = b.req("GET", docpath)
d = r.json()
etag = r.headers["ETag"]
assert (
    r.headers["X-Content-SHA256"] == h["contentSha256"] and r.headers["X-Revision-Id"] == h["revisionId"]
)
assert len({s["partyVersionId"] for s in d["roles"]}) == 3 and [
    s["numerator"] for s in d["assets"][0]["shares"]
] == [1, 2]
assert a.post(docpath + "/validate", pin(h))["notes"]
trans(a, h, "submit", 422)
passed("Two sellers with the same name, exact 1/3 + 2/3, three distinct party-version links")
assert a.send("PUT", docpath, d, 428)["code"] == "PRECONDITION"
a.send("PUT", docpath, d, 400, "W/" + etag)
a.send("PUT", docpath, d, 400, etag, k=False)
for path in [act, docpath, act + "/revisions", act + "/audit", act + "/revisions/" + h["revisionId"]]:
    x.get(path, 404)
assert not a.send("PUT", docpath, d, tag=etag)["changed"]
assert len(a.get(act + "/revisions")["items"]) == 1
passed("Strong If-Match enforced; read and no-op write add no revision")
for fn in (
    lambda z: z["clauses"].pop(),
    lambda z: z.update(testOnly=False),
    lambda z: z["clauses"][0]["variants"]["ar"]["runs"].append(
        z["clauses"][0]["variants"]["ar"]["runs"][1]
    ),
):
    diff = copy.deepcopy(d)
    fn(diff)
    a.send("PUT", docpath, diff, 422, etag)
passed("Protected clause, forged trust flag and repeated occurrence id cannot be persisted")
for vals in [("الأول", "الثاني"), ("الثاني", "الأول")]:
    assert (
        a.send(
            "PATCH",
            docpath,
            {
                "entries": [{"key": "seller", "value": z} for z in vals]
                + [{"key": "titleNo", "value": "REF-IGNORED"}]
            },
            422,
            etag,
        )["code"]
        == "CONFLICT"
    )
assert d == a.get(docpath)
passed("Conflicting batch B/C rejected atomically in both orders")
proof(a, "sellerId", sample=True)
proof(a, "buyerId", sample=True)
proof(a, "title", sample=True)
ff = a.get(file)
item = next(f for f in ff["proofs"] if f["key"] == "title")
assert a.post(docpath + "/validate", pin(h))["ready"]
a.post(file + "/evidence/withdraw", {"generation": ff["generation"], "key": "title", "id": item["id"]})
a.get(file + "/evidence/" + item["id"], 404)
assert trans(a, h, "submit", 422)["code"] == "NOT_READY"
assert a.get(act)["state"] == "draft"
passed("Required proof withdrawal blocks submission; detached item no longer downloadable")
entries = {"entries": [{"key": "seller", "value": "عبد القادر الأول"}, {"key": "seller", "value": ""}]}
k1 = key()
rv = b.send("PATCH", docpath, entries, 200, etag, k1)
assert rv["ordinal"] == 2
assert b.send("PATCH", docpath, entries, 200, etag, k1) == rv
assert (
    sum(
        1
        for c in a.get(docpath)["clauses"]
        for r in c["variants"]["ar"]["runs"]
        if r.get("key") == "seller"
    )
    == 3
)
assert a.get(file)["form"]["sellers"][1]["name"] == form["sellers"][1]["name"]
assert a.get(file)["form"]["sellers"][0]["name"] == "عبد القادر الأول"
passed(
    "A: save despite missing evidence, linked changes, retry after lost reply and projection consistency"
)
v.post(file + "/assignments", {"member": "writer2", "allow": False})
b.get(file, 404)
b.send("PATCH", docpath, entries, 404, etag, k1)
v.post(file + "/assignments", {"member": "writer2", "allow": True})
assert b.send("PATCH", docpath, entries, 200, etag, k1) == rv
v.post(file + "/assignments", {"member": "reader", "allow": True})
assert reader.get(file)["act"]["ordinal"] == 2
reader.send("PUT", docpath, d, 403, etag)
v.post(file + "/assignments", {"member": "reader", "allow": False})
reader.get(file, 404)
passed("Revocation enforced even before replay; read-only grant never permits writing")
img = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMBAFte7YkAAAAASUVORK5CYII="
)
a.post(
    file + "/evidence",
    {"key": "title", "name": "SIM.txt", "generation": a.get(file)["generation"], "content": "dGVzdA=="},
    422,
)
proof(a, "title", sample=False, name="مرجع تجريبي.png", content=base64.b64encode(img).decode())
f = next(f for f in a.get(file)["proofs"] if f["key"] == "title")
p = file + "/evidence/" + f["id"]
assert a.req("GET", p).content == img and f["sha"] == csum(img)
x.get(p, 404)
assert b.post(docpath + "/validate", pin(rv))["ready"]
passed("Actual synthetic PNG ingress, MIME filtering, file ACL, byte hash and revalidation")


# Guarantee overlap: hold this one synthetic dossier lock, release only after two independent HTTP transactions are queued.
def race(same=False):
    tag = a.get(act)["etag"]
    kn = key()
    bar = threading.Barrier(2)
    q = sp.Popen(["psql", "-XqAt", "-v", "ON_ERROR_STOP=1"], stdin=sp.PIPE, stdout=sp.PIPE, text=True)

    def command(cmd):
        q.stdin.write(cmd + "\n")
        q.stdin.flush()
        return q.stdout.readline().strip()

    try:
        assert (
            command(
                "BEGIN;SELECT dossier_id FROM ax.dossiers WHERE dossier_id='"
                + created["id"]
                + "' FOR UPDATE;"
            )
            == created["id"]
        )
        with ThreadPoolExecutor(2) as pool:
            reqs = [
                pool.submit(submitter, i, c, tag, k, name, bar)
                for i, (c, k, name) in enumerate(
                    [
                        (a, kn, "تعديل مطابق" if same else "البائع التجريبي الأول"),
                        (
                            a if same else b,
                            kn if same else key(),
                            "تعديل مطابق" if same else "البائع التجريبي الثاني",
                        ),
                    ]
                )
            ]
            deadline = time.monotonic() + 2.5
            n = 0
            while time.monotonic() < deadline and n < 2:
                n = int(
                    sql(
                        "SELECT count(*) FROM pg_stat_activity WHERE usename='ax_limited' AND datname=current_database() AND wait_event_type='Lock' AND query LIKE 'SELECT d.* FROM dossiers d%';"
                    )
                )
            if n < 2:
                print(
                    sql(
                        "SELECT pid,usename,wait_event_type,wait_event,left(query,140) FROM pg_stat_activity WHERE datname=current_database() and pid<>pg_backend_pid()"
                    )
                )
            q.stdin.write("COMMIT;\n")
            q.stdin.flush()
            res = [f.result() for f in reqs]
            assert n >= 2, "Need at least two PHP HTTP workers and a PostgreSQL admin for this QA suite."
    finally:
        q.stdin.close()
        q.wait(timeout=8)
    return res


races = race()
assert sorted(r.status_code for r in races) == [200, 412]
assert a.get(act)["ordinal"] == 3
passed("Two observed simultaneous PostgreSQL writers from one head → one 200, one 412")
same = race(True)
assert same[0].json() == same[1].json() and same[0].status_code == same[1].status_code == 200
assert a.get(act)["ordinal"] == 4
passed("Two observed simultaneous equivalent requests → one change and one immutable receipt")
# Enforce a failure inside our isolated DB at the very last step in this synthetic command.
hr = a.get(act)
kc = key()
before = a.get(file)
op = "qa_fail_" + uuid.uuid4().hex[:10]
try:
    sql(
        f"CREATE FUNCTION ax.{op}() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN RAISE EXCEPTION 'QA receipt failure'; END;$$; CREATE TRIGGER {op} BEFORE INSERT ON ax.receipts FOR EACH ROW WHEN (NEW.request_key='{kc}') EXECUTE FUNCTION ax.{op}();"
    )
    a.send("PATCH", docpath, {"entries": [{"key": "price", "value": "11111"}]}, 503, hr["etag"], kc)
    assert a.get(file) == before
finally:
    sql(f"DROP TRIGGER IF EXISTS {op} ON ax.receipts; DROP FUNCTION IF EXISTS ax.{op}();")
passed("Injected receipt failure rolls back head, revision, projection, audit and outbox")
h = a.get(act)
assert (
    a.send("PATCH", docpath, {"entries": [{"key": "price", "value": "11111"}]}, 200, h["etag"], kc)[
        "ordinal"
    ]
    == 5
)
rr = a.get(act)
rest = a.post(
    act + "/restorations",
    {**pin(rr), "fromRevisionId": hr["revisionId"], "reason": "الرجوع إلى الثمن قبل الاختبار"},
)
assert (
    rest["contentSha256"] == hr["contentSha256"]
    and rest["ordinal"] == 6
    and rest["revisionId"] != hr["revisionId"]
)
a.post(act + "/restorations", {**pin(rr), "fromRevisionId": hr["revisionId"], "reason": "قديم"}, 409)
assert a.get(file)["form"]["price"] == "8500000"
passed("Retry after rollback; append-only restore with older content digest, no history rewrite")
h = a.get(act)
snap = a.get(docpath)
snap["fields"][0]["value"] = "عبد القادر عابد"
snap["clauses"][3]["variants"]["ar"]["runs"].append(
    {"type": "text", "text": "\nمرجع اختبار: أ & ب <C>.", "bold": True}
)
h = a.send("PUT", docpath, snap, tag=h["etag"])
snap = a.get(docpath)
assert h["ordinal"] == 7
trans(a, h, "submit")
h = a.get(act)
a.send("PUT", docpath, snap, 409, h["etag"])
trans(a, h, "approve", 403)
trans(v, h, "approve", 409, override=1)
v.post(act + "/comments", {**pin(h), "clauseId": "payment", "body": "يرجى تدقيق الثمن."}, 201)
assert b.get(file)["comments"][0]["revision"] == h["revisionId"]
trans(v, h, "return", 422)
rendering(v, h, 422, purpose="final")
rendering(v, h, 422, format="pdf")
rendering(v, h, 409, contentSha256="0" * 64)
passed(
    "Frozen review, writer self-approval refused, stale state refused, revision-bound comment and no final output"
)
j = rendering(v, h)
assert job(j)["state"] == "pending"
assert rendering(a, h)["id"] == j["id"]
x.get("jobs/" + j["id"], 404)
trans(v, h, "return", reason="تدقيق الأسماء")
head2 = a.get(act)
nh = a.send(
    "PATCH", docpath, {"entries": [{"key": "buyer", "value": "مشتري الرأس الأحدث"}]}, tag=head2["etag"]
)
assert nh["ordinal"] == 8
once()
result = job(j)
assert result["state"] == "done", result
report = "artifacts/" + result["resultId"]
docx = a.req("GET", report)
assert csum(docx.content) == result["digest"] == docx.headers["X-Bytes-SHA256"]
assert "r7.docx" in docx.headers["Content-Disposition"]
x.get(report, 404)
n = test_word(snap, docx.content, 7)
assert n == 14
assert b"PK" == docx.content[:2]
assert snap == a.get(act + "/revisions/" + h["revisionId"])["cdm"]
assert snap != a.get(docpath)
passed(
    "Pinned Word r7 executed after head r8: all 14 body paragraphs, XML, CRC, footer, RTL, hash and ACL"
)
assert rendering(a, h)["resultId"] == result["resultId"]
assert a.req("GET", report).content == docx.content
j2 = rendering(b, nh)
v.post(file + "/assignments", {"member": "writer2", "allow": False})
b.get(report, 404)
once()
assert job(j2)["state"] == "failed" and job(j2)["code"] == "DENIED"
v.post(file + "/assignments", {"member": "writer2", "allow": True})
assert rendering(a, nh)["id"] == j2["id"]
once()
assert job(j2)["state"] == "done"
passed("Artifact reuse and worker re-authorization after withdrawal, then controlled retry")
trans(a, nh, "submit")
trans(v, a.get(act), "approve")
assert a.get(act)["state"] == "approved"
a.send("PUT", docpath, snap, 409, nh["etag"])
trans(v, a.get(act), "reopen", reason="تصحيح المسودة")
assert a.get(act)["state"] == "draft"
a.post(file + "/archive", {"generation": a.get(file)["generation"], "archived": True})
a.send("PUT", docpath, snap, 409, nh["etag"])
a.post(file + "/archive", {"generation": a.get(file)["generation"], "archived": False})
passed("Independent acceptance, explicit reopening, archive lock and return")
for command in [
    "UPDATE ax.revisions SET summary=summary",
    "UPDATE ax.audit_events SET action=action",
    "DELETE FROM ax.reviews",
]:
    # An admin transaction is deliberately rolled back even if an immutability trigger was absent.
    try:
        sql("BEGIN;" + command + ";ROLLBACK;")
        raise AssertionError("missing immutable guard")
    except sp.CalledProcessError as ex:
        assert "APPEND_ONLY" in ex.stderr
assert (
    sql(
        "SELECT count(*) FROM ax.audit_events e FULL JOIN ax.outbox o USING(office_id,event_id) WHERE o.event_id IS NULL OR e.event_id IS NULL"
    )
    == "0"
)
assert sql("SELECT count(*) FROM ax.revisions r WHERE act_id='" + h["id"] + "'") == "8"
passed("Immutable revisions, decisions and audit events, one outbox item per event")
# Repeat the workflow from a different tenant, including evidence gating, permission withdrawal and rendering.
y = x.post("dossiers", {"form": form}, 201)
file2 = "dossiers/" + y["id"]
yf = x.post(file2 + "/acts", {"generation": 1, "templateVersionId": "sale.flat.v1_2"}, 201)
act2 = "acts/" + yf["id"]
x.post(act2 + "/reviews", {**pin(yf), "action": "submit", "expectedStateVersion": 1}, 422)
for g, kind in enumerate(["sellerId", "buyerId", "title"], 2):
    x.post(file2 + "/evidence", {"generation": g, "key": kind, "sample": True}, 201)
yreq = key()
yy = x2.send("PATCH", act2 + "/document", entries, tag=yf["etag"], k=yreq)
x.send("PUT", act2 + "/document", x.get(act2 + "/document"), 412, yf["etag"])
xv.post(file2 + "/assignments", {"member": "writer2", "allow": False})
x2.send("PATCH", act2 + "/document", entries, 404, yf["etag"], yreq)
x.post(act2 + "/reviews", {**pin(yy), "action": "submit", "expectedStateVersion": yy["stateVersion"]})
xv.post(
    act2 + "/reviews", {**pin(yy), "action": "approve", "expectedStateVersion": yy["stateVersion"] + 1}
)
yjob = x.post(
    act2 + "/renders",
    {
        **pin(yy),
        "purpose": "review",
        "layoutVersionId": "review.ar.v1",
        "locales": ["ar"],
        "format": "docx",
    },
    202,
)
once()
yyid = x.get("jobs/" + yjob["id"])["resultId"]
test_word(x.get(act2 + "/document"), x.req("GET", "artifacts/" + yyid).content, 2)
for p in ("artifacts/" + yyid, file2, act2, act2 + "/revisions", "jobs/" + yjob["id"]):
    a.get(p, 404)
passed(
    "Second office repeats missing proof, stale edit, revocation, review, acceptance, Word and reverse isolation"
)
z = Client("oran.reader")
z.send("DELETE", "session")
z.get("workspace", 401)
passed("Logout invalidates server session")
meta = {
    "passed": len(results),
    "tests": results,
    "word": {
        "pinned": 7,
        "headAtExecution": 8,
        "sha256": result["digest"],
        "checkedParagraphs": n,
        "bytes": len(docx.content),
    },
    "postgres": sql("SHOW server_version"),
    "php": run("php", "-r", "echo PHP_VERSION;"),
    "node": run("node", "-v"),
}
(root / "qa").mkdir(exist_ok=True)
(root / "qa/integration.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
(root / "qa/verified-r7.docx").write_bytes(docx.content)
print(f"{len(results)} groups passed")
