# Copied into the launcher for this edition only. Isolated even from the demo.
def exercise_tracking():
    for part in ["api", "server", "edge", "bridge"]:
        if args.part and args.part != part:
            continue
        cfg = setup("ax_" + part + "_qa")
        port = free_port()
        cfg["AX_BROWSER_URL"] = f"http://127.0.0.1:{port}/"
        dest = args.reports / part
        with web("flow-" + part, port, cfg), worker(cfg):
            if part == "api":
                other = free_port()
                cfg["AX_FLOW_SECOND"] = f"http://127.0.0.1:{other}/"
                cfg["AX_QA_URL"] = cfg["AX_BROWSER_URL"] + "api/v1"
                cfg["AX_QA_SECOND"] = cfg["AX_FLOW_SECOND"] + "api/v1"
                with web("flow-other", other, cfg):
                    run(sys.executable, "-u", "tests/flow_api.py", str(dest), settings=cfg)
            elif part == "bridge":
                run(sys.executable, "-u", "tests/desk_ui.py", "server", str(dest), settings=runtime(cfg))
            else:
                run(sys.executable, "-u", "tests/flow_browser.py", part, str(dest), settings=runtime(cfg))
        run("php", "bin/verify-ledger.php", settings=cfg)
        run("php", "bin/verify-tracking.php", str(dest / "db.json"), settings=cfg)
        if part == "api":
            run("sh", "tests/flow_restore.sh", str(dest), settings=cfg)
    print("Tracking exercise complete. Disposable databases stopped on exit.", flush=True)
