"""Settings and small state files, kept in the /data volume."""
import copy, json, os, secrets, threading

DATA = os.environ.get("DATA_DIR", "/data")
LOCK = threading.RLock()
DEFAULTS = {
    "title": "Homelab",
    "password": None,          # salted hash, set on the first visit
    "open_view": False,        # True: anyone on the network can look without signing in
    "pve": {"url": "", "token": "", "secret": "", "fingerprint": ""},
    "tiles": [],               # {id, name, url, icon, desc, group, check, guest}
    "cameras": [],             # {id, name, src}
    "skipped": {},             # vmid -> name of containers and VMs somebody doesn't want on the dashboard, so they aren't called new
    "guests": {},              # vmid -> {"off_ok": bool, "no_backup_ok": bool}
    "limits": {"storage": 80, "backup_days": 8, "temp": 80, "storages": {}},
    "wan": {"vmid": "", "dev": ""},
    "alerts": {"url": "", "token": ""},
    "sensor_key": "",
    # colors, layout and what to show. tabs: their order, if it was changed. order: section names from top to bottom, plus *cameras, *events and *server
    "look": {"bg": "#1e293b", "accent": "#338ced", "size": "m", "width": "normal", "stats": True, "desc": True, "strip": False, "events": True, "hide": [], "tabs": [], "order": []},
}


def path(name):
    return os.path.join(DATA, name)


def read_json(name, default):
    try:
        with open(path(name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(name, value):
    """Write to a temp file first, so a power cut can't leave half a file behind."""
    with LOCK:
        os.makedirs(DATA, exist_ok=True)
        tmp = path(name) + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path(name))


def _merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        out[k] = _merge(out[k], v) if isinstance(out.get(k), dict) and isinstance(v, dict) else v
    return out


class Config:
    def __init__(self):
        self.d = _merge(DEFAULTS, read_json("config.json", {}))
        if not self.d["sensor_key"]:
            self.d["sensor_key"] = secrets.token_urlsafe(24)
            self.save()

    def save(self):
        write_json("config.json", self.d)

    def get(self):
        with LOCK:
            return copy.deepcopy(self.d)

    def update(self, **sections):
        with LOCK:
            self.d.update(copy.deepcopy(sections))
            self.save()
