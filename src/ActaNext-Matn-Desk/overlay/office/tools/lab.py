#!/usr/bin/env python3
"""Linux/WSL training launcher. Never connects to a pre-existing system-wide PostgreSQL service.
Run assembly first. Commands: demo, check, acceptance, handoff (both suites isolated, disposable).
"""

from pathlib import Path
import argparse
import contextlib
import os
import signal
import sys
import socket
import shutil
import subprocess as sp
import tempfile
import time
import fcntl
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
for folder in (
    "storage/logs",
    "storage/framework/cache",
    "storage/framework/views",
    "storage/framework/sessions",
    "bootstrap/cache",
    "qa",
):
    Path(folder).mkdir(parents=True, exist_ok=True)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "mode",
    choices=("demo", "check", "acceptance", "handoff"),
    nargs="?",
    default="demo",
)
parser.add_argument("--port", type=int, default=8080)
parser.add_argument(
    "--bind",
    choices=("127.0.0.1", "0.0.0.0"),
    default="127.0.0.1",
    help="Only bind to all interfaces inside an isolated sandbox/container.",
)
parser.add_argument(
    "--lab-files",
    action="store_true",
    help="Enable synthetic file uploads in a private lab only.",
)
parser.add_argument("--reports", type=Path, help="handoff only: non-existing output directory")
parser.add_argument("--part", choices=["server", "edge"], help="handoff only: limit to one profile")
args = parser.parse_args()
if args.mode == "handoff":
    if (
        args.bind != "127.0.0.1"
        or args.lab_files
        or not args.reports
        or args.reports.is_symlink()
        or args.reports.exists()
    ):
        sys.exit("Specify --reports NEW_DIR, no other flags. No shared interface or uploads for tests.")
    args.reports = args.reports.absolute()
    args.reports.mkdir(mode=0o700)
elif args.reports or args.part:
    sys.exit("--reports is only for handoff")
if args.lab_files and args.bind != "127.0.0.1":
    sys.exit("External uploads are disabled on shared interfaces.")
if not 1024 <= args.port <= 65535:
    sys.exit("Invalid HTTP port")
# Do not inherit database, application or credential settings from a surrounding environment.
env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "AX_", "DB_", "APP_"))}
env.update(
    APP_ENV="local",
    AX_DEMO="1",
    AX_ALLOW_FILES="1" if args.lab_files else "0",
    PGUSER="ax_lab_admin",
    AX_ADMIN_USER="ax_lab_admin",
    PGPORT="5432",
    AX_PG_PORT="5432",
    TZ="Africa/Algiers",
    PGDATABASE="postgres",
    PGCONNECT_TIMEOUT="5",
)


def run(*cmd, settings=None, capture=False, quiet=False):
    r = sp.run(
        cmd,
        env=env if settings is None else settings,
        check=True,
        text=True,
        stdout=sp.PIPE if capture else sp.DEVNULL if quiet else None,
    )
    return r.stdout.strip() if capture else ""


def require(*names):
    for name in names:
        if not shutil.which(name, path=env["PATH"]):
            sys.exit("Missing " + name + ". See README-AR.md.")


require("node", "php")
if (
    not Path("vendor/autoload.php").is_file()
    or not Path("node_modules/ajv").is_dir()
    or not Path("public/desk/index.html").is_file()
):
    sys.exit("Assemble a fresh workspace from the Desk release first.")
if os.geteuid() == 0:
    sys.exit("Run the lab as an unprivileged local account, not root.")
if not shutil.which("initdb"):
    if Path("/usr/lib/postgresql/17/bin/initdb").is_file():
        env["PATH"] = "/usr/lib/postgresql/17/bin:" + env["PATH"]
    elif shutil.which("pg_config"):
        env["PATH"] = run("pg_config", "--bindir", capture=True) + ":" + env["PATH"]
require(
    "initdb",
    "pg_ctl",
    "postgres",
    "psql",
    "pg_restore",
    "pg_dump",
    "createdb",
    "dropdb",
)
if " 17." not in run("postgres", "--version", capture=True):
    sys.exit("This lab is pinned to PostgreSQL 17.x.")
require("node", "php")
os.umask(0o077)


def free_port():
    with socket.socket(socket.AF_INET) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def process(name, command, settings, ready=None):
    # Private log; no browser data or tokens are dumped here by the launcher.
    with open(ROOT / "storage/logs" / f"{name}.log", "a", encoding="utf-8") as log:
        proc = sp.Popen(
            command,
            start_new_session=True,
            env=settings,
            stdin=sp.DEVNULL,
            stdout=log,
            stderr=log,
        )
        try:
            if ready:
                end = time.monotonic() + 12
                while not ready():
                    if proc.poll() is not None or time.monotonic() > end:
                        raise RuntimeError(f"{name} failed to start. Inspect storage/logs/{name}.log")
                    time.sleep(0.09)
            yield proc
        finally:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=5)
            except sp.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()


