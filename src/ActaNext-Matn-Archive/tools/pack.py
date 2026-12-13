#!/usr/bin/env python3
"""Deterministically repack only the files identified by the public inventory.
Does not discover new content or re-sign a changed release. No build tree,
credentials, user data or output folder should be located inside the project.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED
import argparse
import os
import sys

sys.dont_write_bytecode = True
from verify import check, packaged, ROOT, NAME, raw, sha, need  # noqa: E402 -- avoid generating a cache in the release


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path)
    path = ap.parse_args().archive
    need(
        path.suffix.lower() == ".zip"
        and path.parent.is_dir()
        and not path.is_symlink()
        and not path.exists(),
        "Choose a new .zip path",
    )
    path = path.resolve()
    need(not path.is_relative_to(ROOT), "Build outside release")
    inventory = check()
    os.umask(0o077)
    with TemporaryDirectory(prefix=".axr-pack-", dir=path.parent) as temp:
        f = Path(temp) / "candidate.zip"
        with ZipFile(f, "x") as z:
            for key in sorted([*inventory, "SHA256SUMS"]):
                b = raw(key)
                item = ZipInfo(NAME + "/" + key, (2026, 12, 12, 12, 0, 0))
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                item.compress_type = (
                    ZIP_STORED if key.endswith((".zip", ".xlsx", ".docx")) else ZIP_DEFLATED
                )
                z.writestr(item, b, compresslevel=8)
        packaged(f, inventory)
        os.link(f, path)
    print(path.name, path.stat().st_size, "bytes. SHA-256", sha(path.read_bytes()))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as e:
        sys.exit("STOP: " + str(e)[:160])
