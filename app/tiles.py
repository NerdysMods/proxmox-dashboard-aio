"""Tiles: are their pages up, and which apps can we find by ourselves?"""
import http.client, re, socket, ssl, threading, uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit
from .pve import PveError

# name, icon (dashboard-icons), ports, path, group, description, words in the page that prove it
APPS = [
    ("Homepage", "homepage", [3000], "/", "Tools", "Dashboard", r"/homepage\.ico|gethomepage|^homepage$"),
    ("Homarr", "homarr", [7575], "/", "Tools", "Dashboard", r"\bhomarr\b"),
    ("Plex", "plex", [32400], "/web", "Media", "Movies and TV", r"plex"),
    ("Jellyfin", "jellyfin", [8096], "/", "Media", "Movies and TV", r"jellyfin"),
    ("Emby", "emby", [8096], "/", "Media", "Movies and TV", r"\bemby\b"),
    ("Immich", "immich", [2283], "/", "Media", "Photos and videos", r"immich"),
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
TLS_PORTS = {443, 8443, 9443, 8007, 8971}
PORTS = sorted({p for a in APPS for p in a[2]})


def loose():
    c = ssl.create_default_context()  # home servers mostly use self-signed certificates; nothing secret is sent here
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    return c


def fetch(url, timeout=6, limit=0, hops=3):
    """GET a page. Returns (status, text)."""
    u = urlsplit(url)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    kw = {"context": loose()} if u.scheme == "https" else {}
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


def look(ip, port):
    """Fetch the page behind an open port and name the app if we can."""
    schemes = ("https", "http") if port in TLS_PORTS else ("http", "https")
    for scheme in schemes:
        base = "%s://%s%s" % (scheme, ip, "" if (scheme, port) in (("http", 80), ("https", 443)) else ":%d" % port)
        try:
            status, text = fetch(base + "/", 4, 60000)
        except Exception:
            continue
        if status == 400 and scheme == "http":
            continue  # usually "this port wants https"
        title = re.sub(r"\s+", " ", (re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S) or ["", ""])[1]).strip()
        for a in APPS:  # the page title is the best evidence, then the page itself on that app's usual port
            if re.search(a[6], title, re.I):
                return base, a, title
        hits = [a for a in APPS if re.search(a[6], text, re.I)]
        for a in hits:
            if port in a[2] and (len(hits) < 5 or a[0] in ("Homepage", "Homarr")):  # a page that names many apps is some other dashboard
                return base, a, title
        if port == 32400:
            return base, APPS[0], title
        return base, None, title
    return None, None, ""


def discover(pve, guests, tiles):
    """Look at every running container and VM for apps we know. Only runs when somebody presses the button."""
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
            guess = next((a for a in APPS if re.search(a[6], g["name"], re.I)), None) if not app else app
            a = app or guess
            found.append({"name": a[0] if a else name, "url": base + (a[3] if a and a[3] != "/" else ""), "icon": a[1] if a else "", "group": a[4] if a else "Other",
                          "desc": a[5] if a else "", "guest": g["id"], "from": g["name"], "sure": bool(app)})
        if not rows and g["id"] not in linked:
            blind.append({"id": g["id"], "name": g["name"], "why": "no web page found" if ips[g["id"]] else "couldn't read its address"})
    return {"found": found, "blind": blind}


def new_id():
    return uuid.uuid4().hex[:8]
