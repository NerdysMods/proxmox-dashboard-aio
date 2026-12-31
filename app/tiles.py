"""Tiles: are their pages up, and which apps can we find by ourselves?"""
import http.client, re, socket, ssl, threading, time, uuid, warnings
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit
from .pve import Pve, PveError

# name, icon (dashboard-icons), ports, path, group, description, words in the page that prove it
APPS = [
    ("Homepage", "homepage", [3000], "/", "Tools", "Dashboard", r"/homepage\.ico|gethomepage|^homepage$"),
    ("Homarr", "homarr", [7575], "/", "Tools", "Dashboard", r"\bhomarr\b"),
    ("Plex", "plex", [32400], "/web", "Media", "Movies and TV", r"plex"),
    ("Jellyfin", "jellyfin", [8096], "/", "Media", "Movies and TV", r"jellyfin"),
    ("Emby", "emby", [8096], "/", "Media", "Movies and TV", r"\bemby\b"),
    ("Immich", "immich", [2283], "/", "Media", "Photos and videos", r"immich"),
    ("Streamer TV", "https://cdn.jsdelivr.net/gh/NerdysMods/streamer-tv@main/app/static/icon.svg", [8090, 80], "/", "Media", "Streamers as TV channels in Plex", r"streamer[ -]?tv"),
    ("Navidrome", "navidrome", [4533], "/", "Media", "Music", r"navidrome"),
    ("Audiobookshelf", "audiobookshelf", [13378, 80], "/", "Media", "Audiobooks", r"audiobookshelf"),
    ("Kavita", "kavita", [5000], "/", "Media", "Books and comics", r"kavita"),
    ("Komga", "komga", [25600], "/", "Media", "Books and comics", r"komga"),
    ("Calibre-Web", "calibre-web", [8083], "/", "Media", "Books", r"calibre"),
    ("Sonarr", "sonarr", [8989], "/", "Downloads", "TV shows", r"sonarr"),
    ("Radarr", "radarr", [7878], "/", "Downloads", "Movies", r"radarr"),
    ("Lidarr", "lidarr", [8686], "/", "Downloads", "Music", r"lidarr"),
    ("Prowlarr", "prowlarr", [9696], "/", "Downloads", "Indexers", r"prowlarr"),
    ("Bazarr", "bazarr", [6767], "/", "Downloads", "Subtitles", r"bazarr"),
    ("Jellyseerr", "jellyseerr", [5055], "/", "Downloads", "Requests", r"jellyseerr"),
    ("Overseerr", "overseerr", [5055], "/", "Downloads", "Requests", r"overseerr"),
    ("Tautulli", "tautulli", [8181], "/", "Downloads", "Plex statistics", r"tautulli"),
    ("qBittorrent", "qbittorrent", [8080, 8090], "/", "Downloads", "Torrents", r"qbittorrent"),
    ("SABnzbd", "sabnzbd", [7777, 8080], "/", "Downloads", "Usenet", r"sabnzbd"),
    ("Transmission", "transmission", [9091], "/", "Downloads", "Torrents", r"transmission"),
    ("Nextcloud", "nextcloud", [443, 80, 8080, 11000], "/", "Files", "Files", r"nextcloud"),
    ("Paperless", "paperless-ngx", [8000, 28981], "/", "Files", "Documents", r"paperless"),
    ("Syncthing", "syncthing", [8384], "/", "Files", "File sync", r"syncthing"),
    ("Vaultwarden", "vaultwarden", [8000, 443, 80], "/", "Files", "Password vault", r"vaultwarden|bitwarden"),
    ("Pi-hole", "pi-hole", [80, 443, 8080], "/admin", "Network", "Ad blocking and DNS", r"pi-?hole"),
    ("AdGuard Home", "adguard-home", [3000, 80], "/", "Network", "Ad blocking and DNS", r"adguard"),
    ("Nginx Proxy Manager", "nginx-proxy-manager", [81], "/", "Network", "Reverse proxy", r"nginx proxy manager"),
    ("OPNsense", "opnsense", [443, 80], "/", "Network", "Firewall and router", r"opnsense"),
    ("pfSense", "pfsense", [443, 80], "/", "Network", "Firewall and router", r"pfsense"),
    ("UniFi", "unifi", [8443, 443], "/", "Network", "Network controller", r"unifi"),
    ("Home Assistant", "home-assistant", [8123], "/", "Home", "Smart home", r"home ?assistant"),
    ("Node-RED", "node-red", [1880], "/", "Home", "Automations", r"node-red"),
    ("Zigbee2MQTT", "zigbee2mqtt", [8080, 9442], "/", "Home", "Zigbee devices", r"zigbee2mqtt"),
    ("Frigate", "frigate", [8971, 5000], "/", "Cameras", "Camera recorder", r"frigate"),
    ("Neolink.NET", "reolink", [8655], "/", "Cameras", "Reolink viewer and recorder", r"neolink"),
    ("Proxmox Backup Server", "proxmox", [8007], "/", "Tools", "Backups", r"proxmox backup"),
    ("Portainer", "portainer", [9443, 9000], "/", "Tools", "Docker", r"portainer"),
    ("Uptime Kuma", "uptime-kuma", [3001], "/", "Tools", "Uptime checks", r"uptime ?kuma"),
    ("Grafana", "grafana", [3000], "/", "Tools", "Graphs", r"grafana"),
    ("Prometheus", "prometheus", [9090], "/", "Tools", "Metrics", r"prometheus"),
    ("Netdata", "netdata", [19999], "/", "Tools", "Live metrics", r"netdata"),
    ("Scrutiny", "scrutiny", [8080], "/", "Tools", "Drive health", r"scrutiny"),
    ("Gitea", "gitea", [3000], "/", "Tools", "Git", r"\bgitea\b"),
    ("Forgejo", "forgejo", [3000], "/", "Tools", "Git", r"forgejo"),
    ("n8n", "n8n", [5678], "/", "Tools", "Automations", r"\bn8n\b"),
    ("Open WebUI", "open-webui", [8080, 3000], "/", "Tools", "AI chat", r"open ?webui"),
    ("ntfy", "ntfy", [80, 2586, 8080], "/", "Tools", "Phone alerts", r"\bntfy\b"),
]
# things that usually have no page of their own: name, icon, group, description, words in the container's name
QUIET = [
    ("Tailscale", "tailscale", "Network", "Remote access", r"tailscale"),
    ("WireGuard", "wireguard", "Network", "Remote access", r"wireguard|\bwg\b"),
    ("Cloudflared", "cloudflare", "Network", "Tunnel", r"cloudflare"),
    ("OpenWrt", "openwrt", "Network", "Router", r"openwrt"),
    ("Windows", "microsoft-windows", "Computers", "Windows computer", r"windows|\bwin ?1[01]\b"),
    ("Ubuntu", "ubuntu-linux", "Computers", "Linux computer", r"ubuntu"),
    ("Debian", "debian-linux", "Computers", "Linux computer", r"debian"),
    ("Docker", "docker", "Tools", "Runs other apps", r"docker"),
    ("PostgreSQL", "postgresql", "Tools", "Database", r"postgres"),
    ("MariaDB", "mariadb", "Tools", "Database", r"mariadb|mysql"),
    ("Samba", "samba-server", "Files", "Shared folders", r"samba|\bsmb\b"),
    ("LanCache", "steam", "Files", "Game download cache", r"lan-?cache"),
    ("Minecraft", "minecraft", "Games", "Game server", r"minecraft"),
]
TLS_PORTS = {443, 8443, 9443, 8007, 8971}
PORTS = sorted({p for a in APPS for p in a[2]})
MORE = sorted({*PORTS, 82, 88, 888, 1080, 1337, 3002, 3030, 3333, 4000, 4040, 4200, 4443, 5001, 5010, 5080, 5173, 5600, 5800, 6060, 6080, 6880, 7000, 7070, 7474, 8001, 8008, 8010, 8060, 8081, 8082, 8084, 8085, 8086, 8088,
               8089, 8091, 8100, 8111, 8118, 8123, 8180, 8200, 8222, 8280, 8300, 8333, 8400, 8500, 8501, 8585, 8686, 8765, 8800, 8880, 8888, 8899, 9001, 9002, 9010, 9099, 9100, 9200, 9999, 10000, 13000, 18080})  # when looking at just one


