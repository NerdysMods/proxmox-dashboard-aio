import http.client, http.server, json, os, tempfile, threading, time, unittest

TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = TMP
from app import alerts, auth, cameras, collect, events, problems, pve, store, tiles, web  # noqa: E402
from tests import fake_pve  # noqa: E402


def cfg(**k):
    c = json.loads(json.dumps(store.DEFAULTS))
    c["pve"]["secret"] = "x"
    c.update(k)
    return c


class Base(unittest.TestCase):
    def setUp(self):
        for f in os.listdir(TMP):
            if f.endswith(".json"):
                os.remove(os.path.join(TMP, f))
        self.st = fake_pve.State()
        self.fake = fake_pve.start(self.st, TMP)
        self.addr = "https://127.0.0.1:%d" % self.fake.server_address[1]
        self.config = store.Config()
        self.col = collect.Collector(self.config)
        self.chk = tiles.Checker(self.config)
        self.app = web.App(self.config, self.col, self.chk, cameras.Sync(self.config), auth.Sessions())
        self.srv = web.Server(("127.0.0.1", 0), self.app)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.cookie = ""

    def tearDown(self):
        for s in (self.srv, self.fake):
            s.shutdown()
            s.server_close()

    def ask(self, method, path, body=None, headers=None, cookie=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=20)
        h = {"Cookie": self.cookie if cookie is None else cookie}
        if method == "POST":
            h.update({"X-Dash": "1", "Content-Type": "application/json"})
        h.update(headers or {})
        c.request(method, path, json.dumps(body if body is not None else {}) if method == "POST" else None, h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        if r.getheader("Set-Cookie"):
            self.cookie = r.getheader("Set-Cookie").split(";")[0]
        self.head = r.headers
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw.decode()

    def ready(self):
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "correct horse"})[0], 200)
        s, r = self.ask("POST", "/api/connect", {"url": self.addr, "token": fake_pve.TOKEN, "secret": fake_pve.SECRET})
        self.assertEqual(s, 200, r)
        self.col.snap = self.col.read(self.config.get())
        return r