def scope(db, labfiles=False):
    return dict(env, PGDATABASE=db, AX_PG_DATABASE=db, AX_ALLOW_FILES="1" if labfiles else "0")


def setup(db, labfiles=False):
    cfg = scope(db, labfiles)
    if (
        run(
            "psql",
            "-XAtq",
            "-c",
            f"SELECT count(*) FROM pg_database WHERE datname='{db}'",
            capture=True,
        )
        == "0"
    ):
        run("createdb", "-T", "template0", db)
        run("sh", "bin/migrate.sh", settings=cfg)
        run("php", "bin/seed.php", settings=cfg)
    run("php", "bin/verify-ledger.php", settings=cfg)
    return cfg


def runtime(cfg):
    return {
        k: v for k, v in cfg.items() if not k.startswith("AX_ADMIN") and k not in ("PGUSER", "PGPASSWORD")
    }


def web(name, port, cfg, host="127.0.0.1"):
    local = runtime(cfg)
    local["PHP_CLI_SERVER_WORKERS"] = "3"
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def ready():
        try:
            with client.open(f"http://127.0.0.1:{port}/api/v1/session", timeout=1.4) as res:
                return res.status == 200 and b'"demo":true' in res.read()
        except OSError:
            return False

    return process(
        name,
        [
            "php",
            "-d",
            "expose_php=0",
            "-d",
            "display_errors=0",
            "-d",
            "opcache.enable_cli=0",
            "-S",
            f"{host}:{port}",
            "-t",
            "public",
            "public/router.php",
        ],
        local,
        ready,
    )


def worker(cfg):
    return process("worker", ["php", "bin/worker.php"], runtime(cfg))


def acceptance():
    # Two independent HTTP servers keep the concurrency assertions deterministic.
    cfg = setup("integrated_qa", True)
    port = free_port()
    with web("qa1", port, cfg):
        port2 = free_port()
        cfg.update(
            AX_QA_URL=f"http://127.0.0.1:{port}/api/v1",
            AX_QA_SECOND=f"http://127.0.0.1:{port2}/api/v1",
        )
        with web("qa2", port2, cfg):
            run(sys.executable, "tests/integration.py", settings=cfg)
            run(sys.executable, "tests/finance_http.py", settings=cfg)
            run("sh", "tests/restore.sh", settings=cfg)
    cfg = setup("browser_qa")
    port = free_port()
    cfg["AX_BROWSER_URL"] = f"http://127.0.0.1:{port}/"
    with web("qa-browser", port, cfg), worker(cfg):
        run(sys.executable, "tests/browser.py", settings=cfg)
    run("php", "bin/verify-ledger.php", settings=cfg)
    run(sys.executable, "tests/portable.py", settings=cfg)
    # Isolate the publication/representation scenario from the regression workflows.
    cfg = setup("studio_qa")
    port = free_port()
    cfg["AX_BROWSER_URL"] = f"http://127.0.0.1:{port}/"
    with web("qa-studio", port, cfg), worker(cfg):
        run(sys.executable, "tests/studio_ui.py", settings=cfg)
    run("php", "bin/verify-ledger.php", settings=cfg)
    run(sys.executable, "tests/studio_ui.py", "--local", settings=cfg)
    for suffix in ("-verified.docx", "-paragraphs.json"):
        if (ROOT / "qa" / ("studio-shared" + suffix)).read_bytes() != (
            ROOT / "qa" / ("studio-local" + suffix)
        ).read_bytes():
            raise ValueError("Mismatch between office and portable Word evidence: " + suffix)
    print(
        "Word parity: identical bytes and paragraph lists across office and portable.",
        flush=True,
    )
    cfg = setup("finance_qa")
    port = free_port()
    cfg["AX_BROWSER_URL"] = f"http://127.0.0.1:{port}/"
    with web("qa-finance", port, cfg):
        run(sys.executable, "tests/finance_ui.py", settings=cfg)
    run("php", "bin/verify-ledger.php", settings=cfg)
    run(sys.executable, "tests/finance_ui.py", "--local", settings=cfg)
    import json

    def finance_case(profile):
        return json.loads((ROOT / "qa" / ("finance-" + profile + ".json")).read_text())["example"]

    if finance_case("shared") != finance_case("local"):
        raise ValueError("Financial example mismatch")
    print(
        "Finance parity: same 6 lines, words, states, payments and remaining amounts.",
        flush=True,
    )
    for profile in ("shared", "local"):
        base = "qa/finance-" + profile + "-"
        observation = json.loads((ROOT / "qa" / ("finance-" + profile + ".json")).read_text())
        result = json.loads(
            run(
                "node",
                "tools/check-finance.mjs",
                base + "bundle.json",
                "--pin",
                observation["lastObserved"],
                "--register",
                base + "statement.json",
                "--word",
                "receipt:10",
                base + "receipt.docx",
                "--word",
                "receipt:11",
                base + "reversal.docx",
                "--word",
                "card:11",
                base + "card.docx",
                capture=True,
            )
        )
        if not (
            result["consistency"]
            and len(result["outputs"]) == 3
            and result["count"] == 11
            and result["registers"][0]["matched"] == 2
        ):
            raise ValueError("Financial export parity")
        (ROOT / (base + "check.json")).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print(
            "OFFLINE CHECK",
            profile,
            "11 entries, 2 matched receipts and 3 exact Word documents.",
            flush=True,
        )
    run(sys.executable, "tests/inspect_ui.py", settings=cfg)
    print("Acceptance complete. This run wrote local artifacts under qa/.", flush=True)


