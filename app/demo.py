"""Made-up numbers, so anyone can look around without a Proxmox server: start it with DEMO=1."""
import math, random, time

from .events import Events

GiB, TB = 1024 ** 3, 10 ** 12


class Demo:
    def __init__(self):
        self.sensors = {"pve": {"t": time.time()}}
        self.last_net = None

    def start(self):
        pass

    @property
    def snap(self):
        now = time.time()
        w = lambda k, p=60: (math.sin(now / p + k) + 1) / 2
        names = [("100", "jellyfin", "lxc", 6 + 9 * w(1), 2.1, 8, 9, 32), ("101", "nextcloud", "lxc", 1.4 * w(2), 1.3, 4, 11, 40), ("102", "pihole", "lxc", 0.3, 0.2, 1, 2, 8),
                 ("103", "home-assistant", "qemu", 2 + w(3), 3.6, 4, 0, 32), ("104", "immich", "lxc", 3 * w(4), 4.2, 16, 29, 32), ("105", "game-server", "qemu", 0, 0, 16, 0, 120),
                 ("106", "vaultwarden", "lxc", 0.1, 0.1, 1, 1, 4), ("107", "streamers", "lxc", 0.2, 0.2, 4, 2, 16)]
        guests = [{"id": i, "name": n, "type": t, "node": "pve", "status": "stopped" if n == "game-server" else "running", "cpu": c, "mem": m * GiB, "maxmem": mm * GiB, "disk": d * GiB,
                   "maxdisk": md * GiB, "uptime": 0 if n == "game-server" else 86400 * 12, "onboot": n != "game-server"} for i, n, t, c, m, mm, d, md in names]
        cpu = sum(g["cpu"] for g in guests) + 2
        ok = lambda days, size: {"ok": {"t": now - days * 86400, "size": size * GiB, "where": "backup-drive", "ok": True, "error": ""}, "last": {"t": now - days * 86400, "ok": True, "error": ""}}
        return {"t": now - 5, "error": None,
                "nodes": [{"name": "pve", "online": True, "cpu": cpu, "cores": 16, "cpus": 1, "mem": 21.4 * GiB, "maxmem": 64 * GiB, "root": 18 * GiB, "maxroot": 94 * GiB, "uptime": 86400 * 41, "load": cpu * 0.16, "pve": "9.3.1", "arc": 0, "updates": 4, "failed": []}],
                "guests": guests,
                "storages": [{"name": n, "node": "pve", "shared": False, "type": t, "active": True, "used": u * TB, "total": s * TB, "content": "", "pool": p} for n, t, u, s, p in
                             (("backup-drive", "dir", 1.1, 4, ""), ("local", "dir", 0.02, 0.1, ""), ("local-zfs", "zfspool", 0.21, 0.92, "rpool"), ("media", "zfspool", 9.9, 11.8, "media"))],
                "pools": [{"name": "media", "node": "pve", "health": "ONLINE", "size": 16 * TB, "used": 13.4 * TB, "errors": False, "bad": [], "scrub": {"when": "Sun Dec 13 04:12:09 2026", "errors": 0}},
                          {"name": "rpool", "node": "pve", "health": "ONLINE", "size": TB, "used": 0.24 * TB, "errors": False, "bad": [], "scrub": {"when": "Sun Dec 13 00:26:41 2026", "errors": 0}}],
                "disks": [{"node": "pve", "dev": "/dev/nvme0n1", "model": "Example NVMe 1TB", "size": TB, "type": "nvme", "health": "PASSED", "life": 94}, {"node": "pve", "dev": "/dev/nvme1n1", "model": "Example NVMe 1TB", "size": TB, "type": "nvme", "health": "PASSED", "life": 95}]
                + [{"node": "pve", "dev": "/dev/sd" + x, "model": "Example HDD 4TB", "size": 4 * TB, "type": "hdd", "health": "PASSED", "life": None} for x in "abcd"],
                "backups": {"100": ok(1.4, 5.2), "101": ok(1.4, 7.7), "102": ok(1.4, 0.6), "103": ok(1.4, 11), "104": ok(10.3, 9.4), "106": ok(1.4, 0.4), "107": ok(1.4, 0.7)},
                "net": {"down": 40 + 60 * w(5, 20), "up": 6 + 5 * w(6, 20)}, "nics": [],
                "sensors": {"pve": {"t": now, "temp": 46 + cpu / 3, "watts": 88 + cpu, "inlet": None, "exhaust": None, "fans": [1180, 1210, 960]}}}

    def history(self, node):
        r, now, out = random.Random(7), time.time() // 300 * 300, []
        busy = 0.0
        for i in range(288):
            t = now - (287 - i) * 300
            hour = (t / 3600) % 24
            busy = max(0, busy * 0.86 + r.random() * (9 if 0 < (hour - 1) % 24 < 5 else 3))
            cpu = 7 + busy
            out.append({"t": t, "cpu": round(cpu, 1), "mem": round(33 + busy / 9, 1), "in": round(8 + busy * 5, 1), "out": round(3 + busy * 1.4, 1), "down": round(max(1, busy * 7 - 6 + r.random() * 9), 1),
                        "up": round(4 + r.random() * 5, 1), "temp": round(44 + cpu / 3, 1), "watts": round(84 + cpu * 1.3, 1)})
        return out


