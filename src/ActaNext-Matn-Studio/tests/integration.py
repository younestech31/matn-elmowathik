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
    return run(
        "psql",
        "-XAtq",
        "-v",
        "ON_ERROR_STOP=1",
        *(["-U", user] if user else []),
        "-c",
        s,
    )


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

    def req(
        self,
        method,
        path,
        body=None,
        expect=200,
        tag=None,
        k=None,
        raw=None,
        second=False,
    ):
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
        file + "/evidence",
        {"key": kind, "generation": client.get(file)["generation"], **fields},
        201,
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
    expect = [
        v["notice"] + "   •   " + v["ref"] + "   •   مراجعة " + str(ordinal),
        v["title"],
    ]
    for s in v["sections"]:
        expect += [s["head"], "".join(r["text"] for r in s["runs"])]
    w = Document(io.BytesIO(data))
    assert [p.text for p in w.paragraphs] == expect
    assert v["notice"] in w.sections[-1].footer.paragraphs[0].text
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        for n in z.namelist():
            ET.fromstring(z.read(n))
        assert z.read("word/document.xml").count(b"<w:bidi/>") >= len(
            expect
        ) and b"w:bCs" in z.read("word/document.xml")
        assert not any(
            "vba" in n.lower() or b'TargetMode="External"' in z.read(n)
            for n in z.namelist()
        )
    return len(expect)


assert (
    sql("select count(*) from ax.jobs where status in ('pending','running')") == "0"
), "Stop other workers, clear own pending queue first"
no = Client()
no.get("workspace", 401)
no.post("session", {"login": "missing"}, 401)
no.send("POST", "session", expect=400, raw='{"login":"a","lo\\u0067in":"b"}')
for token in ["9.8", "9007199254740992", "-0", "1e3", '"\\u0000"']:
    no.send("POST", "session", expect=400, raw='{"login":' + token + "}")
passed(
    "Unauthenticated access, duplicate escaped JSON keys, non-profile numbers and NUL rejected"
)
a = Client("oran.writer")
b = Client("oran.writer2")
v = Client("oran.reviewer")
reader = Client("oran.reader")
x = Client("tlemcen.writer")
x2 = Client("tlemcen.writer2")
xv = Client("tlemcen.reviewer")
assert (
    a.get("workspace")["user"]["office"] == "oran"
    and not reader.get("workspace")["files"]
)
assert (
    a.get("act-types")["items"][0]["id"] == "sale.v1"
    and len(a.get("act-types/sale.v1/templates")["items"]) == 4
    and {r["id"] for r in a.get("act-types/sale.v1/templates")["items"]}
    >= {"sale.flat.v1_2", "sale.land.v1_1", "sale.house.v1"}
)
assert (
    sql(
        "select count(*) from pg_class where relnamespace='ax'::regnamespace and relkind='r' and not (relrowsecurity and relforcerowsecurity)"
    )
    == "0"
)
assert sql("select count(*) from ax.dossiers", "ax_limited") == "0"
assert (
    int(
        sql(
            "begin;set local ax.office='oran';select count(*) from ax.dossiers;commit",
            "ax_limited",
        )
    )
    > 0
)
passed(
    "Two offices, active demo members, manifests, mandatory RLS and empty default scope"
)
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
h = a.post(
    file + "/acts", {"generation": 3, "templateVersionId": "sale.flat.v1_2"}, 201
)
act = "acts/" + h["id"]
docpath = act + "/document"
assert h["ordinal"] == 1 and a.get(file)["form"]["area"] == "92.5"
a.post(file + "/acts", {"generation": 4, "templateVersionId": "sale.flat.v1_2"}, 409)
passed(
    "Intake version conflict, mismatched model, invalid shares and second act rejected"
)
r = b.req("GET", docpath)
d = r.json()
etag = r.headers["ETag"]
assert (
    r.headers["X-Content-SHA256"] == h["contentSha256"]
    and r.headers["X-Revision-Id"] == h["revisionId"]
)
assert len({s["partyVersionId"] for s in d["roles"]}) == 3 and [
    s["numerator"] for s in d["assets"][0]["shares"]
] == [1, 2]
assert a.post(docpath + "/validate", pin(h))["notes"]
trans(a, h, "submit", 422)
passed(
    "Two sellers with the same name, exact 1/3 + 2/3, three distinct party-version links"
)
assert a.send("PUT", docpath, d, 428)["code"] == "PRECONDITION"
a.send("PUT", docpath, d, 400, "W/" + etag)
a.send("PUT", docpath, d, 400, etag, k=False)
for path in [
    act,
    docpath,
    act + "/revisions",
    act + "/audit",
    act + "/revisions/" + h["revisionId"],
]:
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
passed(
    "Protected clause, forged trust flag and repeated occurrence id cannot be persisted"
)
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
a.post(
    file + "/evidence/withdraw",
    {"generation": ff["generation"], "key": "title", "id": item["id"]},
)
a.get(file + "/evidence/" + item["id"], 404)
assert trans(a, h, "submit", 422)["code"] == "NOT_READY"
assert a.get(act)["state"] == "draft"
passed(
    "Required proof withdrawal blocks submission; detached item no longer downloadable"
)
entries = {
    "entries": [
        {"key": "seller", "value": "عبد القادر الأول"},
        {"key": "seller", "value": ""},
    ]
}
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
    {
        "key": "title",
        "name": "SIM.txt",
        "generation": a.get(file)["generation"],
        "content": "dGVzdA==",
    },
    422,
)
proof(
    a,
    "title",
    sample=False,
    name="مرجع تجريبي.png",
    content=base64.b64encode(img).decode(),
)
f = next(f for f in a.get(file)["proofs"] if f["key"] == "title")
p = file + "/evidence/" + f["id"]
assert a.req("GET", p).content == img and f["sha"] == csum(img)
x.get(p, 404)
assert b.post(docpath + "/validate", pin(rv))["ready"]
passed(
    "Actual synthetic PNG ingress, MIME filtering, file ACL, byte hash and revalidation"
)