def loose(old=False):
    c = ssl.create_default_context()  # home servers mostly use self-signed certificates; nothing secret is sent here
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    if old:  # server management pages like iDRAC and iLO can be stuck on TLS 1.0
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            c.minimum_version = ssl.TLSVersion.TLSv1
        c.set_ciphers("DEFAULT:@SECLEVEL=0")
        c.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
    return c


def fetch(url, timeout=6, limit=0, hops=3):
    """GET a page. Returns (status, text)."""
    try:
        return fetch_once(url, timeout, limit, hops)
    except ssl.SSLError:
        return fetch_once(url, timeout, limit, hops, True)


def fetch_once(url, timeout, limit, hops, old=False):
    u = urlsplit(url)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    kw = {"context": loose(old)} if u.scheme == "https" else {}
    c = cls(u.hostname, u.port, timeout=timeout, **kw)
    try:
        c.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""), headers={"User-Agent": "proxmox-dashboard-aio", "Accept": "text/html,*/*"})
        r = c.getresponse()
        to = r.getheader("Location")
        if limit and hops and r.status in (301, 302, 303, 307, 308) and to:
            n = urlsplit(to)
            if not n.netloc:
                to = "%s://%s%s" % (u.scheme, u.netloc, to if to.startswith("/") else "/" + to)
            if urlsplit(to).scheme in ("http", "https"):
                return fetch(to, timeout, limit, hops - 1)
        return r.status, r.read(limit).decode("utf-8", "replace") if limit else ""
    finally:
        c.close()