class SignIn(Base):
    def test_nothing_is_visible_before_signing_in(self):
        self.assertEqual(self.ask("GET", "/api/data")[0], 401)
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        for p in ("/api/data", "/api/settings", "/api/devices", "/api/history?node=pve1", "/cams/stream.html", "/cams/api/ws?src=x"):
            self.assertEqual(self.ask("GET", p, cookie="")[0], 401, p)
        for p in ("/api/settings", "/api/connect", "/api/disconnect", "/api/discover", "/api/password", "/api/alerts/test", "/api/logout"):
            self.assertEqual(self.ask("POST", p, cookie="")[0], 401, p)

    def test_setup_only_works_once_and_needs_a_real_password(self):
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "short"})[0], 400)
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "correct horse"})[0], 200)
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "someone else"}, cookie="")[0], 403)
        self.assertNotIn("correct horse", open(os.path.join(TMP, "config.json")).read())
        self.assertEqual(os.stat(os.path.join(TMP, "config.json")).st_mode & 0o777, 0o600)

    def test_wrong_passwords_get_locked_out(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        for _ in range(10):
            self.assertEqual(self.ask("POST", "/api/login", {"password": "nope"}, cookie="")[0], 401)
        self.assertEqual(self.ask("POST", "/api/login", {"password": "correct horse"}, cookie="")[0], 429)

    def test_other_websites_cant_press_buttons(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        self.assertEqual(self.ask("POST", "/api/settings", {"title": "Hacked"}, headers={"X-Dash": ""})[0], 403)

    def test_changing_the_password_signs_others_out(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        old = self.cookie
        self.assertEqual(self.ask("POST", "/api/password", {"old": "wrong", "password": "battery staple"})[0], 400)
        self.assertEqual(self.ask("POST", "/api/password", {"old": "correct horse", "password": "battery staple"})[0], 200)
        self.assertEqual(self.ask("GET", "/api/settings", cookie=old)[0], 401)
        self.assertEqual(self.ask("GET", "/api/settings")[0], 200)

    def test_remember_me_choices(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        for keep, days, age in (("close", 1, None), ("day", 1, 86400), ("week", 7, 604800), ("month", 30, 2592000), ("always", 400, 34560000), ("nonsense", 30, 2592000), (["x"], 30, 2592000)):
            self.assertEqual(self.ask("POST", "/api/login", {"password": "correct horse", "keep": keep}, cookie="")[0], 200)
            c = self.head["Set-Cookie"]
            self.assertIn("HttpOnly", c)
            self.assertEqual("Max-Age=%s;" % age in c, age is not None, c)
            self.assertEqual("Max-Age" in c, age is not None)
            d = self.ask("GET", "/api/devices")[1]
            self.assertAlmostEqual(d["until"], time.time() + days * 86400, delta=20)
            me = self.app.sessions.s[self.app.sessions._key(self.cookie[5:])]
            me["until"] = time.time() - 1  # the server ends it too, whatever the browser does
            self.assertEqual(self.ask("GET", "/api/data")[0], 401)

    def test_only_unlimited_starts_over_when_used(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        for keep, renews in (("month", False), ("day", False), ("always", True)):
            self.ask("POST", "/api/login", {"password": "correct horse", "keep": keep}, cookie="")
            me = self.app.sessions.s[self.app.sessions._key(self.cookie[5:])]
            self.ask("GET", "/api/state")
            self.assertIsNone(self.head["Set-Cookie"])  # just signed in, nothing to do yet
            me["until"] = was = time.time() + 3600
            self.ask("GET", "/api/data")
            self.assertEqual(self.head["Set-Cookie"] is not None, renews)
            self.assertEqual(me["until"] > was, renews)
            self.assertEqual(self.ask("GET", "/api/data")[0], 200)

    def test_sign_out_here_or_everywhere(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        tv = self.cookie
        self.ask("POST", "/api/login", {"password": "correct horse", "keep": "always"}, cookie="")
        phone = self.cookie
        self.assertEqual(self.ask("GET", "/api/devices", cookie=tv)[1]["count"], 2)
        self.assertEqual(self.ask("POST", "/api/logout", {}, cookie=phone)[0], 200)
        self.assertEqual([self.ask("GET", "/api/data", cookie=x)[0] for x in (phone, tv)], [401, 200])
        self.ask("POST", "/api/login", {"password": "correct horse"}, cookie="")
        phone = self.cookie
        self.assertEqual(self.ask("POST", "/api/logout", {"all": True}, cookie=phone)[0], 200)
        self.assertEqual([self.ask("GET", "/api/data", cookie=x)[0] for x in (phone, tv)], [401, 401])
        self.assertEqual(auth.Sessions().s, {})

    def test_browsers_signed_in_before_the_update_stay_signed_in(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        until = time.time() + 5 * 86400
        store.write_json("sessions.json", {auth.Sessions._key("abc"): until, "gone": time.time() - 5})
        self.app.sessions = auth.Sessions()
        self.assertEqual(self.ask("GET", "/api/devices", cookie="dash=abc")[1], {"count": 1, "until": until, "keep": "month"})

    def test_changing_the_password_keeps_your_choice(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        self.ask("POST", "/api/login", {"password": "correct horse", "keep": "always"}, cookie="")
        self.ask("POST", "/api/password", {"old": "correct horse", "password": "battery staple"})
        self.assertEqual(self.ask("GET", "/api/devices")[1]["keep"], "always")

    def test_a_new_password_after_a_reset_keeps_everything(self):
        self.ready()
        self.config.update(password=None)
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "another horse"}, cookie="")[1], {"ok": True, "connected": True})
        self.assertEqual(self.ask("GET", "/api/data")[1]["connected"], True)

    def test_open_view_shows_numbers_but_not_settings(self):
        self.ready()
        self.ask("POST", "/api/settings", {"open_view": True})
        s, d = self.ask("GET", "/api/data", cookie="")
        self.assertEqual((s, d["admin"]), (200, False))
        self.assertNotIn(fake_pve.SECRET, json.dumps(d))
        self.assertEqual(self.ask("GET", "/api/settings", cookie="")[0], 401)

    def test_files_outside_static_are_not_served(self):
        for p in ("/static/../web.py", "/static/..%2fweb.py", "/cams/api/streams", "/cams/../api/streams"):
            self.assertIn(self.ask("GET", p)[0], (401, 404), p)


class Naming(unittest.TestCase):
    def named(self, port, page):
        real, tiles.fetch = tiles.fetch, lambda *a, **k: (200, page)
        try:
            app = tiles.look("192.168.1.5", port)[1]
            return app and app[0]
        finally:
            tiles.fetch = real

    def test_the_router_is_found_through_the_gateway(self):
        st = fake_pve.State()
        guests = [{"id": "100", "name": "media", "type": "lxc", "node": "pve1", "status": "running"}, {"id": "103", "name": "my-opnsense", "type": "qemu", "node": "pve1", "status": "running"}]
        pve_ = type("P", (), {"get": lambda self, p, *a: st.answer(p) or []})()
        real = tiles.is_open, tiles.fetch
        tiles.is_open, tiles.fetch = lambda ip, port: (ip, port) == ("192.0.2.1", 443), lambda url, *a, **k: (200, "<title>Login | OPNsense</title>")
        try:
            r = tiles.discover(pve_, guests, [])
            again = tiles.discover(pve_, guests, [{"url": "https://192.0.2.1", "guest": "103"}])
        finally:
            tiles.is_open, tiles.fetch = real
        self.assertEqual([(f["name"], f["url"], f["guest"]) for f in r["found"]], [("OPNsense", "https://192.0.2.1", "103")])
        self.assertEqual([b["id"] for b in r["blind"]], ["100"])
        self.assertEqual(again["found"], [])

    def test_a_server_stuck_on_old_encryption_is_still_up(self):
        import socket, ssl, warnings
        d = tempfile.mkdtemp()
        fake_pve.start(fake_pve.State(), d).shutdown()  # makes a certificate
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            c.set_ciphers("DEFAULT:@SECLEVEL=0")
            c.minimum_version, c.maximum_version = ssl.TLSVersion.TLSv1, ssl.TLSVersion.TLSv1
        c.load_cert_chain(os.path.join(d, "c.pem"), os.path.join(d, "k.pem"))
        s = socket.create_server(("127.0.0.1", 0))

        def serve():
            for _ in range(2):
                a, _addr = s.accept()
                try:
                    with c.wrap_socket(a, server_side=True) as t:
                        t.recv(4096)
                        t.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
                except OSError:
                    pass
        threading.Thread(target=serve, daemon=True).start()
        self.assertTrue(tiles.check("https://127.0.0.1:%d" % s.getsockname()[1]))
        s.close()

    def test_dashboards_that_name_other_apps(self):
        many = "adguard grafana gitea sonarr radarr plex"
        self.assertEqual(self.named(3000, "<title>My lab</title>" + many + '<link href="/homepage.ico">'), "Homepage")
        self.assertIsNone(self.named(3000, "<title>My lab</title>" + many))
        self.assertEqual(self.named(3000, "<title>Login</title><p>AdGuard</p>"), "AdGuard Home")
        self.assertEqual(self.named(8096, "<title>Jellyfin</title>"), "Jellyfin")


class Proxmox(Base):
    def test_only_get_requests_are_ever_sent(self):
        self.ready()
        self.app.discover()
        self.col.history("pve1")
        self.assertTrue(self.st.seen)
        self.assertEqual([x for x in self.st.seen if not x.startswith("GET ")], [])

    def test_wrong_key_address_and_name(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        bad = {"url": self.addr, "token": fake_pve.TOKEN, "secret": "wrong"}
        self.assertIn("didn't accept the key", self.ask("POST", "/api/connect", bad)[1]["error"])
        self.assertIn("should look like", self.ask("POST", "/api/connect", {**bad, "token": "dash"})[1]["error"])
        self.assertIn("Can't reach", self.ask("POST", "/api/connect", {**bad, "url": "https://127.0.0.1:9"})[1]["error"])
        self.assertIn("doesn't look right", self.ask("POST", "/api/connect", {**bad, "url": "ftp://x"})[1]["error"])

    def test_key_that_sees_nothing_or_too_much(self):
        self.ask("POST", "/api/setup", {"password": "correct horse"})
        good = {"url": self.addr, "token": fake_pve.TOKEN, "secret": fake_pve.SECRET}
        self.st.perms = {}
        self.assertIn("isn't allowed to look", self.ask("POST", "/api/connect", good)[1]["error"])
        self.st.perms = {"/": {"Sys.Audit": 1, "VM.Audit": 1, "Datastore.Audit": 1, "VM.PowerMgmt": 1}}
        self.assertEqual(self.ask("POST", "/api/connect", good)[1]["extra"], ["VM.PowerMgmt"])

    def test_a_different_certificate_never_gets_the_key(self):
        self.ready()
        p = self.config.get()["pve"]
        self.assertEqual(len(p["fingerprint"]), 64)
        n = len(self.st.seen)
        with self.assertRaises(pve.PveError) as e:
            pve.Pve(p["url"], p["token"], p["secret"], "0" * 64).get("/version")
        self.assertEqual((e.exception.kind, len(self.st.seen)), ("cert", n))

    def test_address_shapes(self):
        for a, b in (("192.168.1.10", "https://192.168.1.10:8006"), ("https://pve.lan", "https://pve.lan:8006"), ("https://pve.lan:443/", "https://pve.lan:443"), ("[fd00::1]", "https://[fd00::1]:8006")):
            self.assertEqual(pve.clean_url(a), b)

    def test_numbers(self):
        self.ready()
        s = self.col.snap
        self.assertEqual([g["name"] for g in s["guests"]], ["media", "photos", "smart-home", "old-box"])  # no templates
        self.assertAlmostEqual(s["guests"][0]["cpu"], 25)  # half of its 4 cores, on an 8 core server
        self.assertEqual([x["name"] for x in s["storages"]], ["bigdrive", "bigdrive-too", "local", "tank-vm"])
        self.assertEqual((s["nodes"][0]["updates"], s["pools"][0]["scrub"]["errors"], s["disks"][1]["life"]), (2, 0, 97))
        h = self.col.history("pve1")
        self.assertTrue(280 <= len(h) <= 290)
        self.assertAlmostEqual(h[5]["in"], 1.0)
        self.assertEqual(self.col.history("../nope"), [])

    def test_backups_come_from_the_logs(self):
        self.ready()
        b = self.col.snap["backups"]
        self.assertEqual((b["100"]["ok"]["where"], b["100"]["ok"]["size"]), ("bigdrive", int(1.5 * 1024 ** 3)))
        self.assertEqual(b["101"]["last"]["t"] - b["100"]["ok"]["t"], 600)
        self.assertIn("No space left", b["101"]["last"]["error"])
        self.assertIsNone(b["101"]["ok"])
        self.assertEqual(b["102"]["ok"]["where"], "Proxmox Backup Server")

    def test_internet_speed(self):
        self.ready()
        self.assertEqual(self.ask("POST", "/api/settings", {"wan": {"vmid": "102", "dev": "net1"}})[0], 200)
        self.col.read(self.config.get())
        time.sleep(1.1)
        n = self.col.read(self.config.get())["net"]
        self.assertAlmostEqual(n["down"], 100, delta=3)
        self.assertAlmostEqual(n["up"], 10, delta=1)


class Finding(unittest.TestCase):
    def run_find(self, change=None, tiles_=(), **c):
        st = fake_pve.State()
        d = tempfile.mkdtemp()
        f = fake_pve.start(st, d)
        if change:
            change(st)
        a = "https://127.0.0.1:%d" % f.server_address[1]
        conf = store.Config()
        conf.d = cfg(**c)
        conf.d["pve"] = {"url": a, "token": fake_pve.TOKEN, "secret": fake_pve.SECRET, "fingerprint": pve.read_cert(a)["fingerprint"]}
        snap = collect.Collector(conf).read(conf.get())
        f.shutdown()
        f.server_close()
        return {p["key"]: p for p in problems.find(snap, conf.d, list(tiles_), time.time())}

    def test_normal(self):
        p = self.run_find()
        # photos failed, smart-home is old, old-box was never backed up; nothing else
        self.assertEqual(set(p), {"bfail:101", "bold:102", "bnone:103"})
        self.assertEqual(p["bold:102"]["text"], "No smart-home backup in 21 days")

    def test_ignored(self):
        o = {k: {"no_backup_ok": True, "off_ok": True} for k in ("101", "102", "103")}
        self.assertEqual(self.run_find(guests=o), {})

    def test_problems(self):
        def broken(s):
            s.guests[0]["status"] = "stopped"
            s.guests[1]["disk"] = int(9.6 * 1024 ** 3)
            s.pool, s.disk, s.store = "DEGRADED", "FAILED", 860
        p = self.run_find(broken, tiles_=[{"id": "t", "name": "Movies", "status": "down"}])
        self.assertTrue({"off:100", "disk:101", "pool:pve1:tank", "smart:pve1:/dev/sda", "full:pve1:bigdrive", "tile:t"} <= set(p))
        self.assertNotIn("full:pve1:bigdrive-too", p)  # the same drive under a second name
        self.assertEqual((p["disk:101"]["level"], p["full:pve1:bigdrive"]["level"]), ("bad", "warn"))
        self.assertNotIn("off:103", p)  # not set to start with the server

    def test_offline_proxmox_is_one_problem(self):
        snap = {"t": time.time() - 900, "error": {"kind": "offline", "text": "Can't reach Proxmox"}, "nodes": [], "guests": [], "storages": [], "pools": [], "disks": [], "backups": {}, "sensors": {}}
        self.assertEqual([p["key"] for p in problems.find(snap, cfg(), [], time.time())], ["pve:offline"])


class Alerting(unittest.TestCase):
    def go(self, seq, blind=()):
        out, st = [], {}
        for i, p in enumerate(seq, 1):
            alerts.step(p, st, lambda *a: out.append((i, a[0])), i in blind)
        return out

    def test_steps(self):
        hot = lambda n, l="warn": [{"level": l, "tab": "server", "text": "CPU is hot: %d" % n, "key": "temp"}]
        self.assertEqual(self.go([hot(81)] * 3 + [[]] * 12), [])                                      # a short spike stays quiet
        self.assertEqual(self.go([hot(80 + i) for i in range(20)] + [[]] * 12), [(5, "CPU is hot: 84"), (30, "Fixed")])  # one alert, one all-clear
        self.assertEqual(self.go([hot(82)] * 6 + [hot(90, "bad")] * 4), [(5, "CPU is hot: 82"), (7, "CPU is hot: 90")])  # speaks up again if it gets worse
        self.assertEqual(self.go([hot(82)] * 6 + [[]] * 30, blind=range(7, 40)), [(5, "CPU is hot: 82")])  # never "fixed" while Proxmox is silent


class SettingsPage(Base):
    def test_bad_values_are_refused(self):
        self.ready()
        t = {"name": "X", "url": "http://a"}
        for body in ({"tiles": [{**t, "url": "javascript:alert(1)"}]}, {"tiles": [{**t, "icon": "javascript:x"}]}, {"tiles": [{**t, "name": ""}]}, {"tiles": [{**t, "check": "tcp://a"}]}, {"tiles": "x"}, {"tiles": [{**t, "check": "file:///etc/passwd"}]},
                     {"cameras": [{"name": "c", "src": "exec:rm -rf /"}]}, {"cameras": [{"name": "c", "src": "ffmpeg:x"}]}, {"limits": {"storage": 5, "backup_days": 1, "temp": 80}}, {"alerts": {"url": "https://ntfy.sh/"}},
                     {"wan": {"vmid": "1", "dev": ""}}, {"password": "x"}, {"pve": {}}):
            s, r = self.ask("POST", "/api/settings", body)
            self.assertEqual(s, 400, (body, r))
        self.assertEqual(self.config.get()["tiles"], [])

    def test_no_address_means_nothing_to_check(self):
        self.ready()
        r = self.ask("POST", "/api/settings", {"tiles": [{"name": "Tailscale", "url": "", "check": "auto", "guest": "100"}, {"name": "B", "url": "http://a", "check": ""}]})[1]
        self.assertEqual([t["check"] for t in r["tiles"]], ["off", "auto"])

    def test_look(self):
        self.ready()
        l = self.ask("GET", "/api/settings")[1]["look"]
        for bad in ({"bg": "red"}, {"accent": "#12345"}, {"bg": "#1e293b;}"}, {"size": "xl"}, {"size": ""}, {"width": ["full"]}, {"order": "x"}, {"order": ["a"] * 300}):
            self.assertEqual(self.ask("POST", "/api/settings", {"look": {**l, **bad}})[0], 400, bad)
        s, r = self.ask("POST", "/api/settings", {"look": {**l, "bg": "#EFE7DA", "size": "l", "hide": ["storage", "home"], "order": ["*cameras", "Media", "Media", 5], "junk": 1}})
        self.assertEqual((s, r["look"]["bg"], r["look"]["hide"], r["look"]["order"]), (200, "#efe7da", ["storage"], ["*cameras", "Media"]))
        self.assertNotIn("junk", r["look"])
        for tabs, want in ((["server", "events", "server", "nope", 3], ["server", "events"]), ("server", []), (None, [])):
            self.assertEqual(self.ask("POST", "/api/settings", {"look": {**l, "tabs": tabs}})[1]["look"]["tabs"], want)
        self.ask("POST", "/api/settings", {"look": r["look"]})
        self.assertEqual(self.ask("GET", "/api/state", cookie="")[1]["look"], r["look"])  # the sign-in page uses it too
        self.assertEqual(self.ask("POST", "/api/settings", {"tiles": [{"name": "X", "group": "*cameras"}]})[1]["tiles"][0]["group"], "cameras")

    def test_old_settings_get_the_new_ones(self):
        store.write_json("config.json", {"title": "Mine"})
        self.assertEqual(store.Config().get()["look"], store.DEFAULTS["look"])

    def test_looking_at_an_address_needs_a_sign_in(self):
        self.ready()
        self.assertEqual(self.ask("POST", "/api/look", {"url": "http://192.0.2.9"}, cookie="")[0], 401)
        self.assertEqual(self.ask("POST", "/api/look", {"url": "file:///etc/passwd"})[0], 400)
        self.assertEqual(self.ask("POST", "/api/look", {"url": "127.0.0.1:9"})[1], {"up": False, "url": "http://127.0.0.1:9", "app": None, "guest": ""})
        port = self.srv.server_address[1]
        self.assertEqual(self.ask("POST", "/api/look", {"url": "127.0.0.1:%d/healthz" % port})[1], {"up": True, "url": "http://127.0.0.1:%d/healthz" % port, "app": None, "guest": ""})

    def test_camera_passwords_stay_on_the_server(self):
        self.ready()
        src = "rtsp://admin:hunter2@192.0.2.5/main"
        s, r = self.ask("POST", "/api/settings", {"cameras": [{"name": "Door", "src": src}]})
        self.assertNotIn("hunter2", json.dumps(r) + json.dumps(self.ask("GET", "/api/data")[1]))
        r["cameras"][0]["name"] = "Front door"
        self.ask("POST", "/api/settings", {"cameras": r["cameras"]})
        self.assertEqual(self.config.get()["cameras"][0]["src"], src)
        self.assertEqual(self.config.get()["cameras"][0]["name"], "Front door")

    def test_secrets_never_leave(self):
        self.ready()
        self.ask("POST", "/api/settings", {"alerts": {"url": "https://ntfy.sh/topic", "token": "tk_abc"}})
        r = json.dumps(self.ask("GET", "/api/settings")[1])
        self.assertNotIn(fake_pve.SECRET, r)
        self.assertNotIn("tk_abc", r)

    def test_sensors(self):
        self.ready()
        b = {"node": "pve1", "temp": 91, "fans": [900, 0], "watts": 120, "junk": "x"}
        self.assertEqual(self.ask("POST", "/api/sensors", b, headers={"X-Sensor-Key": "nope"})[0], 403)
        self.assertEqual(self.ask("POST", "/api/sensors", b, headers={"X-Sensor-Key": self.config.d["sensor_key"]}, cookie="")[0], 200)
        self.col.snap = self.col.read(self.config.get())
        keys = {p["key"] for p in self.app.problems()}
        self.assertTrue({"temp:pve1", "fan:pve1:1"} <= keys)


class CameraEvents(Base):
    def setUp(self):
        super().setUp()
        self.rec = tempfile.mkdtemp()
        self.now = time.time()
        self.app.events = events.Events(self.rec)
        self.ready()

    def add(self, cam, ago, eid, labels=("person",), **k):
        t = time.gmtime(self.now - ago)
        d = os.path.join(self.rec, cam, time.strftime("%Y-%m-%d", t), "detections", eid)
        os.makedirs(d)
        for name in ("thumb.jpg", "clip.mp4"):
            with open(os.path.join(d, name), "wb") as f:
                f.write(b"0123456789")
        e = {"startUtc": time.strftime("%Y-%m-%dT%H:%M:%S", t) + ".1234567Z", "labels": list(labels), "ongoing": False, "hasClip": True, "hasThumb": True, "clipSeconds": 12.5, **k}
        with open(os.path.join(d, "event.json"), "w") as f:
            json.dump(e, f)
        return d

    def test_newest_first_with_filters_and_pages(self):
        for i in range(60):
            self.add("cam1" if i % 2 else "cam2", 100 + i * 3600, "%06d-ab12" % i, ["motion"] if i % 3 else ["person", "motion"])
        self.app.events.scan()
        s, r = self.ask("GET", "/api/events")
        self.assertEqual((s, len(r["events"]), r["more"]), (200, 48, True))
        self.assertEqual([e["t"] for e in r["events"]], sorted((e["t"] for e in r["events"]), reverse=True))
        r2 = self.ask("GET", "/api/events?before=%s" % r["events"][-1]["t"])[1]
        self.assertEqual((len(r2["events"]), r2["more"]), (12, False))
        self.assertFalse({e["id"] for e in r["events"]} & {e["id"] for e in r2["events"]})
        only = self.ask("GET", "/api/events?cam=cam1&type=person")[1]["events"]
        self.assertTrue(only and all(e["cam"] == "cam1" and e["types"] == ["person"] for e in only))
        v = self.ask("GET", "/api/data")[1]["events"]
        self.assertEqual((v["on"], v["count"], len(v["latest"]), v["types"]), (True, 60, 6, ["person", "motion"]))
        self.assertTrue(all(e["types"] == ["person"] for e in v["latest"]))

    def test_cameras_are_matched_by_name(self):
        self.add("cam1", 50, "000001-aaaa")
        self.add("cam10", 60, "000002-aaaa")
        self.app.events.scan()
        self.ask("POST", "/api/settings", {"cameras": [{"name": "Front door", "src": "rtsp://192.0.2.5:8654/cam1/mainStream"}]})
        c = self.ask("GET", "/api/data")[1]["events"]["cams"]
        self.assertEqual((c["cam1"]["name"], c["cam10"]["name"], len(c["cam1"]["recent"])), ("Front door", "cam10", 1))
        self.assertEqual(c["cam1"]["id"], self.config.get()["cameras"][0]["id"])

    def test_wait_for_the_recording_and_notice_deletions(self):
        import shutil
        d = self.add("cam1", 5, "000001-aaaa", ongoing=True, hasClip=False)
        ev = self.app.events
        ev.scan()
        self.assertEqual(ev.all, [])
        with open(os.path.join(d, "event.json")) as f:
            e = json.load(f)
        with open(os.path.join(d, "event.json"), "w") as f:
            json.dump({**e, "ongoing": False, "hasClip": True}, f)
        ev.scan()
        self.assertEqual(len(ev.all), 1)
        with open(os.path.join(self.add("cam1", 4, "000002-aaaa"), "event.json"), "w") as f:
            f.write("{broken")
        ev.scan()
        self.assertEqual(len(ev.all), 1)
        shutil.rmtree(os.path.join(self.rec, "cam1"))
        ev.scan()
        self.assertEqual((ev.all, ev.view([])), ([], {"on": False}))

    def test_clips_need_a_sign_in_and_stay_in_the_folder(self):
        self.add("cam1", 5, "000001-aaaa")
        self.app.events.scan()
        u = self.app.events.all[0]["clip"]
        self.assertEqual((self.ask("GET", u)[0], self.head["Content-Type"]), (200, "video/mp4"))
        self.assertEqual(self.ask("GET", u, cookie="")[0], 401)
        self.assertEqual(self.ask("GET", "/api/events", cookie="")[0], 401)
        for bad in ("/events/../../../etc/passwd", u.replace("clip.mp4", "event.json"), u.replace("cam1", ".."), u.replace("cam1", "..%2f.."), u + "/../thumb.jpg", u.replace("000001-aaaa", "000009-aaaa")):
            self.assertEqual(self.ask("GET", bad)[0], 404, bad)
        for rng, want in (("bytes=2-4", (206, "bytes 2-4/10", "3")), ("bytes=7-", (206, "bytes 7-9/10", "3")), ("bytes=-2", (206, "bytes 8-9/10", "2")), ("bytes=5-99", (206, "bytes 5-9/10", "5")), ("bytes=50-", (416, "bytes */10", "0"))):
            s = self.ask("GET", u, headers={"Range": rng})[0]
            self.assertEqual((s, self.head["Content-Range"], self.head["Content-Length"]), want, rng)

    def test_small_pictures(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow isn't installed")
        d = self.add("cam1", 5, "000001-aaaa")
        Image.new("RGB", (3000, 1700), "red").save(os.path.join(d, "thumb.jpg"))
        self.app.events.scan()
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=20)
        c.request("GET", self.app.events.all[0]["thumb"], headers={"Cookie": self.cookie})
        r = c.getresponse()
        import io
        im = Image.open(io.BytesIO(r.read()))
        c.close()
        self.assertEqual((r.status, im.size[0], r.headers.get_all("Cache-Control")), (200, 640, ["private, max-age=86400"]))


class DemoMode(Base):
    def test_settings_can_be_seen_but_not_changed(self):
        self.app.demo = True
        self.assertEqual(self.ask("GET", "/api/settings")[0], 200)
        self.assertTrue(self.ask("GET", "/api/data")[1]["admin"])
        for p in ("setup", "login", "settings", "password", "connect", "disconnect", "discover", "look", "look-in", "alerts/test"):
            self.assertEqual(self.ask("POST", "/api/" + p, {"password": "correct horse", "title": "x", "url": "http://a"})[0], 403, p)
        self.assertEqual(self.config.get()["title"], "Homelab")


class Version(unittest.TestCase):
    def test_every_version_is_written_down(self):
        import re
        from app import __version__
        with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "CHANGELOG.md")) as f:
            self.assertEqual(re.findall(r"^## (\S+) \(", f.read(), re.M)[0], __version__)


class Apps(unittest.TestCase):
    def test_every_app_is_well_formed(self):
        import re
        for a in tiles.APPS:
            self.assertRegex(a[1], r"^([a-z0-9.-]+|https://cdn\.jsdelivr\.net/gh/[\w./@-]+)$")
            self.assertTrue(re.search(a[6], a[0], re.I), a[0])
        for q in tiles.QUIET:
            self.assertRegex(q[1], r"^[a-z0-9.-]+$")
            self.assertEqual(tiles.hint(q[0])["name"], q[0])


class NewApps(Base):
    """A container turns up in Proxmox and isn't on the dashboard yet."""

    def setUp(self):
        super().setUp()
        self.was = tiles.guest_ips, tiles.MORE
        self.page = b"<title>Streamer TV</title>"
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(outer.page)

            def log_message(self, *a):
                pass
        self.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.port = self.web.server_address[1]
        self.ips = {"100": ["127.0.0.1"]}
        tiles.guest_ips, tiles.MORE = lambda pve, g: self.ips.get(g["id"], []), [self.port]
        self.ready()
        self.find = self.app.finder
        self.url = "http://127.0.0.1:%d" % self.port

    def tearDown(self):
        tiles.guest_ips, tiles.MORE = self.was
        self.web.shutdown()
        self.web.server_close()
        super().tearDown()

    def new(self):
        return {n["guest"]: n for n in self.ask("GET", "/api/data")[1]["new"]}

    def test_asks_with_everything_filled_in(self):
        self.assertEqual(self.new(), {})
        self.find.step()
        n = self.new()
        self.assertEqual(set(n), {"100"})  # 101 has no page (yet), 103 is off, 900 is a template
        self.assertEqual((n["100"]["name"], n["100"]["url"], n["100"]["in"], n["100"]["group"]), ("Streamer TV", self.url, "media", "Media"))
        s, _ = self.ask("POST", "/api/settings", {"tiles": [{"name": "TV", "url": self.url, "guest": "100"}]})
        self.assertEqual(s, 200)
        self.assertNotIn("100", self.new())

    def test_no_page_is_mentioned_after_a_while(self):
        for i in range(4):
            for s in self.find.seen.values():
                s["at"] = 0
            self.assertNotIn("101", self.new())
            self.find.step()
        self.assertEqual((self.new()["101"]["name"], self.new()["101"]["url"]), ("photos", ""))

    def test_no_thanks_and_removed_ones_stay_away(self):
        self.find.step()
        self.ask("POST", "/api/settings", {"skip": ["100", "555", 7]})
        self.assertEqual(self.config.get()["skipped"], {"100": "media"})
        self.assertEqual(self.new(), {})
        self.config.update(skipped={"100": "an older one with that number"})
        self.assertIn("100", self.new())
        self.ask("POST", "/api/settings", {"tiles": [{"name": "TV", "url": "http://x", "guest": "100"}]})
        self.ask("POST", "/api/settings", {"tiles": []})
        self.assertEqual(self.new(), {})

    def test_a_tile_with_that_address_counts(self):
        self.find.step()
        self.ask("POST", "/api/settings", {"tiles": [{"name": "TV", "url": self.url}]})
        self.assertEqual(self.new(), {})

    def test_only_for_signed_in_people(self):
        self.find.step()
        self.config.update(open_view=True)
        self.assertEqual(self.ask("GET", "/api/data", cookie="")[1]["new"], [])
        self.assertEqual(self.ask("POST", "/api/look-in", {"guest": "100"}, cookie="")[0], 401)

    def test_the_form_fills_itself(self):
        self.assertEqual(self.ask("POST", "/api/look-in", {"guest": "100"})[1]["url"], self.url)
        self.assertEqual(self.ask("POST", "/api/look-in", {"guest": "103"})[1], {"url": ""})
        r = self.ask("POST", "/api/look", {"url": self.url})[1]
        self.assertEqual((r["app"]["name"], r["guest"]), ("Streamer TV", "100"))
        self.page = b"<title>My  own thing</title>"
        self.assertEqual(self.ask("POST", "/api/look-in", {"guest": "100"})[1]["name"], "My own thing")

    def test_a_broken_proxmox_doesnt_make_things_new(self):
        self.col.snap = {**self.col.snap, "error": {"kind": "x", "text": "x"}}
        self.find.step()
        self.assertEqual(self.new(), {})


if __name__ == "__main__":
    unittest.main()