# Guarantee overlap: hold this one synthetic dossier lock, release only after two independent HTTP transactions are queued.
def race(same=False):
    tag = a.get(act)["etag"]
    kn = key()
    bar = threading.Barrier(2)
    q = sp.Popen(
        ["psql", "-XqAt", "-v", "ON_ERROR_STOP=1"],
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        text=True,
    )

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
            assert n >= 2, (
                "Need at least two PHP HTTP workers and a PostgreSQL admin for this QA suite."
            )
    finally:
        q.stdin.close()
        q.wait(timeout=8)
    return res


races = race()
assert sorted(r.status_code for r in races) == [200, 412]
assert a.get(act)["ordinal"] == 3
passed("Two observed simultaneous PostgreSQL writers from one head → one 200, one 412")
same = race(True)
assert (
    same[0].json() == same[1].json()
    and same[0].status_code == same[1].status_code == 200
)
assert a.get(act)["ordinal"] == 4
passed(
    "Two observed simultaneous equivalent requests → one change and one immutable receipt"
)
# Enforce a failure inside our isolated DB at the very last step in this synthetic command.
hr = a.get(act)
kc = key()
before = a.get(file)
op = "qa_fail_" + uuid.uuid4().hex[:10]
try:
    sql(
        f"CREATE FUNCTION ax.{op}() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN RAISE EXCEPTION 'QA receipt failure'; END;$$; CREATE TRIGGER {op} BEFORE INSERT ON ax.receipts FOR EACH ROW WHEN (NEW.request_key='{kc}') EXECUTE FUNCTION ax.{op}();"
    )
    a.send(
        "PATCH",
        docpath,
        {"entries": [{"key": "price", "value": "11111"}]},
        503,
        hr["etag"],
        kc,
    )
    assert a.get(file) == before
finally:
    sql(
        f"DROP TRIGGER IF EXISTS {op} ON ax.receipts; DROP FUNCTION IF EXISTS ax.{op}();"
    )