def check(url):
    """True when the page answers. A login page or a "not found" still means the app is running."""
    u = urlsplit(url)
    if u.scheme == "tcp":
        with socket.create_connection((u.hostname, u.port), 6):
            return True
    return fetch(url)[0] < 500


class Checker(threading.Thread):
    def __init__(self, config):
        super().__init__(daemon=True)
        self.config, self.state, self.wake = config, {}, threading.Event()

    def run(self):
        with ThreadPoolExecutor(12) as pool:
            while True:
                self.wake.clear()
                tiles = [t for t in self.config.get()["tiles"] if t.get("check") != "off"]
                list(pool.map(self.one, tiles))
                ids = {t["id"] for t in tiles}
                self.state = {k: v for k, v in self.state.items() if k in ids}
                self.wake.wait(30)

    def one(self, t):
        url = t["check"] if t.get("check") not in (None, "", "auto") else t["url"]
        s = self.state.get(t["id"])
        if not s or s["url"] != url:
            s = {"url": url, "status": "checking", "fails": 0}
        try:
            good = check(url)
        except Exception:
            good = False
        fails = 0 if good else s["fails"] + 1
        self.state[t["id"]] = {"url": url, "fails": fails, "status": "up" if good else "down" if fails >= 2 else s["status"]}

    def view(self, tiles):
        return [{**t, "status": "off" if t.get("check") == "off" else self.state.get(t["id"], {}).get("status", "checking")} for t in tiles]


# ---- finding apps ----
def guest_ips(pve, g):
    n = "/nodes/%s" % quote(g["node"])
    try:
        if g["type"] == "lxc":
            rows = pve.get("%s/lxc/%s/interfaces" % (n, g["id"]), 8) or []
        else:
            rows = (pve.get("%s/qemu/%s/agent/network-get-interfaces" % (n, g["id"]), 8) or {}).get("result") or []
    except PveError:
        return []
    out = []
    for r in rows:
        if re.match(r"lo$|docker|br-|veth|tailscale|wg|tun", r.get("name", "")):
            continue
        ips = [a.get("ip-address") for a in r.get("ip-addresses") or [] if a.get("ip-address-type") in ("inet", "ipv4")]
        if not ips and r.get("inet"):
            ips = [r["inet"].split("/")[0]]
        out += [ip for ip in ips if ip and not ip.startswith(("127.", "169.254."))]
    return out


def is_open(ip, port):
    try:
        with socket.create_connection((ip, port), 0.8):
            return True
    except OSError:
        return False


def recognise(port, body):
    """Which app is this page? Returns (app or None, title)."""
    title = re.sub(r"\s+", " ", (re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S) or ["", ""])[1]).strip()
    for a in APPS:  # the page title is the best evidence, then the page itself on that app's usual port
        if re.search(a[6], title, re.I):
            return a, title
    hits = [a for a in APPS if re.search(a[6], body, re.I)]
    for a in hits:
        if port in a[2] and (len(hits) < 5 or a[0] in ("Homepage", "Homarr")):  # a page that names many apps is some other dashboard
            return a, title
    return (next(a for a in APPS if a[0] == "Plex") if port == 32400 else None), title


