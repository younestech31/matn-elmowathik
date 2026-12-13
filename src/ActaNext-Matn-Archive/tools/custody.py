"""Cold admin backup/restore: invoked by lab.py under its exclusive local lock.
Only use a known, self-created and physically protected dump in this synthetic lab.
Never receive a .axpdb from a client or external party.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import json, os, sys, getpass, subprocess as sp, secrets, unicodedata

ROOT = Path(__file__).resolve().parents[1]
OFFICE = Path.cwd()


def check(ok, why):
    if not ok:
        raise ValueError(why)


def run(*a, db=None, pw=None):
    env = dict(os.environ)
    if db:
        env.update(PGDATABASE=db, AX_PG_DATABASE=db)
    return sp.run(
        list(map(str, a)),
        check=True,
        text=True,
        encoding="utf-8",
        stdout=sp.PIPE,
        cwd=OFFICE,
        env=env,
        input=pw,
    ).stdout.strip()


def sql(s, db="postgres"):
    return run("psql", "-XAtq", "--set", "ON_ERROR_STOP=1", "-c", s, db=db)


def exists(db):
    return sql("SELECT count(*) FROM pg_database WHERE datname='" + db + "'") == "1"


def audit(db, d):
    ledger = json.loads(run("php", "bin/verify-ledger.php", db=db))
    history = json.loads(run("php", "bin/verify-tracking.php", d / (db + ".json"), db=db))
    archive = json.loads(run("php", "bin/verify-archive.php", db=db))
    check(
        archive["pending"] == 0
        and sql("SELECT count(*) FROM ax.jobs WHERE status IN('pending','running')", db) == "0",
        "Finish all jobs before backup.",
    )
    return {"ledger": ledger, "tracking": history, "archive": archive}


def read_line(prompt):
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    return sys.stdin.readline().rstrip("\r\n")


def main(action, p):
    os.umask(0o077)
    db = os.environ["PGDATABASE"]
    h = Path(os.environ["PGHOST"])
    check(
        (OFFICE.parent / "archive").resolve() == ROOT
        and (
            db == "actanext"
            or db in ("ax_chain_qa", "ax_files_qa", "ax_api_qa")
            and action == "protect"
            or db in ("ax_recover_files_qa", "ax_recover_api_qa", "ax_recover_chain_qa")
            and action == "recover"
        )
        and db == os.environ["AX_PG_DATABASE"]
        and action in ("protect", "recover")
        and os.environ["AX_DEMO"] == "1"
        and os.environ["PGUSER"] == "ax_lab_admin"
        and h.is_absolute()
        and h.name.startswith("ax-run-")
        and (h / ".s.PGSQL.5432").is_socket()
        and h == Path(os.environ["AX_PG_SOCKET"]),
        "Launch from a private, stopped lab only.",
    )
    check(
        p.is_absolute()
        and p.suffix == ".axpdb"
        and not p.is_symlink()
        and not p.resolve().is_relative_to(OFFICE / "public")
        and not p.resolve().is_relative_to(OFFICE / "storage")
        and p.parent.is_dir(),
        "Choose a new private .axpdb path outside public/ and storage/.",
    )
    creating = action == "protect"
    check(
        exists(db) == creating,
        "Run protect on an existing stopped lab. Recover only into a new installation.",
    )
    check(
        (not p.exists()) if creating else p.is_file(),
        "A backup cannot overwrite another file; restore needs a file.",
    )
    pw = unicodedata.normalize("NFC", read_line("Backup passphrase (12–128 characters): "))
    check(12 <= len(pw) <= 128, "Review passphrase.")
    if creating:
        check(
            pw == unicodedata.normalize("NFC", read_line("Repeat passphrase: ")),
            "Different confirmation.",
        )
    with TemporaryDirectory(prefix="axr-cold-", dir=OFFICE / "storage") as scratch:
        d = Path(scratch)
        raw = d / "new.dump"
        proof = d / "proof.json"
        args = ["node", ROOT / "tools/box-pg.mjs", action, p, raw, proof]
        if creating:
            before = audit(db, d)
            proof.write_text(json.dumps(before), encoding="utf8")
            run(
                "pg_dump",
                "--no-owner",
                "--format=custom",
                "--exclude-table-data=ax_auth.sessions",
                "--exclude-table-data=ax_auth.throttle",
                "-f",
                raw,
                db,
            )
            fingerprint = run(*args, pw=pw)
            return {"mode": action, "fileSha256": fingerprint, "containsSessions": False, "proof": before}
        fingerprint = run(*args, pw=pw)
        expected = json.loads(proof.read_text("utf8"))
        # Never apply a dump to an existing DB. Verify in staging before renaming it.
        stage = "ax_stage_" + secrets.token_hex(9) + "_qa"
        if sql("SELECT count(*) FROM pg_roles WHERE rolname='ax_limited'") == "0":
            sql("CREATE ROLE ax_limited LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS")
        check(
            sql(
                "SELECT count(*) FROM pg_roles WHERE rolname='ax_limited' AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls)"
            )
            == "1",
            "Bad runtime role.",
        )
        run("createdb", "-T", "template0", stage, db="postgres")
        try:
            run(
                "pg_restore",
                "--single-transaction",
                "--exit-on-error",
                "--no-owner",
                "-d",
                stage,
                raw,
                db=stage,
            )
            actual = audit(stage, d)
            check(actual == expected, "Ledger, index or tracking changed.")
            check(
                sql(
                    "SELECT (SELECT count(*) FROM ax_auth.sessions)+(SELECT count(*) FROM ax_auth.throttle)",
                    stage,
                )
                == "0",
                "Unexpected sessions",
            )
            sql("ALTER DATABASE " + stage + " RENAME TO " + db)
            return {"mode": action, "fileSha256": fingerprint, "restoredSessions": 0, "proof": actual}
        finally:
            if exists(stage):
                run("dropdb", stage, db="postgres")


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1], Path(sys.argv[2])), separators=(",", ":")))
    except (OSError, ValueError, sp.CalledProcessError, KeyError) as e:
        sys.exit(
            "STOP: "
            + (
                str(e)
                if type(e) is ValueError
                else "Check the file, passphrase, lab state and prerequisites."
            )
        )
