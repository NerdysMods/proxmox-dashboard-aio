"""One password for the dashboard, remembered per browser with a random session cookie."""
import hashlib, hmac, secrets, threading, time
from . import store

ROUNDS = 600_000
KEEP = 90 * 86400


def make_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ROUNDS).hex()
    return {"salt": salt, "hash": h}


def check_hash(password, saved):
    return bool(saved) and hmac.compare_digest(make_hash(password, saved["salt"])["hash"], saved["hash"])


class Sessions:
    def __init__(self):
        self.lock = threading.Lock()
        self.s = {k: v for k, v in store.read_json("sessions.json", {}).items() if v > time.time()}
        self.fails = {}

    @staticmethod
    def _key(token):
        return hashlib.sha256(token.encode()).hexdigest()  # only a fingerprint of the cookie is stored

    def new(self):
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.s = {k: v for k, v in self.s.items() if v > time.time()}
            self.s[self._key(token)] = time.time() + KEEP
            store.write_json("sessions.json", self.s)
        return token

    def ok(self, token):
        return bool(token) and self.s.get(self._key(token), 0) > time.time()

    def drop(self, token=None):
        with self.lock:
            if token is None:
                self.s = {}
            else:
                self.s.pop(self._key(token), None)
            store.write_json("sessions.json", self.s)

    def locked(self, ip):
        """Ten wrong passwords from one address means a five minute wait."""
        with self.lock:
            now = time.time()
            self.fails = {k: [t for t in v if now - t < 300] for k, v in self.fails.items()}
            return len(self.fails.get(ip, [])) >= 10

    def failed(self, ip):
        with self.lock:
            self.fails.setdefault(ip, []).append(time.time())
