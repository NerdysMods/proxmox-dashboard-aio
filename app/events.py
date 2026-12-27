"""Camera events: reads the clips that Neolink.NET records. The folder is mounted read-only and nothing in it is ever changed.
Layout: <camera>/<YYYY-MM-DD>/detections/<id>/{event.json, thumb.jpg, clip.mp4}"""
import collections, datetime, io, json, os, re, threading, time
from urllib.parse import urlsplit

FOLDER = os.environ.get("RECORDINGS_DIR", "/recordings")
CAM, DAY, ID = r"[A-Za-z0-9_-]{1,64}", r"\d{4}-\d\d-\d\d", r"\d{6}-[A-Za-z0-9]{1,16}"
FILE = re.compile(r"/events/(%s)/(%s)/(%s)/(thumb\.jpg|small\.jpg|clip\.mp4)" % (CAM, DAY, ID))
TYPES = ("person", "vehicle", "animal", "package", "motion")


def read_event(folder, cam, day, eid):
    """One event, or None while it's still being recorded."""
    with open(os.path.join(folder, "event.json")) as f:
        e = json.load(f)
    if e.get("ongoing") or not (e.get("hasClip") or e.get("hasThumb")):
        return None
    start = datetime.datetime.fromisoformat(e["startUtc"])
    if start.tzinfo is None:
        start = start.replace(tzinfo=datetime.timezone.utc)
    kinds = [str(k).lower()[:20] for k in e.get("labels") or [] if k]
    base = "/events/%s/%s/%s/" % (cam, day, eid)
    return {"id": "%s~%s~%s" % (cam, day, eid), "cam": cam, "t": round(start.timestamp(), 1), "sec": e.get("clipSeconds"), "types": [k for k in kinds if k != "motion"] or ["motion"],
            "thumb": base + "small.jpg" if e.get("hasThumb") else None, "clip": base + "clip.mp4" if e.get("hasClip") else None}


