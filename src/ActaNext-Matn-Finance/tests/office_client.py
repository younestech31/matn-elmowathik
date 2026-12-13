"""Shared private-lab HTTP acceptance utilities. No real offices or public targets."""

from pathlib import Path
import os, subprocess as sp, uuid, requests
from urllib.parse import urlparse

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
