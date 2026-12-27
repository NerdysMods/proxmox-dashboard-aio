"""Reads Proxmox every 30 seconds (slower things every 10 minutes) and keeps the newest picture in memory."""
import datetime, re, threading, time
from urllib.parse import quote
from . import store
from .pve import Pve, PveError

FAST, SLOW = 30, 600


def num(v, d=0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def parse_backup_log(lines, start):
    """One backup job can hold many guests. Returns {vmid: {ok, t, size, where, error}}.
    Times in the log are in the server's own time zone, so only the differences are used."""
    out, cur, first = {}, None, None
    for text in lines:
        m = re.search(r"Starting Backup of VM (\d+)", text)
        if m:
            cur = out.setdefault(m.group(1), {"ok": False, "t": start, "size": 0, "where": "", "error": ""})
            continue
        m = re.search(r"Backup started at (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", text)
        if m and cur is not None:
            t = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
            first = first or t
            cur["t"] = start + max(0, (t - first).total_seconds())
            continue
        m = re.search(r"archive file size: ([\d.]+)\s*([KMGT]?)i?B", text)
        if m and cur is not None:
            cur["size"] = int(float(m.group(1)) * 1024 ** " KMGT".index(m.group(2) or " "))
            continue
        m = re.search(r"creating (?:vzdump|Proxmox Backup Server) archive '([^']+)'", text)
        if m and cur is not None:
            d = re.match(r"/mnt/pve/([^/]+)/", m.group(1))
            cur["where"] = d.group(1) if d else "Proxmox Backup Server" if "Backup Server" in text else ""
            continue
        m = re.search(r"Finished Backup of VM (\d+)", text)
        if m and m.group(1) in out:
            out[m.group(1)]["ok"] = True
            continue
        m = re.search(r"ERROR: Backup of VM (\d+) failed - (.*)", text)
        if m:
            out.setdefault(m.group(1), {"ok": False, "t": start, "size": 0, "where": "", "error": ""}).update(ok=False, error=m.group(2)[:200])
    return out


def pool_details(d):
    """Flatten the ZFS tree and list every part that isn't perfect."""
    bad = []

    def walk(n):
        if n.get("state") and (n["state"] not in ("ONLINE", "AVAIL") or any(num(n.get(k)) for k in ("read", "write", "cksum"))):
            bad.append(str(n.get("name", "")).rsplit("/", 1)[-1])
        for c in n.get("children") or []:
            walk(c)
    walk(d)
    scan = d.get("scan") or ""
    m = re.search(r"scrub repaired \S+ in .* with (\d+) errors on (.*)", scan)
    return {"errors": "No known data errors" not in (d.get("errors") or "No known data errors"), "bad": bad,
            "scrub": {"when": m.group(2).strip(), "errors": int(m.group(1))} if m else None}


class Collector(threading.Thread):
    def __init__(self, config):
        super().__init__(daemon=True)
        self.config = config
        self.snap = {"t": 0, "error": None, "nodes": [], "guests": [], "storages": [], "pools": [], "disks": [], "backups": {},
                     "net": None, "nics": [], "sensors": {}}
        self.wake = threading.Event()
        self.slow, self.slow_t = {}, 0
        self.logs, self.last_net = {}, None
        self.sensors = {}       # node -> latest temperatures sent by extras/sensors.py
        self.own = store.read_json("history.json", {"rows": []})  # what Proxmox doesn't keep: internet speed, temperature, power
        self.buf = {}
        self.rrd = {}
        self.pve = None

    def reset(self):
        """Settings changed: forget everything and read again right away."""
        self.pve, self.slow, self.slow_t, self.logs, self.last_net, self.rrd = None, {}, 0, {}, None, {}
        self.snap = {**self.snap, "t": 0, "error": None, "nodes": [], "guests": [], "storages": [], "pools": [], "disks": [], "backups": {}, "net": None, "nics": []}
        self.wake.set()

    def run(self):
        while True:
            self.wake.clear()
            cfg = self.config.get()
            if cfg["pve"]["secret"]:
                try:
                    self.snap = self.read(cfg)
                except PveError as e:
                    self.snap = {**self.snap, "error": {"kind": e.kind, "text": e.text}}
                except Exception as e:  # one odd answer must never stop the dashboard
                    print("collector:", repr(e), flush=True)
                    self.snap = {**self.snap, "error": {"kind": "bug", "text": "Something unexpected in Proxmox's answer (%s)" % type(e).__name__}}
            self.wake.wait(FAST)

    def client(self, cfg):
        if self.pve is None:
            p = cfg["pve"]
            self.pve = Pve(p["url"], p["token"], p["secret"], p["fingerprint"])
        return self.pve

    def read(self, cfg):
        pve, now = self.client(cfg), time.time()
        res = pve.get("/cluster/resources") or []
        online = {}
        nodes = []
        for r in sorted((r for r in res if r.get("type") == "node"), key=lambda r: r["node"]):
            n = {"name": r["node"], "online": r.get("status") == "online", "cpu": 100 * num(r.get("cpu")), "cores": int(num(r.get("maxcpu"))),
                 "mem": num(r.get("mem")), "maxmem": num(r.get("maxmem")), "root": num(r.get("disk")), "maxroot": num(r.get("maxdisk")),
                 "uptime": num(r.get("uptime")), "load": None, "pve": "", "arc": 0}
            if n["online"]:
                online[r["node"]] = n
                try:
                    s = pve.get("/nodes/%s/status" % quote(r["node"]))
                    n["load"] = num((s.get("loadavg") or [0])[0])
                    n["pve"] = (re.search(r"pve-manager/([\d.]+)", s.get("pveversion", "")) or ["", ""])[1]
                    n["cpus"] = int(num((s.get("cpuinfo") or {}).get("sockets"), 1))
                except PveError as e:
                    if e.kind not in ("denied", "api"):
                        raise
            nodes.append(n)
        if now - self.slow_t > SLOW:
            self.slow, self.slow_t = self.read_slow(pve, list(online), res), now
        total = {n["name"]: n["cores"] or 1 for n in nodes}
        guests = []
        for r in res:
            if r.get("type") not in ("lxc", "qemu") or r.get("template"):
                continue
            vmid = str(r["vmid"])
            guests.append({"id": vmid, "name": r.get("name") or vmid, "type": r["type"], "node": r.get("node", ""), "status": r.get("status", "unknown"),
                           "cpu": 100 * num(r.get("cpu")) * num(r.get("maxcpu")) / total.get(r.get("node"), 1),
                           "mem": num(r.get("mem")), "maxmem": num(r.get("maxmem")),
                           "disk": num(r.get("disk")), "maxdisk": num(r.get("maxdisk")), "uptime": num(r.get("uptime")),
                           "onboot": bool(self.slow["onboot"].get(vmid))})
        guests.sort(key=lambda g: int(g["id"]))
        for n in nodes:
            n["updates"], n["failed"] = self.slow["updates"].get(n["name"]), self.slow["failed"].get(n["name"], [])
        storages, seen = [], set()
        for node in online:
            for s in pve.get("/nodes/%s/storage" % quote(node)) or []:
                if not s.get("enabled", 1) or (s.get("shared") and s["storage"] in seen):
                    continue
                seen.add(s["storage"])
                storages.append({"name": s["storage"], "node": node, "shared": bool(s.get("shared")), "type": s.get("type", ""), "active": bool(s.get("active")),
                                 "used": num(s.get("used")), "total": num(s.get("total")), "content": s.get("content", ""), "pool": self.slow["storepool"].get(s["storage"], "")})
        storages.sort(key=lambda s: (s["node"], s["name"]))
        net, nics = self.read_net(pve, cfg["wan"], guests)
        sens = {k: v for k, v in self.sensors.items() if now - v["t"] < 300}
        self.remember(now, net, sens)
        return {"t": round(now), "error": None, "nodes": nodes, "guests": guests, "storages": storages, "pools": self.slow["pools"], "disks": self.slow["disks"],
                "backups": self.slow["backups"], "net": net, "nics": nics, "sensors": sens}

    def read_net(self, pve, wan, guests):
        """Internet speed, if the settings say which virtual machine is the router."""
        nics, net = [], None
        g = next((g for g in guests if g["id"] == str(wan.get("vmid"))), None)
        if not g or not wan.get("dev"):
            self.last_net = None
            return None, nics
        rows = [r for r in pve.get("/nodes/%s/netstat" % quote(g["node"])) or [] if str(r.get("vmid")) == g["id"]]
        now = time.time()
        nics = sorted(r["dev"] for r in rows)
        r = next((r for r in rows if r["dev"] == wan["dev"]), None)
        if r:
            cur = (now, num(r["in"]), num(r["out"]))
            p = self.last_net
            if p and 0 < now - p[0] < 300 and cur[1] >= p[1] and cur[2] >= p[2]:
                net = {"down": (cur[1] - p[1]) * 8 / (now - p[0]) / 1e6, "up": (cur[2] - p[2]) * 8 / (now - p[0]) / 1e6}
            self.last_net = cur
        return net, nics

    def read_slow(self, pve, online, res):
        out = {"onboot": {}, "updates": {}, "failed": {}, "pools": [], "disks": [], "backups": {}, "storepool": {}}

        def ask(path, default=None):
            try:
                return pve.get(path)
            except PveError as e:
                if e.kind in ("denied", "api"):
                    return default
                raise
        for s in ask("/storage", []) or []:
            if s.get("pool"):
                out["storepool"][s["storage"]] = s["pool"].split("/")[0]
        for r in res:
            if r.get("type") in ("lxc", "qemu") and not r.get("template") and r.get("node") in online:
                c = ask("/nodes/%s/%s/%s/config" % (quote(r["node"]), r["type"], r["vmid"]), {}) or {}
                out["onboot"][str(r["vmid"])] = num(c.get("onboot")) == 1
        for node in online:
            n = "/nodes/%s" % quote(node)
            up = ask(n + "/apt/update")
            out["updates"][node] = None if up is None else len(up)
            out["failed"][node] = [s.get("name") for s in ask(n + "/services", []) or [] if s.get("active-state") == "failed" or s.get("state") == "failed"]
            for z in ask(n + "/disks/zfs", []) or []:
                out["pools"].append({"name": z["name"], "node": node, "health": z.get("health", "?"), "size": num(z.get("size")), "used": num(z.get("alloc")),
                                     **pool_details(ask(n + "/disks/zfs/" + quote(z["name"]), {}) or {})})
            for d in ask(n + "/disks/list", []) or []:
                wear = d.get("wearout")
                out["disks"].append({"node": node, "dev": d.get("devpath", ""), "model": " ".join(x for x in (d.get("vendor"), d.get("model")) if x and x != "unknown").strip(),
                                     "size": num(d.get("size")), "type": d.get("type", ""), "health": str(d.get("health") or "UNKNOWN").upper(),
                                     "life": int(wear) if isinstance(wear, (int, float)) or str(wear).isdigit() else None})
            self.read_backups(ask, n, out["backups"])
        return out

    def read_backups(self, ask, n, backups):
        """A read-only key can't list backup files, so the results come from Proxmox's own backup logs."""
        tasks, read = ask(n + "/tasks?typefilter=vzdump&limit=300", []) or [], 0
        for t in sorted(tasks, key=lambda t: -num(t.get("starttime"))):
            u = t["upid"]
            if u not in self.logs:
                if read >= 150:
                    break
                read += 1
                lines, start = [], 0
                while start < 60000:
                    part = ask("%s/tasks/%s/log?start=%d&limit=5000" % (n, quote(u, safe=""), start), []) or []
                    lines += [x.get("t", "") for x in part]
                    if len(part) < 5000:
                        break
                    start += 5000
                parsed = parse_backup_log(lines, num(t.get("starttime")))
                if not t.get("endtime"):
                    continue
                self.logs[u] = parsed
            for vmid, b in self.logs[u].items():
                e = backups.setdefault(vmid, {"ok": None, "last": None})
                if e["last"] is None or b["t"] > e["last"]["t"]:
                    e["last"] = b
                if b["ok"] and (e["ok"] is None or b["t"] > e["ok"]["t"]):
                    e["ok"] = b

    # ---- history ----
    def remember(self, now, net, sens):
        slot = int(now // 300 * 300)
        if self.buf.get("slot", slot) != slot and self.buf.get("v"):
            row = {k: round(sum(v) / len(v), 2) for k, v in self.buf["v"].items()}
            self.own["rows"] = [r for r in self.own["rows"] if r["t"] > now - 86700] + [{"t": self.buf["slot"], **row}]
            store.write_json("history.json", self.own)
            self.buf = {}
        self.buf.setdefault("slot", slot)
        v = self.buf.setdefault("v", {})
        for k, x in (net or {}).items():
            v.setdefault(k, []).append(x)
        for node, s in sens.items():
            for k in ("temp", "watts"):
                if s.get(k) is not None:
                    v.setdefault(k + ":" + node, []).append(s[k])

    def history(self, node):
        """24 hours of CPU, memory and network from Proxmox itself, as 5-minute averages, plus our own extras."""
        cached = self.rrd.get(node)
        if not cached or time.time() - cached[0] > 120:
            if self.pve is None or node not in [n["name"] for n in self.snap["nodes"]]:
                return []
            pve = Pve.__new__(Pve)  # own connection, because this runs in a web request
            pve.__dict__.update(self.pve.__dict__, local=threading.local())
            slots = {}
            try:
                for r in pve.get("/nodes/%s/rrddata?timeframe=day&cf=AVERAGE" % quote(node)) or []:
                    s = slots.setdefault(int(r["time"] // 300 * 300), {})
                    if r.get("cpu") is not None:
                        s.setdefault("cpu", []).append(100 * num(r["cpu"]))
                    if r.get("memtotal"):
                        s.setdefault("mem", []).append(100 * num(r.get("memused")) / num(r["memtotal"], 1))
                    for a, b in (("netin", "in"), ("netout", "out")):
                        if r.get(a) is not None:
                            s.setdefault(b, []).append(num(r[a]) * 8 / 1e6)
            finally:
                pve.close()
            cached = self.rrd[node] = (time.time(), {t: {k: round(sum(v) / len(v), 2) for k, v in s.items()} for t, s in slots.items()})
        rows = {t: dict(v) for t, v in cached[1].items()}
        for r in self.own["rows"]:
            if r["t"] > time.time() - 86700:
                x = rows.setdefault(r["t"], {})
                for k, v in r.items():
                    if k in ("down", "up"):
                        x[k] = v
                    elif k.endswith(":" + node):
                        x[k.split(":")[0]] = v
        return [{"t": t, **v} for t, v in sorted(rows.items()) if v]
