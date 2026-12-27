"""Small read-only client for the Proxmox VE API. It only ever sends GET requests."""
import hashlib, http.client, json, re, socket, ssl, threading
from urllib.parse import urlsplit


class PveError(Exception):
    def __init__(self, kind, text):
        super().__init__(text)
        self.kind, self.text = kind, text


def split_url(url):
    url = (url or "").strip()
    if not url:
        raise PveError("address", "Type your Proxmox address first, like 192.168.1.10")
    if "://" not in url:
        url = "https://" + url
    u = urlsplit(url)
    try:
        port = u.port
    except ValueError:
        port = -1
    if u.scheme != "https" or not u.hostname or port == -1:
        raise PveError("address", "That address doesn't look right. Try something like https://192.168.1.10:8006")
    host = u.hostname
    return host, port or 8006


def clean_url(url):
    host, port = split_url(url)
    return "https://%s:%d" % ("[%s]" % host if ":" in host else host, port)


def read_cert(url, timeout=8):
    """Is the certificate one that everybody trusts? If not (normal for Proxmox), return its fingerprint to pin."""
    host, port = split_url(url)
    try:
        with socket.create_connection((host, port), timeout) as s, ssl.create_default_context().wrap_socket(s, server_hostname=host):
            return {"trusted": True, "fingerprint": ""}
    except ssl.SSLError:
        pass
    except OSError as e:
        raise PveError("offline", "Can't reach %s on port %d (%s). If yours uses another port, add it at the end, like :443" % (host, port, e.strerror or "no answer"))
    try:
        with socket.create_connection((host, port), timeout) as s, _loose().wrap_socket(s, server_hostname=host) as t:
            return {"trusted": False, "fingerprint": hashlib.sha256(t.getpeercert(True)).hexdigest()}
    except OSError:
        raise PveError("offline", "%s answered, but not like a Proxmox server does" % host)


def _loose():
    c = ssl.create_default_context()
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    return c


class Pve:
    def __init__(self, url, token, secret, fingerprint=""):
        self.host, self.port = split_url(url)
        self.auth = "PVEAPIToken=%s=%s" % (token, secret)
        self.fp = fingerprint
        self.local = threading.local()

    def _connect(self, timeout):
        c = http.client.HTTPSConnection(self.host, self.port, timeout=timeout, context=_loose() if self.fp else ssl.create_default_context())
        try:
            c.connect()
        except ssl.SSLCertVerificationError:
            raise PveError("cert", "Proxmox's certificate isn't trusted. Connect again in Settings")
        except OSError as e:
            raise PveError("offline", "Can't reach Proxmox at %s:%d (%s)" % (self.host, self.port, e.strerror or "no answer"))
        # with a self-signed certificate, only the exact one seen during setup is accepted, checked before the key is sent
        if self.fp and hashlib.sha256(c.sock.getpeercert(True)).hexdigest() != self.fp:
            c.close()
            raise PveError("cert", "Proxmox's certificate changed. If you renewed it, connect again in Settings")
        return c

    def get(self, path, timeout=20):
        for attempt in (0, 1):
            c = getattr(self.local, "c", None)
            fresh = c is None
            if fresh:
                c = self.local.c = self._connect(timeout)
            try:
                c.request("GET", "/api2/json" + path, headers={"Authorization": self.auth, "Accept": "application/json"})
                r = c.getresponse()
                body = r.read()
                break
            except (http.client.HTTPException, OSError) as e:
                self.close()
                if fresh or attempt:
                    raise PveError("offline", "Proxmox stopped answering (%s)" % type(e).__name__)
        if r.status == 401:
            raise PveError("auth", "Proxmox didn't accept the key. Check the token name and secret")
        if r.status == 403:
            raise PveError("denied", "The key isn't allowed to read %s" % path.split("?")[0])
        if r.status != 200:
            raise PveError("api", "Proxmox answered %d for %s" % (r.status, path.split("?")[0]))
        try:
            return json.loads(body).get("data")
        except ValueError:
            raise PveError("api", "That address answered, but it isn't a Proxmox server")

    def close(self):
        c = getattr(self.local, "c", None)
        self.local.c = None
        if c:
            c.close()


AUDIT = re.compile(r"\.(Audit|GuestAgent\.Audit)$")


def try_key(url, token, secret, fingerprint):
    """Test a connection for the setup page: does it work, is it read-only, and can it see everything?"""
    if not re.fullmatch(r"[^\s@!=]+@[^\s@!=]+![^\s@!=]+", token or ""):
        raise PveError("auth", "The token name should look like dashboard@pve!dash")
    p = Pve(url, token, secret, fingerprint)
    try:
        version = p.get("/version", 10)["version"]
        perms = p.get("/access/permissions", 10) or {}
        nodes = p.get("/nodes", 10) or []
    finally:
        p.close()
    root = set(perms.get("/", {}))
    return {"version": version, "nodes": [n["node"] for n in nodes],
            "extra": sorted({x for v in perms.values() for x in v if not AUDIT.search(x)}),
            "missing": sorted({"Sys.Audit", "VM.Audit", "Datastore.Audit"} - root)}
