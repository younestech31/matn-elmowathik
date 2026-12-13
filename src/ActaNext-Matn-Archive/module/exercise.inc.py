# New disposable databases, no seed activity in a deployed kit.
def exercise_archive():
    for name in ("api", "files", "chain", "server", "edge", "bridge"):
        if args.part and args.part != name:
            continue
        cfg = setup("ax_" + name + "_qa", name == "files")
        dest = args.reports / name
        port = free_port()
        cfg["AX_BROWSER_URL"] = f"http://127.0.0.1:{port}/"
        cfg["AX_QA_URL"] = cfg["AX_BROWSER_URL"] + "api/v1"
        cfg["AX_QA_SECOND"] = cfg["AX_QA_URL"]
        gate = contextlib.nullcontext()
        if name == "files":
            sock = Path(cfg["AX_PG_SOCKET"]) / "gate-qa.sock"
            cfg["AX_SCAN_SOCKET"] = str(sock)
            gate = process(
                "fake-local-check",
                [sys.executable, "-B", "../archive/tests/gate_fixture.py", str(sock)],
                runtime(cfg),
                sock.is_socket,
            )
        with gate, web("scan-" + name, port, cfg):
            if name in ("api", "files", "chain"):
                port2 = free_port()
                cfg["AX_QA_SECOND"] = f"http://127.0.0.1:{port2}/api/v1"
                with web("scan-other", port2, cfg):
                    run(
                        sys.executable,
                        "-B",
                        "-u",
                        "../archive/tests/office_api.py",
                        name,
                        str(dest),
                        settings=cfg,
                    )
            else:
                with process("ocr", ["php", "bin/scan.php"], runtime(cfg)):
                    run(
                        sys.executable,
                        "-B",
                        "-u",
                        "../archive/tests/browser.py",
                        name,
                        str(dest),
                        settings=runtime(cfg),
                    )
        run("php", "bin/verify-ledger.php", settings=cfg)
        run("php", "bin/verify-archive.php", settings=cfg)


def custody(cfg):
    if args.mode == "reindex":
        run("php", "bin/verify-archive.php", "--reindex", settings=runtime(cfg))
        return
    run(sys.executable, "-B", "../archive/tools/custody.py", args.mode, str(args.vault), settings=cfg)