NEW = [{"name": "Streamer TV", "icon": "https://cdn.jsdelivr.net/gh/NerdysMods/streamer-tv@main/app/static/icon.svg", "group": "Media", "desc": "Streamers as TV channels in Plex", "url": "http://192.0.2.27", "guest": "107", "in": "streamers", "type": "lxc"}]
TILES = [("Jellyfin", "jellyfin", "Movies and TV", "Media", "100"), ("Immich", "immich", "Photos and videos", "Media", "104"), ("Nextcloud", "nextcloud", "Files", "Files", "101"),
         ("Vaultwarden", "vaultwarden", "Password vault", "Files", "106"), ("Pi-hole", "pi-hole", "Ad blocking and DNS", "Network", "102"), ("Home Assistant", "home-assistant", "Smart home", "Network", "103"),
         ("Router", "openwrt", "Firewall and Wi-Fi", "Network", "")]


class DemoChecker:
    def start(self):
        pass

    def view(self, tiles):
        return [{**t, "status": "up"} for t in tiles]


def settings(d):
    d.update(title="Homelab", open_view=True, tiles=[{"id": "demo%d" % i, "name": n, "url": "http://192.0.2.%d" % (10 + i), "icon": ic, "desc": ds, "group": g, "check": "auto", "guest": gu}
                                                      for i, (n, ic, ds, g, gu) in enumerate(TILES)])
    d["pve"].update(url="https://192.0.2.1:8006", token="demo@pve!demo", secret="demo")
    d["cameras"] = [{"id": k, "name": v[0], "src": "rtsp://192.0.2.50/%s" % k} for k, v in SCENES.items()]
    d["wan"] = {"vmid": "103", "dev": "net0"}


SCENES = {"front": ("Front door", "scene-door.svg"), "drive": ("Driveway", "scene-drive.svg"), "yard": ("Back yard", "scene-yard.svg")}


class DemoEvents(Events):
    """Drawn pictures instead of real clips."""

    def __init__(self):
        super().__init__("/nowhere")
        r, t = random.Random(4), time.time() - 260
        for i in range(70):
            cam = r.choice(list(SCENES))
            kind = r.choice({"front": ["person", "person", "package"], "drive": ["vehicle", "person", "motion"], "yard": ["animal", "animal", "motion"]}[cam])
            self.all.append({"id": "demo%d" % i, "cam": cam, "t": round(t), "sec": 20, "types": [kind], "thumb": "/static/" + SCENES[cam][1] + "#" + kind, "clip": None})
            self.days.setdefault((cam, int(t // 86400)), {"seen": {}})["seen"][i] = self.all[-1]
            t -= r.randint(400, 7000)