class Events(threading.Thread):
    def __init__(self, folder=FOLDER):
        super().__init__(daemon=True)
        self.folder, self.days, self.all, self.ready = folder, {}, [], False
        self.lock, self.small, self.busy = threading.Lock(), collections.OrderedDict(), threading.Semaphore(2)

    def run(self):
        while True:
            try:
                self.scan()
            except Exception as e:
                print("events:", repr(e), flush=True)
            time.sleep(5 if self.all else 30)

    def names(self, *path):
        try:
            return os.listdir(os.path.join(self.folder, *path))
        except OSError:
            return []

    def scan(self):
        there, changed = set(), False
        for cam in self.names():
            if not re.fullmatch(CAM, cam):
                continue
            for day in self.names(cam):
                if not re.fullmatch(DAY, day):
                    continue
                key, folder = (cam, day), os.path.join(self.folder, cam, day, "detections")
                try:
                    stamp = os.stat(folder).st_mtime
                except OSError:
                    stamp = 0  # a day with recordings but no events
                there.add(key)
                old = self.days.get(key)
                if old and old["stamp"] == stamp and not old["waiting"]:
                    continue
                now = {"stamp": stamp, "seen": {}, "waiting": {}}
                for eid in self.names(cam, day, "detections") if stamp else []:
                    if not re.fullmatch(ID, eid):
                        continue
                    e = old and old["seen"].get(eid)
                    if not e:
                        try:
                            e = read_event(os.path.join(folder, eid), cam, day, eid)
                        except (OSError, ValueError, KeyError, TypeError, AttributeError):
                            e = None
                    if e:
                        now["seen"][eid] = e
                    else:  # still recording, so look again next time, but not forever
                        since = (old and old["waiting"].get(eid)) or time.time()
                        if time.time() - since < 1800:
                            now["waiting"][eid] = since
                changed = changed or not old or now["seen"].keys() != old["seen"].keys()
                self.days[key] = now
        for key in set(self.days) - there:
            del self.days[key]
            changed = True
        if changed:
            self.all = sorted((e for d in self.days.values() for e in d["seen"].values()), key=lambda e: -e["t"])
        self.ready = True

    def page(self, before=None, cam="", kind="", n=48):
        l = [e for e in self.all if (before is None or e["t"] < before) and (not cam or e["cam"] == cam) and (not kind or kind in e["types"])][:n + 1]
        return {"events": l[:n], "more": len(l) > n}

    def view(self, cams):
        """What every page needs: the newest few, and some numbers for each camera."""
        everything = self.all
        if not everything:
            return {"on": False}
        good = [e for e in everything[:300] if e["types"] != ["motion"]][:6]  # people, cars and animals first; plain motion only fills empty spots
        latest = sorted(good + [e for e in everything[:300] if e["types"] == ["motion"]][:6 - len(good)], key=lambda e: -e["t"])
        out, since = {}, time.time() - 86400
        for (cam, day), d in list(self.days.items()):
            c = out.setdefault(cam, {"name": named(cam, cams), "days": 0, "recent": []})
            c["days"] += 1
            c["recent"] += [int(e["t"]) for e in list(d["seen"].values()) if e["t"] > since]
        for e in everything:
            if e["cam"] in out and "last" not in out[e["cam"]]:
                out[e["cam"]]["last"] = int(e["t"])
        for c in cams:
            f = folder_of(c, out)
            if f:
                out[f]["id"] = c["id"]
        return {"on": True, "count": len(everything), "newest": everything[0]["id"], "latest": latest, "cams": out,
                "types": [t for t in TYPES if any(t in e["types"] for e in everything)]}

    def file(self, path):
        """(kind, path on disk) for an address the page was given, or None."""
        m = FILE.fullmatch(path)
        if not m:
            return None
        cam, day, eid, name = m.groups()
        p = os.path.join(self.folder, cam, day, "detections", eid, "thumb.jpg" if name == "small.jpg" else name)
        return (name, p) if os.path.isfile(p) else None

    def shrink(self, path):
        """Cameras save huge pictures, so make a small one and remember it."""
        with self.lock:
            if path in self.small:
                self.small.move_to_end(path)
                return self.small[path]
        try:
            from PIL import Image
        except ImportError:
            return None
        with self.busy, Image.open(path) as im:
            im.draft("RGB", (640, 640))
            im = im.convert("RGB")
            im.thumbnail((640, 640))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=78)
        with self.lock:
            self.small[path] = b.getvalue()
            while len(self.small) > 600:
                self.small.popitem(last=False)
        return b.getvalue()


def folder_of(cam, folders):
    """Which recordings folder belongs to this dashboard camera? Neolink's stream address has the same name in it."""
    parts = urlsplit(cam["src"]).path.split("/")
    return next((f for f in folders if f in parts), None)


def named(folder, cams):
    return next((c["name"] for c in cams if folder_of(c, [folder])), folder)


def send(handler, path, ctype):
    """Send a file, or the part of it the browser asked for, which is how video seeking works."""
    size = os.path.getsize(path)
    start, end, status = 0, size - 1, 200
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", handler.headers.get("Range", ""))
    if m and (m[1] or m[2]):
        start, end = (int(m[1]), min(int(m[2] or size - 1), size - 1)) if m[1] else (max(0, size - int(m[2])), size - 1)
        status = 206
        if start > end:
            handler.send_response(416)
            handler.send_header("Content-Range", "bytes */%d" % size)
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
    handler.send_response(status)
    for k, v in (("Content-Type", ctype), ("Content-Length", str(end - start + 1)), ("Accept-Ranges", "bytes"), ("Cache-Control", "private, max-age=86400"), ("X-Content-Type-Options", "nosniff")):
        handler.send_header(k, v)
    if status == 206:
        handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
    handler.end_headers()
    if handler.command == "HEAD":
        return
    left = end - start + 1
    try:
        with open(path, "rb") as f:
            f.seek(start)
            while left > 0:
                b = f.read(min(262144, left))
                if not b:
                    break
                handler.wfile.write(b)
                left -= len(b)
    except OSError:  # the browser closed the clip or paused it for a long time; it asks again by itself
        pass
    if left:
        handler.close_connection = True