def look(ip, port):
    """Fetch the page behind an open port and name the app if we can."""
    for scheme in ("https", "http") if port in TLS_PORTS else ("http", "https"):
        base = "%s://%s%s" % (scheme, ip, "" if (scheme, port) in (("http", 80), ("https", 443)) else ":%d" % port)
        try:
            status, body = fetch(base + "/", 4, 60000)
        except Exception:
            continue
        if status == 400 and scheme == "http":
            continue  # usually "this port wants https"
        app, title = recognise(port, body)
        return base, app, title
    return None, None, ""


def look_at(url):
    """Somebody typed an address: does it answer, and what is it? Tries https too if they typed http."""
    u = urlsplit(url)
    for scheme in dict.fromkeys((u.scheme, "https", "http")):
        try:
            status, body = fetch("%s://%s%s" % (scheme, u.netloc, u.path or "/"), 5, 60000)
        except Exception:
            continue
        if status == 400 and scheme == "http":
            continue
        app, _ = recognise(u.port or (443 if scheme == "https" else 80), body)
        return {"up": status < 500, "url": scheme + url[len(u.scheme):], "app": card(app) if app else None}
    return {"up": False, "url": url, "app": None}


def card(a):
    return {"name": a[0], "icon": a[1], "group": a[4], "desc": a[5]}


def hint(name):
    """What a container called this probably is, so nobody has to type it."""
    a = next((a for a in APPS if re.search(a[6], name, re.I)), None)
    if a:
        return card(a)
    q = next((q for q in QUIET if re.search(q[4], name, re.I)), None)
    return {"name": q[0], "icon": q[1], "group": q[2], "desc": q[3]} if q else None


def look_in(pve, g):
    """Find the page of one container or VM. Returns (its addresses, what to fill in)."""
    ips = guest_ips(pve, g)
    pages = []
    if ips:
        with ThreadPoolExecutor(32) as pool:
            jobs = [(ip, p, pool.submit(is_open, ip, p)) for ip in ips[:3] for p in MORE]
            for j in [pool.submit(look, ip, p) for ip, p, j in jobs if j.result()]:
                base, app, title = j.result()
                if base:
                    pages.append((base, app, title))
    usual = lambda base: urlsplit(base).port is None  # no port number to type
    pages.sort(key=lambda x: (x[1] is None, not usual(x[0]), not x[0].startswith("https"), not x[2]))
    base, app, title = pages[0] if pages else ("", None, "")
    h = card(app) if app else hint(g["name"]) or {"name": title[:40] or g["name"], "icon": "", "group": "", "desc": ""}
    return ips, {**h, "url": base + (app[3] if app and app[3] != "/" else ""), "guest": g["id"]}


class Finder(threading.Thread):
    """Notices containers and VMs that aren't on the dashboard yet, and looks once in a while what's in them."""
    WAITS = (0, 60, 120, 300)  # a new app often needs a few minutes before its page works

    def __init__(self, config, collector):
        super().__init__(daemon=True)
        self.config, self.collector, self.seen = config, collector, {}

    def run(self):
        while True:
            try:
                self.step()
            except Exception as e:
                print("new apps:", repr(e)[:200], flush=True)
            time.sleep(10)

    def left(self, c=None, but=False):
        """Running containers and VMs without a tile. but=True leaves out ones somebody said no to."""
        c = c or self.config.get()
        linked, no = {t.get("guest") for t in c["tiles"]}, c["skipped"] if but else {}
        return [g for g in self.collector.snap["guests"] if g["status"] == "running" and g["id"] not in linked and no.get(g["id"]) != g["name"]]

    def step(self):
        c = self.config.get()
        if not c["pve"]["secret"] or self.collector.snap["error"]:
            return
        left = self.left(c, True)
        names = {(g["id"], g["name"]) for g in left}
        self.seen = {k: v for k, v in self.seen.items() if k in names}
        for g in left:
            s = self.seen.setdefault((g["id"], g["name"]), {"tries": 0, "at": 0, "ips": [], "card": None})
            if s["card"] and s["card"]["url"] or time.time() < s["at"]:
                continue
            p = c["pve"]
            s["ips"], s["card"] = look_in(Pve(p["url"], p["token"], p["secret"], p["fingerprint"]), g)
            s["tries"] += 1
            s["at"] = time.time() + (self.WAITS[s["tries"]] if s["tries"] < len(self.WAITS) else 3600)

    def view(self):
        """What to ask about. One without a page is only mentioned after a few tries, and never if a tile already points at it."""
        c = self.config.get()
        hosts = {urlsplit(t["url"]).hostname for t in c["tiles"] if t["url"]}
        out = []
        for g in self.left(c, True):
            s = self.seen.get((g["id"], g["name"]))
            if s and s["card"] and not hosts & set(s["ips"]) and (s["card"]["url"] or s["tries"] >= len(self.WAITS)):
                out.append({**s["card"], "in": g["name"], "type": g["type"]})
        return out


