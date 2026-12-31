"""Cameras: hands the stream addresses to go2rtc (it only runs inside this project's private Docker network)
and passes its player through to signed-in browsers."""
import http.client, json, os, re, select, socket, threading, time
from urllib.parse import parse_qs, quote

GO2RTC = os.environ.get("GO2RTC", "go2rtc:1984")
PLAYER = {"stream.html": "text/html; charset=utf-8", "video-stream.js": "text/javascript", "video-rtc.js": "text/javascript"}


def call(method, path):
    c = http.client.HTTPConnection(GO2RTC, timeout=8)
    try:
        c.request(method, path)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


def hide(src):
    return re.sub(r"(://[^:/@\s]*:)[^@\s]*@", r"\1***@", src)


class Sync(threading.Thread):
    """go2rtc forgets its cameras when it restarts, so check once in a while and add what's missing."""

    def __init__(self, config):
        super().__init__(daemon=True)
        self.config, self.wake, self.error, self.sent = config, threading.Event(), "", {}

    def run(self):
        while True:
            self.wake.clear()
            cams = {c["id"]: c["src"] for c in self.config.get()["cameras"]}
            if cams or self.sent:
                try:
                    there = json.loads(call("GET", "/api/streams")[1] or b"{}") or {}
                    for k in [k for k in there if k not in cams or self.sent.get(k) != cams[k]]:
                        call("DELETE", "/api/streams?src=" + quote(k, safe=""))
                        there.pop(k)
                    for k, src in cams.items():
                        if k not in there:
                            call("PUT", "/api/streams?name=%s&src=%s" % (quote(k, safe=""), quote(src, safe="")))
                    self.sent, self.error = dict(cams), ""
                except Exception as e:
                    self.error = "The camera player (go2rtc) isn't answering (%s)" % type(e).__name__
            self.wake.wait(30)


def player_file(name):
    status, body = call("GET", "/" + name)
    return status, body, PLAYER[name]


def tunnel(handler, query, cams, allowed=lambda: True):
    """Join the browser's live-video socket to go2rtc. Only cameras from the settings can be asked for,
    and the video stops within half a minute of signing out."""
    cam = (parse_qs(query).get("src") or [""])[0]
    if cam not in {c["id"] for c in cams} or handler.headers.get("Upgrade", "").lower() != "websocket":
        handler.send_error(404)
        return
    host, _, port = GO2RTC.partition(":")
    try:
        up = socket.create_connection((host, int(port or 1984)), 8)
    except OSError:
        handler.send_error(502)
        return
    keep = ("Upgrade", "Connection", "Sec-WebSocket-Key", "Sec-WebSocket-Version", "Sec-WebSocket-Extensions", "Sec-WebSocket-Protocol")
    head = ["GET /api/ws?src=%s HTTP/1.1" % quote(cam, safe=""), "Host: " + GO2RTC]
    head += ["%s: %s" % (k, handler.headers[k]) for k in keep if handler.headers.get(k)]
    up.sendall(("\r\n".join(head) + "\r\n\r\n").encode())
    down = handler.connection
    handler.close_connection = True
    down.settimeout(None)
    up.settimeout(None)
    try:
        check = time.time() + 30
        while True:
            ready, _, _ = select.select([down, up], [], [], 90)
            if not ready:
                break
            if time.time() > check:
                if not allowed():
                    break
                check = time.time() + 30
            for s in ready:
                data = s.recv(65536)
                if not data:
                    return
                (up if s is down else down).sendall(data)
    except OSError:
        pass
    finally:
        up.close()
