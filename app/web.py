"""The web server: pages, sign-in, settings and live numbers. Plain Python, no extra packages."""
import hmac, json, os, re, socket, threading, time
from concurrent.futures import ThreadPoolExecutor
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from . import __version__, alerts, auth, cameras, events, problems, tiles
from .pve import PveError, Pve, clean_url, read_cert, try_key

STATIC = os.path.join(os.path.dirname(__file__), "static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
CSP = ("default-src 'self'; img-src 'self' https: http: data:; style-src 'self' 'unsafe-inline'; frame-src 'self'; frame-ancestors 'self'; "
       "base-uri 'none'; form-action 'self'; object-src 'none'")
CAM_CSP = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; media-src 'self' blob: data:; connect-src 'self' ws: wss:; frame-ancestors 'self'"


class Bad(Exception):
    def __init__(self, text, status=400):
        super().__init__(text)
        self.text, self.status = text, status


def text(v, n, what, need=False):
    v = v.strip() if isinstance(v, str) else ""
    if need and not v:
        raise Bad("Please fill in the %s" % what)
    return v[:n]


def web_address(v, what, need=False, schemes=("http", "https")):
    v = text(v, 500, what, need)
    if v and "://" not in v and schemes[0] == "http":
        v = "http://" + v
    if v:
        try:
            u = urlsplit(v)
            good = u.scheme in schemes and u.hostname and (u.port is None or u.port > 0) and not re.search(r"\s", v)
        except ValueError:
            good = False
        if not good:
            raise Bad("The %s doesn't look right. It should start with %s://" % (what, " or ".join(schemes)))
    return v


def number(v, low, high, what):
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise Bad("%s should be a number" % what)
    if not low <= v <= high:
        raise Bad("%s should be between %d and %d" % (what, low, high))
    return v


def rows(v, most, what):
    if not isinstance(v, list) or len(v) > most or not all(isinstance(x, dict) for x in v):
        raise Bad("That list of %s doesn't look right" % what)
    return v


def ident(v):
    return v if isinstance(v, str) and re.fullmatch(r"[a-z0-9]{4,16}", v) else tiles.new_id()


def clean_tiles(v):
    out = []
    for t in rows(v, 200, "tiles"):
        icon = text(t.get("icon"), 300, "icon")
        if icon and not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,60}", icon):
            icon = web_address(icon, "icon address")
        chk = text(t.get("check"), 500, "check")
        if chk not in ("", "auto", "off"):
            chk = web_address(chk, "check address", schemes=("http", "https", "tcp"))
            if chk.startswith("tcp:") and not urlsplit(chk).port:
                raise Bad("A tcp:// check needs a port, like tcp://192.168.1.5:22")
        url = web_address(t.get("url"), "tile address")
        out.append({"id": ident(t.get("id")), "name": text(t.get("name"), 60, "tile's name", True), "url": url, "icon": icon, "desc": text(t.get("desc"), 80, "description"),
                    "group": text(t.get("group"), 40, "group").lstrip("* ") or "Apps", "check": ("auto" if url else "off") if chk in ("", "auto") else chk, "guest": text(str(t.get("guest") or ""), 12, "container")})
    return out


def clean_cameras(v, old):
    out, old = [], {c["id"]: c for c in old}
    for c in rows(v, 32, "cameras"):
        cid = c.get("id") if c.get("id") in old else "cam" + tiles.new_id()
        src = text(c.get("src"), 500, "camera address", True)
        if cid in old and src == cameras.hide(old[cid]["src"]):
            src = old[cid]["src"]  # unchanged: the page only ever saw the password as ***
        out.append({"id": cid, "name": text(c.get("name"), 60, "camera's name", True), "src": web_address(src, "camera address", True, ("rtsp", "rtsps", "rtmp", "http", "https"))})
    return out


def clean_limits(v):
    if not isinstance(v, dict):
        raise Bad("Those limits don't look right")
    per = v.get("storages") if isinstance(v.get("storages"), dict) else {}
    return {"storage": number(v.get("storage"), 50, 99, "Storage limit"), "backup_days": number(v.get("backup_days"), 1, 365, "Backup days"), "temp": number(v.get("temp"), 40, 110, "Temperature limit"),
            "storages": {str(k)[:100]: number(x, 50, 99, "Limit for " + str(k)[:40]) for k, x in list(per.items())[:200] if x not in ("", None)}}