def exercise_links():
    for case in ["server", "edge"]:
        if args.part and args.part != case:
            continue
        cfg = setup("handoff_" + case + "_qa")
        port = free_port()
        cfg["AX_BROWSER_URL"] = f"http://127.0.0.1:{port}/"
        script = ["tests/desk_ui.py", "server"] if case == "server" else ["tests/desk_edge.py"]
        with web("qa-" + case, port, cfg), worker(cfg):
            run(
                sys.executable,
                "-u",
                *script,
                str(args.reports / case),
                settings=runtime(cfg),
            )
        run("php", "bin/verify-ledger.php", settings=cfg)
    print(
        "Handoff tests completed. Private PostgreSQL instance discarded on exit.",
        flush=True,
    )


def session(data):
    with tempfile.TemporaryDirectory(prefix="ax-run-", dir="/tmp") as sock:
        env.update(
            PGHOST=sock,
            AX_PG_SOCKET=sock,
            AX_RULES_SOCKET=str(Path(sock) / "matn.sock"),
        )
        if not (data / "PG_VERSION").is_file():
            run(
                "initdb",
                "-D",
                str(data),
                "-U",
                env["PGUSER"],
                "--auth-local=trust",
                "--auth-host=reject",
                "--no-locale",
                "-E",
                "UTF8",
                quiet=True,
            )
        opts = f"-h '' -k {sock} -p 5432 -c shared_buffers=32MB -c max_connections=36 -c unix_socket_permissions=0700"
        run(
            "pg_ctl",
            "-D",
            str(data),
            "-o",
            opts,
            "-l",
            str(ROOT / "storage/logs/postgres.log"),
            "-w",
            "start",
            quiet=True,
        )
        try:
            with process(
                "rules",
                ["node", "domain/server.mjs"],
                runtime(env),
                lambda: Path(env["AX_RULES_SOCKET"]).is_socket(),
            ) as rules:
                if args.mode == "handoff":
                    exercise_links()
                    return
                if args.mode == "acceptance":
                    acceptance()
                    return
                cfg = setup("actanext", args.lab_files)
                if args.mode == "check":
                    return
                with worker(cfg) as w, web("office", args.port, cfg, args.bind) as app:
                    print(
                        f"ActaNext | synthetic demo only → http://127.0.0.1:{args.port} · Ctrl+C stops all services.",
                        flush=True,
                    )
                    while all(proc.poll() is None for proc in (w, app, rules)):
                        time.sleep(0.45)
                    raise RuntimeError("A component stopped. Inspect storage/logs/.")
        finally:
            run("pg_ctl", "-D", str(data), "-m", "fast", "-w", "stop", quiet=True)


def stop(*_):
    raise KeyboardInterrupt


signal.signal(signal.SIGTERM, stop)
try:
    if args.mode == "handoff":
        with tempfile.TemporaryDirectory(prefix="actanext-links-") as qadir:
            session(Path(qadir) / "db")
    elif args.mode == "acceptance":
        run("npm", "test")
        run(sys.executable, "tests/decimal_oracle.py")
        with tempfile.TemporaryDirectory(prefix="actanext-qa-") as qadir:
            session(Path(qadir) / "db")
    else:
        data = ROOT / "storage/office-pg17"
        with open(ROOT / "storage/instance.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                sys.exit("The desk is already running from this folder.")
            session(data)
except KeyboardInterrupt:
    print("Training office stopped.")