def gateways(pve, nodes):
    out = []
    for n in nodes:
        try:
            out += [r.get("gateway") for r in pve.get("/nodes/%s/network" % quote(n), 8) or [] if r.get("gateway")]
        except PveError:
            pass
    return list(dict.fromkeys(g for g in out if re.fullmatch(r"[\d.]+", g)))


def discover(pve, guests, tiles):
    """Look at every running container and VM for apps we know. Only runs when somebody presses the button. (Finder below looks at new ones by itself.)"""
    running = [g for g in guests if g["status"] == "running"]
    have = {(urlsplit(t["url"]).hostname, urlsplit(t["url"]).port or (443 if t["url"].startswith("https") else 80)) for t in tiles if t["url"]}
    linked = {t.get("guest") for t in tiles}
    found, blind = [], []
    with ThreadPoolExecutor(64) as pool:
        ips = {g["id"]: guest_ips(pve, g) for g in running}
        jobs = [(g, ip, port, pool.submit(is_open, ip, port)) for g in running for ip in ips[g["id"]][:3] for port in PORTS]
        pages = [(g, ip, port, pool.submit(look, ip, port)) for g, ip, port, j in jobs if j.result()]
        per = {}
        for g, ip, port, j in pages:
            base, app, title = j.result()
            if base:
                per.setdefault(g["id"], []).append((g, ip, port, base, app, title))
    for g in running:
        rows, names = per.get(g["id"], []), set()
        rows.sort(key=lambda r: (r[4] is None, not r[3].startswith("https")))
        known = any(r[4] for r in rows)
        for g_, ip, port, base, app, title in rows:
            if (ip, port) in have:
                known = True
                continue
            name = app[0] if app else title[:40] or g["name"]
            if name in names or (known and not app):
                continue  # one tile per app; ignore odd extra ports when we recognised something
            names.add(name)
            h = card(app) if app else hint(g["name"]) or {"name": name, "icon": "", "group": "Other", "desc": ""}
            found.append({**h, "url": base + (app[3] if app and app[3] != "/" else ""), "guest": g["id"], "from": g["name"], "sure": bool(app)})
        if not rows and g["id"] not in linked:
            blind.append({"id": g["id"], "from": g["name"], "why": "no web page found" if ips[g["id"]] else "couldn't read its address",
                          **(hint(g["name"]) or {"name": g["name"], "icon": "", "group": "Other", "desc": ""}), "known": bool(hint(g["name"]))})
    seen = {ip for v in ips.values() for ip in v}
    for gw in gateways(pve, sorted({g["node"] for g in guests})):  # the router is often a VM that won't say its address, but Proxmox knows it
        if gw in seen or {(gw, 443), (gw, 80)} & have:
            continue
        base, app, _ = next((r for r in (look(gw, p) for p in (443, 80) if is_open(gw, p)) if r[1]), (None, None, ""))
        if app:
            g = next((g for g in running if re.search(app[6], g["name"], re.I)), None)
            found.append({**card(app), "url": base, "guest": g["id"] if g else "", "from": g["name"] if g else "your router", "sure": True})
            blind = [b for b in blind if not g or b["id"] != g["id"]]
    return {"found": found, "blind": blind}


def new_id():
    return uuid.uuid4().hex[:8]