def clean_guests(v):
    if not isinstance(v, dict):
        raise Bad("That list of containers doesn't look right")
    return {str(k): {"off_ok": bool(o.get("off_ok")), "no_backup_ok": bool(o.get("no_backup_ok"))} for k, o in v.items() if str(k).isdigit() and isinstance(o, dict) and (o.get("off_ok") or o.get("no_backup_ok"))}


def clean_look(v):
    v = v if isinstance(v, dict) else {}
    out = {}
    for k in ("bg", "accent"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(v.get(k))):
            raise Bad("That color doesn't look right")
        out[k] = v[k].lower()
    for k, ok in (("size", "sml"), ("width", ("normal", "wide", "full"))):
        if not isinstance(v.get(k), str) or v[k] not in tuple(ok):
            raise Bad("That layout doesn't look right")
        out[k] = v[k]
    out.update({k: v.get(k) is True for k in ("stats", "desc", "strip")}, events=v.get("events") is not False)
    out["hide"] = [t for t in ("events", "server", "storage", "backups") if t in (v.get("hide") or [])]
    tabs = v.get("tabs") or []
    out["tabs"] = list(dict.fromkeys(t for t in tabs if t in ("home", "events", "server", "storage", "backups", "settings"))) if isinstance(tabs, list) else []
    order = v.get("order") or []
    if not isinstance(order, list) or len(order) > 200:
        raise Bad("That order doesn't look right")
    out["order"] = list(dict.fromkeys(text(x, 40, "section") for x in order if isinstance(x, str) and x.strip()))
    return out


