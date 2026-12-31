import getpass, os, sys
from . import auth, cameras, collect, events, store, tiles, web


def main():
    if sys.argv[1:] == ["reset-password"]:
        config = store.Config()
        new = getpass.getpass("New password (at least 8 characters): ")
        if len(new) < 8:
            sys.exit("Too short, nothing changed.")
        config.update(password=auth.make_hash(new))
        store.write_json("sessions.json", {})
        print("Done. Now restart it: docker compose restart dashboard")
        return
    if os.environ.get("DEMO") == "1":
        import copy
        from . import demo
        config = store.Config.__new__(store.Config)
        config.d, config.save = copy.deepcopy(store.DEFAULTS), lambda: None
        demo.settings(config.d)
        app = web.App(config, demo.Demo(), demo.DemoChecker(), cameras.Sync(config), auth.Sessions(), demo.DemoEvents())
        app.demo = True
        app.finder.view = lambda: demo.NEW
    else:
        config = store.Config()
        parts = collect.Collector(config), tiles.Checker(config), cameras.Sync(config)
        for t in parts:
            t.start()
        evs = events.Events()
        evs.start()
        app = web.App(config, *parts, auth.Sessions(), evs)
        app.alerts.start()
        app.finder.start()
    port = int(os.environ.get("PORT", "8080"))
    print("proxmox-dashboard-aio is ready on port %d" % port, flush=True)
    web.Server(("0.0.0.0", port), app).serve_forever()


main()