passed(
    "Injected receipt failure rolls back head, revision, projection, audit and outbox"
)
h = a.get(act)
assert (
    a.send(
        "PATCH",
        docpath,
        {"entries": [{"key": "price", "value": "11111"}]},
        200,
        h["etag"],
        kc,
    )["ordinal"]
    == 5
)
rr = a.get(act)
rest = a.post(
    act + "/restorations",
    {
        **pin(rr),
        "fromRevisionId": hr["revisionId"],
        "reason": "الرجوع إلى الثمن قبل الاختبار",
    },
)
assert (
    rest["contentSha256"] == hr["contentSha256"]
    and rest["ordinal"] == 6
    and rest["revisionId"] != hr["revisionId"]
)
a.post(
    act + "/restorations",
    {**pin(rr), "fromRevisionId": hr["revisionId"], "reason": "قديم"},
    409,
)
assert a.get(file)["form"]["price"] == "8500000"
passed(
    "Retry after rollback; append-only restore with older content digest, no history rewrite"
)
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
v.post(
    act + "/comments",
    {**pin(h), "clauseId": "payment", "body": "يرجى تدقيق الثمن."},
    201,
)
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
    "PATCH",
    docpath,
    {"entries": [{"key": "buyer", "value": "مشتري الرأس الأحدث"}]},
    tag=head2["etag"],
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
passed(
    "Artifact reuse and worker re-authorization after withdrawal, then controlled retry"
)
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
yf = x.post(
    file2 + "/acts", {"generation": 1, "templateVersionId": "sale.flat.v1_2"}, 201
)
act2 = "acts/" + yf["id"]
x.post(
    act2 + "/reviews", {**pin(yf), "action": "submit", "expectedStateVersion": 1}, 422
)
for g, kind in enumerate(["sellerId", "buyerId", "title"], 2):
    x.post(file2 + "/evidence", {"generation": g, "key": kind, "sample": True}, 201)
