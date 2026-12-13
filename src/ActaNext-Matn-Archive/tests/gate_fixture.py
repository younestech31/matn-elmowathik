"""Protocol test double for synthetic QA ONLY. Not a malware scanner or detection test."""

import os, sys, struct, socket
from pathlib import Path

p = Path(sys.argv[1])
assert (
    os.environ["AX_PG_DATABASE"] == "ax_files_qa"
    and os.environ["AX_DEMO"] == "1"
    and p.parent == Path(os.environ["AX_PG_SOCKET"])
    and p.name == "gate-qa.sock"
)
# Only respond to the integration harness in a fresh, private scratch directory.
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as serv:
    serv.bind(str(p))
    serv.listen(2)
    while True:
        client, _ = serv.accept()
        with client, client.makefile("rb") as stream:
            client.settimeout(4)
            if stream.read(10) != b"zINSTREAM\0":
                continue
            data = bytearray()
            while True:
                n = struct.unpack(">I", stream.read(4))[0]
                if not n:
                    break
                assert 0 < n <= 32768 and len(data) + n <= 4000000
                data.extend(stream.read(n))
            # Controlled, entirely harmless payloads exercise refusal and service error.
            if b"QA-DECLINED" in data:
                r = b"stream: TRAINING FOUND\0"
            elif b"QA-NOANSWER" in data:
                r = b"stream: unavailable ERROR\0"
            else:
                r = b"stream: OK\0"
            client.sendall(r)
