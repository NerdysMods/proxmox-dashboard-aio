"""Turns the numbers into a short list of plain-language problems. No network, so it is easy to test."""
import re


def days(s):
    n = int(s // 86400)
    return "%d day%s" % (n, "" if n == 1 else "s")


def find(snap, cfg, tiles, now, sensors_seen=()):
    out, lim, own = [], cfg["limits"], cfg["guests"]

    def add(level, tab, text, key=None):
        out.append({"level": level, "tab": tab, "text": text, "key": key or text})
    for t in tiles:
        if t["status"] == "down":
            add("bad", "home", t["name"] + " is down", "tile:" + t["id"])
    if not cfg["pve"]["secret"]:
        return out
    e = snap["error"]
    if e:
        add("bad", "server", e["text"], "pve:" + e["kind"])
    if not snap["t"] or (e and now - snap["t"] > 300):
        return out  # the rest would be old news
    many = len(snap["nodes"]) > 1
    for n in snap["nodes"]:
        who = n["name"] if many else "The server"
        if not n["online"]:
            add("bad", "server", n["name"] + " is offline", "node:" + n["name"])
            continue
        if n["maxmem"] and n["mem"] / n["maxmem"] > 0.95:
            add("warn", "server", who + "'s memory is almost full", "mem:" + n["name"])
        if n["maxroot"] and n["root"] / n["maxroot"] > 0.85:
            p = 100 * n["root"] / n["maxroot"]
            add("bad" if p >= 95 else "warn", "server", "%s's system disk is %.0f%% full" % (who, p), "root:" + n["name"])
        for s in n.get("failed") or []:
            add("warn", "server", "A Proxmox service failed on %s: %s" % (n["name"], s), "svc:%s:%s" % (n["name"], s))
        s = snap["sensors"].get(n["name"])
        if s:
            if s.get("temp") and s["temp"] >= lim["temp"]:
                add("bad" if s["temp"] >= lim["temp"] + 8 else "warn", "server", "%s's CPU is hot: %d\u00b0C" % (who, s["temp"]), "temp:" + n["name"])
            for i, f in enumerate(s.get("fans") or []):
                if not f:
                    add("bad", "server", "%s's fan %d isn't turning" % (who, i + 1), "fan:%s:%d" % (n["name"], i))
        elif n["name"] in sensors_seen:
            add("warn", "server", who + "'s temperature numbers stopped coming in", "sens:" + n["name"])
    up = {n["name"] for n in snap["nodes"] if n["online"]}
    any_backup = any(b.get("ok") or b.get("last") for b in snap["backups"].values())
    for g in snap["guests"]:
        o = own.get(g["id"], {})
        if g["node"] not in up:
            continue
        if g["onboot"] and g["status"] != "running" and not o.get("off_ok"):
            add("bad", "server", g["name"] + " is not running", "off:" + g["id"])
        if g["type"] == "lxc" and g["maxdisk"] and g["status"] == "running":
            p = 100 * g["disk"] / g["maxdisk"]
            if p >= 85:
                add("bad" if p >= 95 else "warn", "server", "%s's own disk is %.0f%% full" % (g["name"], p), "disk:" + g["id"])
        if o.get("no_backup_ok"):
            continue
        b = snap["backups"].get(g["id"]) or {}
        if b.get("last") and not b["last"]["ok"]:
            add("bad", "backups", "The last %s backup failed" % g["name"], "bfail:" + g["id"])
        elif b.get("ok"):
            if now - b["ok"]["t"] > lim["backup_days"] * 86400:
                add("warn", "backups", "No %s backup in %s" % (g["name"], days(now - b["ok"]["t"])), "bold:" + g["id"])
        elif any_backup:
            add("warn", "backups", g["name"] + " isn't being backed up", "bnone:" + g["id"])
    if snap["guests"] and not any_backup:
        add("warn", "backups", "No backups found yet", "bnone")
    seen = set()
    for s in snap["storages"]:
        label = s["name"] + (" on " + s["node"] if many and not s["shared"] else "")
        if not s["active"]:
            add("bad", "storage", label + " is offline", "stor:%s:%s" % (s["node"], s["name"]))
            continue
        same = (s["node"], s["pool"] or (s["used"], s["total"]))  # two names for the same disk should only warn once
        limit = lim["storages"].get(s["name"], lim["storage"])
        if s["total"] and same not in seen:
            p = 100 * s["used"] / s["total"]
            if p >= limit:
                seen.add(same)
                add("bad" if p >= max(95, limit + 3) else "warn", "storage", "%s is %.0f%% full" % (label, p), "full:%s:%s" % (s["node"], s["name"]))
    for p in snap["pools"]:
        label = "The %s drives" % p["name"] + (" on " + p["node"] if many else "")
        if p["health"] != "ONLINE":
            add("bad", "storage", "%s need attention (%s)" % (label, p["health"].lower()), "pool:%s:%s" % (p["node"], p["name"]))
        elif p["errors"] or p["bad"]:
            add("bad", "storage", label + " reported errors", "pool:%s:%s" % (p["node"], p["name"]))
    for d in snap["disks"]:
        label = "%s (%s%s)" % (d["model"] or "A drive", d["dev"].rsplit("/", 1)[-1], ", " + d["node"] if many else "")
        if re.search(r"FAIL", d["health"]):
            add("bad", "storage", label + " is failing its health check", "smart:%s:%s" % (d["node"], d["dev"]))
        elif d["life"] is not None and d["life"] <= 10:
            add("warn", "storage", "%s is nearly worn out (%d%% life left)" % (label, d["life"]), "wear:%s:%s" % (d["node"], d["dev"]))
    out.sort(key=lambda p: p["level"] != "bad")
    return out