yreq = key()
yy = x2.send("PATCH", act2 + "/document", entries, tag=yf["etag"], k=yreq)
x.send("PUT", act2 + "/document", x.get(act2 + "/document"), 412, yf["etag"])
xv.post(file2 + "/assignments", {"member": "writer2", "allow": False})
x2.send("PATCH", act2 + "/document", entries, 404, yf["etag"], yreq)
x.post(
    act2 + "/reviews",
    {**pin(yy), "action": "submit", "expectedStateVersion": yy["stateVersion"]},
)
xv.post(
    act2 + "/reviews",
    {**pin(yy), "action": "approve", "expectedStateVersion": yy["stateVersion"] + 1},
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
# Studio acceptance: this is a continuation on the same disposable cluster so the backup runs over both generations.
previousCount = len(results)
first = a.get("studio")["releases"][0]
assert (
    first["creator"] == "writer"
    and first["by"] == "reviewer"
    and first["kind"] == "template"
)
assert reader.get("studio")["items"] == [] and reader.get("studio")["log"] == []
assert first["releaseId"] != x.get("studio")["releases"][0]["releaseId"]
assert not any(
    g["releaseId"] == first["releaseId"] for g in x.get("studio")["releases"]
)
assert (
    sql(
        "SELECT count(*) FROM pg_class WHERE relname IN ('studio_journal','mandate_versions','mandate_checks') AND relrowsecurity AND relforcerowsecurity"
    )
    == "3"
)
for table in ["studio_journal", "mandate_versions", "mandate_checks"]:
    assert sql("SELECT count(*) FROM ax." + table, "ax_limited") == "0"
passed(
    "Journal, mandates and checks enforce tenant RLS; only published snapshots are returned to readers"
)


def current(t):
    return next(e for e in a.get("studio")["items"] if e["id"] == t["id"])


def change(user, t, action, expected=200, k=None, **payload):
    return user.post(
        "studio/items/" + t["id"] + "/changes",
        {"expected": t["seq"], "eventSha": t["eventSha"], "action": action, **payload},
        expected,
        k,
    )


snippet = {
    "kind": "clause",
    "category": "التسليم",
    "when": "represented",
    "type": "flat",
    "name": "تسليم محضر المعاينة",
    "text": "يُعرض محضر المعاينة على {{unknown}}.",
}
newItem = {"action": "save", "expected": 0, "recipe": snippet}
for account in [reader, v]:
    account.post("studio/items", newItem, 403)
request = key()
item = a.post("studio/items", newItem, 201, request)
assert a.post("studio/items", newItem, 201, request) == item
assert not change(a, item, "save", recipe=snippet)["changed"]
change(a, item, "submit", 422)
change(b, item, "save", 403, recipe=snippet)
change(a, item, "publish", 403)
change(x, item, "save", 404, recipe=snippet)
snippet["text"] = (
    "يُعرض محضر المعاينة على **{{buyer}}** عند التسليم بتاريخ {{delivery}}."
)
a.post("studio/items", newItem, 409, request)
change(a, item, "submit", 409, eventSha="0" * 64)
changed = change(a, item, "save", recipe=snippet)
assert changed["seq"] == 2 and changed["changed"]
change(a, item, "save", 409, recipe=snippet)
passed(
    "New clause: replay, intent mismatch, creator-only, cross-office, stale seq/hash, no-op and unknown-token publication gate"
)
reviewing = change(a, changed, "submit")
change(a, reviewing, "save", 409, recipe=snippet)
change(v, reviewing, "publish", 422, recipe=snippet)
change(v, reviewing, "return", 422)
back = change(v, reviewing, "return", reason="يُراجع لفظ التسليم في المثال")
assert current(item)["reason"] == "يُراجع لفظ التسليم في المثال"
snippet["text"] += " هذه الصيغة مثال للتدريب."
waiting = change(a, change(a, back, "save", recipe=snippet), "submit")
# Same reviewed snapshot, two independent requests: exactly one transition.
bar = threading.Barrier(2)


def publish_once(n):
    bar.wait(timeout=5)
    return v.req(
        "POST",
        "studio/items/" + item["id"] + "/changes",
        {
            "expected": waiting["seq"],
            "eventSha": waiting["eventSha"],
            "action": "publish",
        },
        (200, 409),
        second=n == 1,
    )


with ThreadPoolExecutor(2) as workers:
    attempts = list(workers.map(publish_once, [0, 1]))
assert sorted(r.status_code for r in attempts) == [200, 409]
custom = next(r.json() for r in attempts if r.status_code == 200)
assert custom["releaseId"] and custom["version"] == "1.0.0"
assert len([e for e in reader.get("studio")["releases"] if e["id"] == item["id"]]) == 1
passed(
    "Frozen submission, return reason, resubmit and two HTTP publishers yield one durable office clause"
)

training_form = json.loads(
    run(
        "node",
        "--input-type=module",
        "-e",
        "import {exampleForm} from './domain/studio.mjs';console.log(JSON.stringify(exampleForm('flat','company')))",
    )
)
training_form["chosen"] = first["releaseId"]
x.post("dossiers", {"form": training_form}, 404)
a.post("dossiers", {"form": dict(training_form, type="land")}, 422)
a.post("dossiers", {"form": dict(training_form, chosen=custom["releaseId"])}, 404)
fid = a.post("dossiers", {"form": training_form}, 201)["id"]
file = "dossiers/" + fid
proof(a, "mandate.seller", sample=True)
proof(a, "register.seller", sample=True)
g = a.get(file)["generation"]
a.post(
    file + "/evidence", {"key": "mandate.buyer", "generation": g, "sample": True}, 422
)
mod = copy.deepcopy(training_form)
mod["sellers"][0]["agent"]["number"] = "SIM-ENT-781"
g = a.send("PUT", file + "/intake", {"form": mod, "generation": g})["generation"]
assert not a.get(file)["proofs"]
passed(
    "Wrong class, non-template, unavailable office release and orphan evidence refused; changed intake detaches old authority samples"
)
head = a.post(
    file + "/acts", {"templateVersionId": first["releaseId"], "generation": g}, 201
)
act = "acts/" + head["id"]
docpath = act + "/document"
head = a.get(act)
d = a.get(docpath)
assert (
    d["edition"]["sourceSha"] == first["sourceSha"]
    and d["clauses"][-2]["uid"] == "authority"
)
assert next(r for r in d["roles"] if r["id"] == "agent.seller")["role"] == "manager"
assert (
    sql("SELECT count(*) FROM ax.mandate_versions WHERE act_id='" + head["id"] + "'")
    == "1"
)
for corrupt in [
    lambda c: c["clauses"].pop(-2),
    lambda c: c["roles"][-1].update(representsRoleId="buyer"),
    lambda c: c["edition"].update(plan=False),
    lambda c: c["clauses"][0].update(originVersionId=custom["releaseId"]),
]:
    test = copy.deepcopy(d)
    corrupt(test)
    a.send("PUT", docpath, test, 422, head["etag"])
for name in ["proof", "verification", "field"]:
    assert name in {
        e["type"] for e in a.post(docpath + "/validate", pin(head))["errors"]
    }
rendering(a, head, 422)
passed(
    "New contract materializes template, immutable role edges and protected authority; no spoofed origin, rules or incomplete Word"
)


def patch_head(h, values, exp=200):
    return a.send(
        "PATCH",
        docpath,
        {"entries": [{"key": k, "value": value} for k, value in values.items()]},
        exp,
        h["etag"],
    )


patch_head(head, {"extra.keys": "1.2"}, 422)
h2 = patch_head(
    head,
    {"extra.keys": "٣", "extra.receipt": "SIM-PV-031", "power.scope.seller": "شراء"},
)
assert (
    h2["ordinal"] == 2
    and len(
        [
            e
            for e in a.post(docpath + "/validate", pin(h2))["errors"]
            if e["type"] == "mandate"
        ]
    )
    == 1
)
rendering(a, h2, 422)
checkpath = act + "/mandates"


def checkReq(h, role="seller", prior=None, verdict="verify", reason=""):
    return {
        **pin(h),
        "roleId": role,
        "priorId": prior,
        "verdict": verdict,
        "reason": reason,
        "generation": a.get(file)["generation"],
    }


wrong = checkReq(h2)
v.post(checkpath, wrong, 422)
a.post(checkpath, wrong, 403)
h3 = patch_head(h2, {"power.scope.seller": "بيع"})
assert (
    sql("SELECT count(*) FROM ax.mandate_versions WHERE act_id='" + head["id"] + "'")
    == "2"
)
assert a.get(docpath)["roles"] == d["roles"]
assert a.get(file)["form"]["sellers"][0]["agent"]["number"] == "SIM-ENT-781"
passed(
    "Typed inputs and scope guards; correcting scope reuses immutable mandate digest while document revision increases"
)

lib = act + "/library-clauses"


def addlib(h, name, target="property"):
    return {**pin(h), "libraryId": name, "afterUid": target}


a.post(lib, addlib(h2, custom["releaseId"]), 409)
v.post(lib, addlib(h3, custom["releaseId"]), 403)
for inval, target in [
    ("lib.coowners.1", None),
    ("lib.bounds.1", None),
    ("lib.keys.1", "authority"),
]:
    a.post(lib, addlib(h3, inval, target), 422)
other = x.get("studio")["releases"][0]
a.post(lib, addlib(h3, other["releaseId"]), 404)
kadd = key()
h4 = a.post(lib, addlib(h3, custom["releaseId"]), k=kadd)
assert a.post(lib, addlib(h3, custom["releaseId"]), k=kadd) == h4
assert h4["ordinal"] == 4 and h4["inserted"]
a.post(lib, addlib(h4, custom["releaseId"]), 422)
saved_doc = a.get(docpath)
assert (
    saved_doc["clauses"][3]["originVersionId"] == custom["releaseId"]
    and saved_doc["clauses"][3]["uid"] == h4["inserted"]
)
assert [
    r["key"]
    for r in saved_doc["clauses"][3]["variants"]["ar"]["runs"]
    if r["type"] == "fieldRef"
] == ["buyer", "delivery"]
passed(
    "Published office clause: source, specified position, idempotent insert, duplicate/locked/mismatched and stale pin rejected"
)

# No change to the V1 contract when publishing V2, including a queued Word job that has not run yet.
j4 = rendering(a, h4)
assert job(j4)["state"] == "pending"
priorVersionList = a.get(act + "/revisions")
vnew = change(a, first, "revise")
change(a, vnew, "submit", 422)
newrecipe = copy.deepcopy(first["recipe"])
newrecipe["title"] = "عقد بيع شقة مع توثيق التسليم · نسخة ثانية"
newrecipe["plan"] = False
newrecipe["clauses"][5]["text"] += " نص مخصص للإصدار الثاني فقط."
edited = change(a, vnew, "save", recipe=newrecipe)
awaiting = change(a, edited, "submit")
assert len([r for r in a.get("studio")["releases"] if r["kind"] == "template"]) == 1
secondPub = change(v, awaiting, "publish")
assert (
    secondPub["version"] == "1.1.0"
    and secondPub["sourceSha"] != first["sourceSha"]
    and secondPub["releaseId"] != first["releaseId"]
)
assert a.get(act + "/revisions") == priorVersionList and a.get(docpath) == saved_doc
assert a.get(act)["contentSha256"] == h4["contentSha256"]
once()
priorWord = job(j4)
wordV1 = a.req("GET", "artifacts/" + priorWord["resultId"]).content
paras = test_word(saved_doc, wordV1, h4["ordinal"])
assert csum(wordV1) == priorWord["digest"]
assert (
    b"SIM-ENT-781" in wordV1
    and b"SIM-PV-031" in wordV1
    and "نص مخصص للإصدار الثاني".encode() not in wordV1
)
assert "تسليم محضر المعاينة".encode() in wordV1
(root / "qa").mkdir(exist_ok=True)
(root / "qa/studio-sale-r4.docx").write_bytes(wordV1)
passed(
    "V1 head SHA, revision list and complete CDM unchanged after V2 publication; queued Word still matches every V1 paragraph"
)

f2 = a.post("dossiers", {"form": dict(mod, chosen=secondPub["releaseId"])}, 201)
secondFile = "dossiers/" + f2["id"]
secondHead = a.post(
    secondFile + "/acts",
    {"generation": 1, "templateVersionId": secondPub["releaseId"]},
    201,
)
newdoc = a.get("acts/" + secondHead["id"] + "/document")
assert (
    newdoc["title"]["ar"] == newrecipe["title"]
    and newdoc["edition"]["sourceSha"] == secondPub["sourceSha"]
)
assert not newdoc["edition"]["plan"] and a.get(docpath)["edition"]["plan"]
oldpending = a.get("workspace")["files"]
assert next(f for f in oldpending if f["id"] == f2["id"])["required"] == 5
assert next(f for f in oldpending if f["id"] == fid)["required"] == 6
passed(
    "A new contract pins V2, renders its changed title and uses the new 5-proof policy while V1 still needs 6"
)

assert trans(a, h4, "submit", 422)["code"] == "NOT_READY"
v.post(checkpath, checkReq(h4), 422)
for slot in [
    "sellerId",
    "buyerId",
    "title",
    "plan",
    "mandate.seller",
    "register.seller",
]:
    proof(a, slot, sample=True)
assert [e["type"] for e in a.post(docpath + "/validate", pin(h4))["errors"]] == [
    "verification"
]
v.post(checkpath, wrong, 409)
v.post(checkpath, checkReq(h4, "buyer"), 422)
assert trans(a, h4, "submit", 422)["code"] == "NOT_READY"
rejection = checkReq(h4, verdict="reject")
v.post(checkpath, rejection, 422)
no1 = v.post(checkpath, dict(rejection, reason="التثبت من مرجع القيد"), 201)
assert not a.post(docpath + "/validate", pin(h4))["ready"]
v.post(checkpath, checkReq(h4), 409)
approve_data = checkReq(h4, prior=no1["id"])
checkKey = key()
yes1 = v.post(checkpath, approve_data, 201, checkKey)
assert yes1 == v.post(checkpath, approve_data, 201, checkKey)
v.post(checkpath, approve_data, 409)
assert a.post(docpath + "/validate", pin(h4))["ready"]
passed(
    "Evidence is necessary but not sufficient: independent rejection/reason, latest-decision CAS and exact retry, per-role readiness"
)

proof(a, "mandate.seller", sample=True)
assert not a.post(docpath + "/validate", pin(h4))["ready"]
v.post(checkpath, approve_data, 409)
check2 = v.post(checkpath, checkReq(h4), 201)
assert a.post(docpath + "/validate", pin(h4))["ready"]
h5 = patch_head(h4, {"agent.seller": "بالغ افتراضي للتدريب"})
assert (
    not a.post(docpath + "/validate", pin(h5))["ready"]
    and a.get(docpath)["roles"][-1]["mandateVersionId"]
    != saved_doc["roles"][-1]["mandateVersionId"]
)
h6 = a.post(
    act + "/restorations",
    {**pin(h5), "fromRevisionId": h4["revisionId"], "reason": "تجربة إرجاع البيانات"},
)
assert (
    h6["ordinal"] == 6
    and h6["contentSha256"] == h4["contentSha256"]
    and not a.post(docpath + "/validate", pin(h6))["ready"]
)
v.post(checkpath, checkReq(h6), 201)
assert trans(a, h6, "submit")["state"] == "review"
v.post(checkpath, checkReq(h6), 409)
assert trans(v, a.get(act), "approve")["state"] == "approved"
assert a.get(file)["events"][0]["details"]["checks"] == [a.get(file)["checks"][0]["id"]]
assert a.req("GET", "artifacts/" + priorWord["resultId"]).content == wordV1
passed(
    "Sample replacement, any text revision and exact restore invalidate prior checks; locked on submission and linked to final internal decision"
)

# Same name and identity labels never give a different role a free check.
pair = json.loads(
    run(
        "node",
        "--input-type=module",
        "-e",
        "import {exampleForm} from './domain/studio.mjs';import {sampleAgent} from './domain/mandates.mjs';let f=exampleForm('house','joint');f.sellers[1].agent=sampleAgent();f.buyer.agent={...sampleAgent(true),name:f.sellers[1].agent.name};console.log(JSON.stringify(f))",
    )
)
file = "dossiers/" + a.post("dossiers", {"form": pair}, 201)["id"]
for slot in ["sellerId", "buyerId", "title", "mandate.seller2", "mandate.buyer"]:
    proof(a, slot, sample=True)
hpair = a.post(
    file + "/acts", {"generation": 6, "templateVersionId": "sale.house.v1"}, 201
)
act = "acts/" + hpair["id"]
checkpath = act + "/mandates"
vals = act + "/document/validate"
v.post(checkpath, checkReq(hpair, "seller2"), 201)
assert [e["key"] for e in a.post(vals, pin(hpair))["errors"]] == ["buyer"]
trans(a, hpair, "submit", 422)
v.post(checkpath, checkReq(hpair, "buyer"), 201)
assert a.post(vals, pin(hpair))["ready"]
assert len({c["mandate"] for c in a.get(file)["checks"]}) == 2
passed(
    "Two represented sides with namesake agents, mixed sellers and shares require two independent role-specific checks"
)

for table in ["studio_journal", "mandate_versions", "mandate_checks"]:
    try:
        sql("BEGIN;DELETE FROM ax." + table + ";ROLLBACK;")
        raise AssertionError("missing guard")
    except sp.CalledProcessError as er:
        assert "APPEND_ONLY" in er.stderr
assert (
    sql(
        "SELECT COUNT(*) FROM ax.studio_journal AS j LEFT JOIN ax.receipts r USING (office_id,command_id) WHERE r.actor_id IS DISTINCT FROM j.actor_id"
    )
    == "0"
)
passed(
    "Append-only studio and mandate records, command-to-journal coverage; all are included in the backup comparison"
)

studioStats = {
    "additionalGroups": len(results) - previousCount,
    "oldRelease": first["version"],
    "newRelease": secondPub["version"],
    "sameDocumentAfterPublish": True,
    "oldProofCount": 6,
    "newProofCount": 5,
    "pinned": 4,
    "wordSHA256": csum(wordV1),
    "bytes": len(wordV1),
    "checkedParagraphs": paras,
}

meta = {
    "studio": studioStats,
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
(root / "qa/integration.json").write_text(
    json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
)
(root / "qa/verified-r7.docx").write_bytes(docx.content)
print(f"{len(results)} groups passed")