class App:
    demo = False

    def __init__(self, config, collector, checker, cams, sessions, evs=None):
        self.events = evs or events.Events()
        self.config, self.collector, self.checker, self.cams, self.sessions = config, collector, checker, cams, sessions
        self.alerts = alerts.Alerts(config, lambda: (self.problems(), bool(collector.snap["error"]) or not collector.snap["t"]))
        self.finding = threading.Lock()
        self.finder = tiles.Finder(config, collector)
        self.files = {}
        for f in os.listdir(STATIC):
            with open(os.path.join(STATIC, f), "rb") as h:
                self.files[f] = (h.read(), TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))

    def problems(self):
        cfg = self.config.get()
        return problems.find(self.collector.snap, cfg, self.checker.view(cfg["tiles"]), time.time(), set(self.collector.sensors))

    def data(self, admin):
        cfg, s = self.config.get(), self.collector.snap
        notes = [n for n in (self.alerts.error if cfg["alerts"]["url"] else "", self.cams.error if cfg["cameras"] else "") if n] if admin else []
        return {"now": time.time(), "version": __version__, "title": cfg["title"], "admin": admin, "demo": self.demo, "connected": bool(cfg["pve"]["secret"]), "snap": s,
                "problems": self.problems(), "tiles": self.checker.view(cfg["tiles"]), "cameras": [{"id": c["id"], "name": c["name"]} for c in cfg["cameras"]],
                "guests": cfg["guests"], "limits": cfg["limits"], "alerts": bool(cfg["alerts"]["url"]), "notes": notes, "look": cfg["look"],
                "events": self.events.view(cfg["cameras"]), "new": self.finder.view() if admin else []}

    def settings(self):
        c = self.config.get()
        return {"title": c["title"], "open_view": c["open_view"], "pve": {"url": c["pve"]["url"], "token": c["pve"]["token"], "set": bool(c["pve"]["secret"]), "pinned": bool(c["pve"]["fingerprint"])},
                "tiles": c["tiles"], "cameras": [{**x, "src": cameras.hide(x["src"])} for x in c["cameras"]], "guests": c["guests"], "limits": c["limits"], "wan": c["wan"],
                "alerts": {"url": c["alerts"]["url"], "token_set": bool(c["alerts"]["token"])}, "sensor_key": c["sensor_key"], "look": c["look"],
                "hints": {g["id"]: h for g in self.collector.snap["guests"] for h in [tiles.hint(g["name"])] if h}, "apps": [tiles.card(a) for a in tiles.APPS]}

    def save(self, body):
        c, new = self.config.get(), {}
        for k, v in body.items():
            if k == "title":
                new[k] = text(v, 40, "name") or "Homelab"
            elif k == "open_view":
                new[k] = v is True
            elif k == "tiles":
                new[k] = clean_tiles(v)
            elif k == "cameras":
                new[k] = clean_cameras(v, c["cameras"])
            elif k == "guests":
                new[k] = clean_guests(v)
            elif k == "skip":  # "No thanks" for these
                names = {g["id"]: g["name"] for g in self.collector.snap["guests"]}
                new["skipped"] = {**c["skipped"], **{i: names[i] for i in (v if isinstance(v, list) else []) if isinstance(i, str) and i in names}}
            elif k == "limits":
                new[k] = clean_limits(v)
            elif k == "look":
                new[k] = clean_look(v)
            elif k == "wan":
                v = v if isinstance(v, dict) else {}
                vm, dev = text(str(v.get("vmid") or ""), 12, "router"), text(v.get("dev"), 12, "network card")
                if vm and not (vm.isdigit() and re.fullmatch(r"net\d+", dev)):
                    raise Bad("Pick the router's network card too, like net1")
                new[k] = {"vmid": vm, "dev": dev if vm else ""}
            elif k == "alerts":
                v = v if isinstance(v, dict) else {}
                url = web_address(v.get("url"), "alert address")
                if url and not re.fullmatch(r"/([^/]+/)*[A-Za-z0-9_-]{1,64}/?", urlsplit(url).path):
                    raise Bad("The alert address should end with your topic, like https://ntfy.sh/my-secret-topic")
                tok = text(v.get("token"), 200, "token")
                new[k] = {"url": url, "token": "" if not url or v.get("clear_token") else tok or c["alerts"]["token"]}
            else:
                raise Bad("Unknown setting: %s" % str(k)[:30])
        if "tiles" in new:  # somebody who takes a tile away doesn't want to hear it's new
            names = {g["id"]: g["name"] for g in self.collector.snap["guests"]}
            gone = {t["guest"] for t in c["tiles"]} - {t["guest"] for t in new["tiles"]}
            new["skipped"] = {**new.get("skipped", c["skipped"]), **{i: names[i] for i in gone if i in names}}
        self.config.update(**new)
        if "tiles" in new:
            self.checker.wake.set()
        if "cameras" in new:
            self.cams.wake.set()
        if "wan" in new:
            self.collector.last_net = None
            self.collector.wake.set()

    def connect(self, b):
        old = self.config.get()["pve"]
        url, token = clean_url(text(b.get("url"), 300, "address")), text(b.get("token"), 200, "token name", True)
        secret = text(b.get("secret"), 200, "token secret") or (old["secret"] if (url, token) == (old["url"], old["token"]) else "")
        if not secret:
            raise Bad("Please paste the token's secret too")
        cert = read_cert(url)
        info = try_key(url, token, secret, cert["fingerprint"])
        if "Sys.Audit" in info["missing"] or "VM.Audit" in info["missing"]:
            raise Bad("The key works, but it isn't allowed to look at your server. Run the setup commands again, including the \"acl modify\" line")
        self.config.update(pve={"url": url, "token": token, "secret": secret, "fingerprint": cert["fingerprint"]})
        self.collector.reset()
        return info

    def discover(self):
        if not self.finding.acquire(blocking=False):
            raise Bad("Already looking. Give it a moment")
        try:
            c = self.config.get()
            if not c["pve"]["secret"]:
                raise Bad("Connect to Proxmox first")
            end = time.time() + 25
            while not self.collector.snap["guests"] and not self.collector.snap["error"] and time.time() < end:
                time.sleep(0.5)
            p = c["pve"]
            return tiles.discover(Pve(p["url"], p["token"], p["secret"], p["fingerprint"]), self.collector.snap["guests"], c["tiles"])
        finally:
            self.finding.release()

    def look_in(self, gid):
        """Somebody picked a container in the form: find its page and what it is."""
        g = next((g for g in self.collector.snap["guests"] if g["id"] == gid), None)
        if not g or g["status"] != "running":
            return {"url": ""}
        p = self.config.get()["pve"]
        return tiles.look_in(Pve(p["url"], p["token"], p["secret"], p["fingerprint"]), g)[1]

    def whose(self, url):
        """Which container or VM has this address?"""
        host, p = urlsplit(url).hostname, self.config.get()["pve"]
        running = [g for g in self.collector.snap["guests"] if g["status"] == "running"]
        if not p["secret"] or not running or not re.fullmatch(r"[\d.]+", host or ""):
            return ""
        pve = Pve(p["url"], p["token"], p["secret"], p["fingerprint"])
        with ThreadPoolExecutor(8) as pool:
            return next((g["id"] for g, ips in zip(running, pool.map(lambda g: tiles.guest_ips(pve, g), running)) if host in ips), "")

    def sensors(self, b):
        node = text(b.get("node"), 60, "node", True)

        def f(k):
            v = b.get(k)
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and -100 < v < 100000 else None
        fans = [float(x) if isinstance(x, (int, float)) else 0 for x in b.get("fans") or []][:32] if isinstance(b.get("fans"), list) else []
        if len(self.collector.sensors) < 50 or node in self.collector.sensors:
            self.collector.sensors[node] = {"t": time.time(), "temp": f("temp"), "watts": f("watts"), "inlet": f("inlet"), "exhaust": f("exhaust"), "fans": fans}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    address_family = socket.AF_INET

    def __init__(self, addr, app):
        super().__init__(addr, Handler)
        self.app = app

    def handle_error(self, request, client):  # a browser closing a tab is not worth a page of log
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    server_version, sys_version = "proxmox-dashboard-aio", ""

    def log_message(self, *a):
        pass

    @property
    def app(self):
        return self.server.app

    def token(self):
        try:
            m = SimpleCookie(self.headers.get("Cookie", "")).get("dash")
            return m.value if m else ""
        except Exception:
            return ""

    def admin(self):
        return self.app.demo or self.app.sessions.ok(self.token())  # the demo shows Settings, but do_POST refuses every change

    def viewer(self):
        c = self.app.config.d
        return bool(c["password"]) and (c["open_view"] or self.admin()) or self.app.demo

    def reply(self, status, body, ctype="application/json", extra=(), csp=CSP):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(body))), *(() if dict(extra).get("Cache-Control") else (("Cache-Control", "no-store" if ctype == "application/json" else "no-cache"),)),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", csp), *extra):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def cookie(self, value, age):
        safe = "; Secure" if self.headers.get("X-Forwarded-Proto", "") == "https" else ""
        age = "" if age is None else "; Max-Age=%d" % age  # without an age, the browser forgets it when it closes
        return [("Set-Cookie", "dash=%s; Path=/%s; HttpOnly; SameSite=Lax%s" % (value, age, safe))]

    def renewed(self):
        t = self.token()
        return self.cookie(t, self.app.sessions.age("always")) if not self.app.demo and self.app.sessions.renew(t) else ()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlsplit(self.path)
        p, a = u.path, self.app
        try:
            if p == "/healthz":
                return self.reply(200, {"ok": True})
            if p == "/" or p == "/index.html":
                return self.reply(200, *a.files["index.html"])
            if p.startswith("/static/") and p[8:] in a.files:
                return self.reply(200, *a.files[p[8:]])
            if p == "/api/state":
                return self.reply(200, {"setup": bool(a.config.d["password"]) or a.demo, "view": self.viewer(), "admin": self.admin(), "title": a.config.d["title"] if self.viewer() else "", "look": a.config.d["look"]}, extra=self.renewed())
            if p.startswith(("/api/", "/cams/", "/events/")):
                if not self.viewer():
                    return self.reply(401, {"error": "Please sign in"})
                if p == "/api/data":
                    return self.reply(200, a.data(self.admin()), extra=self.renewed())
                if p == "/api/history":
                    node = (parse_qs(u.query).get("node") or [""])[0]
                    return self.reply(200, a.collector.history(node))
                if p == "/api/events":
                    q = {k: x[0] for k, x in parse_qs(u.query).items()}
                    before = float(q["before"]) if re.fullmatch(r"\d{1,12}(\.\d{1,6})?", q.get("before", "")) else None
                    return self.reply(200, a.events.page(before, q.get("cam", "")[:64], q.get("type", "")[:20]))
                if p.startswith("/events/"):
                    return self.event_file(p)
                if p == "/cams/api/ws":
                    return cameras.tunnel(self, u.query, a.config.get()["cameras"], self.viewer)
                if p.startswith("/cams/") and p[6:] in cameras.PLAYER:
                    s, body, ctype = cameras.player_file(p[6:])
                    return self.reply(s, body, ctype, csp=CAM_CSP)
                if p in ("/api/settings", "/api/devices"):
                    if not self.admin():
                        return self.reply(401, {"error": "Please sign in"})
                    if p == "/api/devices":
                        return self.reply(200, {"count": a.sessions.count(), **(a.sessions.get(self.token()) or {"until": 0, "keep": ""})})
                    return self.reply(200, a.settings())
            return self.reply(404, {"error": "Not found"})
        except PveError as e:
            self.reply(502, {"error": e.text})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:
            print("web:", p, repr(e), flush=True)
            self.close_connection = True
            try:
                self.reply(500, {"error": "Something went wrong (%s)" % type(e).__name__})
            except OSError:
                pass

    def event_file(self, p):
        f = self.app.events.file(p)
        if not f:
            return self.reply(404, {"error": "Not found"})
        small = self.app.events.shrink(f[1]) if f[0] == "small.jpg" else None
        if small:
            return self.reply(200, small, "image/jpeg", [("Cache-Control", "private, max-age=86400")])
        events.send(self, f[1], "video/mp4" if f[0] == "clip.mp4" else "image/jpeg")

    def body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= 262144:
            self.close_connection = True
            raise Bad("That's too much at once", 413)
        try:
            b = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            b = None
        if not isinstance(b, dict):
            raise Bad("That request doesn't look right")
        return b

    def do_POST(self):
        p, a, ip = urlsplit(self.path).path, self.app, self.client_address[0]
        try:
            b = self.body()
            if p == "/api/sensors":

                if not hmac.compare_digest(self.headers.get("X-Sensor-Key", "").encode(), a.config.d["sensor_key"].encode() or b"-"):
                    raise Bad("Wrong sensor key", 403)
                a.sensors(b)
                return self.reply(200, {"ok": True})
            if self.headers.get("X-Dash") != "1":  # other websites can't add this header, so they can't press our buttons
                raise Bad("That request didn't come from the dashboard", 403)
            if a.demo:
                raise Bad("This is the demo, so nothing can be changed", 403)
            if p == "/api/setup":
                if a.config.d["password"]:
                    raise Bad("This dashboard already has a password", 403)
                a.config.update(password=auth.make_hash(self.new_password(b.get("password"))))
                return self.reply(200, {"ok": True, "connected": bool(a.config.d["pve"]["secret"])}, extra=self.cookie(*a.sessions.new(b.get("keep"))))
            if p == "/api/login":
                if a.sessions.locked(ip):
                    raise Bad("Too many tries. Wait five minutes and try again", 429)
                if not auth.check_hash(str(b.get("password", ""))[:200], a.config.d["password"]):
                    a.sessions.failed(ip)
                    raise Bad("That password isn't right", 401)
                return self.reply(200, {"ok": True}, extra=self.cookie(*a.sessions.new(b.get("keep"))))
            if not self.admin():
                raise Bad("Please sign in", 401)
            if p == "/api/logout":
                a.sessions.drop(None if b.get("all") is True else self.token())
                return self.reply(200, {"ok": True}, extra=self.cookie("", 0))
            if p == "/api/settings":
                a.save(b)
                return self.reply(200, a.settings())
            if p == "/api/password":
                if not auth.check_hash(str(b.get("old", ""))[:200], a.config.d["password"]):
                    raise Bad("Your current password isn't right")
                a.config.update(password=auth.make_hash(self.new_password(b.get("password"))))
                keep = (a.sessions.get(self.token()) or {}).get("keep")
                a.sessions.drop()
                return self.reply(200, {"ok": True}, extra=self.cookie(*a.sessions.new(keep)))
            if p == "/api/connect":
                return self.reply(200, a.connect(b))
            if p == "/api/disconnect":
                a.config.update(pve={"url": "", "token": "", "secret": "", "fingerprint": ""})
                a.collector.reset()
                return self.reply(200, a.settings())
            if p == "/api/discover":
                return self.reply(200, a.discover())
            if p == "/api/look":
                url = web_address(b.get("url"), "web address", True)
                return self.reply(200, {**tiles.look_at(url), "guest": a.whose(url)})
            if p == "/api/look-in":
                return self.reply(200, a.look_in(str(b.get("guest"))[:12]))
            if p == "/api/alerts/test":
                c = a.config.get()
                if not c["alerts"]["url"]:
                    raise Bad("Save an alert address first")
                try:
                    alerts.send(c, "Test from your dashboard", "Alerts are working. This is only a test.", 3, "white_check_mark")
                except Exception as e:
                    raise Bad("Couldn't send it: %s" % (getattr(e, "reason", None) or e))
                return self.reply(200, {"ok": True})
            raise Bad("Not found", 404)
        except Bad as e:
            self.reply(e.status, {"error": e.text})
        except PveError as e:
            self.reply(400, {"error": e.text})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:
            print("web:", p, repr(e), flush=True)
            self.reply(500, {"error": "Something went wrong (%s)" % type(e).__name__})

    @staticmethod
    def new_password(v):
        if not isinstance(v, str) or not 8 <= len(v) <= 200:
            raise Bad("Pick a password with at least 8 characters")
        return v
