"""A pretend Proxmox server with the same answers as a real one (9.3), for the tests. All names and numbers are made up."""
import json, os, re, ssl, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

TOKEN, SECRET = "dashboard@pve!dash", "11111111-2222-3333-4444-555555555555"
NOW = int(time.time())
GiB = 1024 ** 3


def log(parts):
    out, n = [], 1
    for line in parts:
        out.append({"n": n, "t": line})
        n += 1
    return out


def guest(vmid, name, kind="lxc", status="running", node="pve1", **k):
    return {"type": kind, "vmid": vmid, "name": name, "status": status, "node": node, "cpu": k.get("cpu", 0.1), "maxcpu": 4, "mem": GiB, "maxmem": 4 * GiB,
            "disk": k.get("disk", 2 * GiB) if kind == "lxc" else 0, "maxdisk": 10 * GiB, "uptime": 90000 if status == "running" else 0, "template": k.get("template", 0)}


class State:
    """Tests change these to act out a problem."""

    def __init__(self, ip="192.0.2.10"):
        self.perms = {"/": {"Sys.Audit": 1, "VM.Audit": 1, "Datastore.Audit": 1, "VM.GuestAgent.Audit": 1}}
        self.guests = [guest(100, "media", cpu=0.5), guest(101, "photos"), guest(102, "smart-home", "qemu"), guest(103, "old-box", status="stopped"), guest(900, "tmpl", template=1)]
        self.onboot = {100: 1, 101: 1, 102: 1}
        self.ip, self.pool, self.disk, self.store, self.seen = ip, "ONLINE", "PASSED", 500, []
        self.gateway = "192.0.2.1"
        t = NOW - 86400
        self.tasks = [
            {"upid": "UPID:pve1:1:2:3:vzdump::root@pam:", "id": "", "starttime": t, "endtime": t + 900, "status": "job errors", "type": "vzdump"},
            {"upid": "UPID:pve1:1:2:4:vzdump:102:root@pam:", "id": "102", "starttime": t - 86400 * 20, "endtime": t - 86400 * 20 + 9, "status": "OK", "type": "vzdump"},
            {"upid": "UPID:pve1:9:9:9:vzdump:100:root@pam:", "id": "100", "starttime": NOW - 5, "type": "vzdump"}]
        self.logs = {
            "UPID:pve1:1:2:3:vzdump::root@pam:": log(["INFO: starting new backup job: vzdump --all 1", "INFO: Starting Backup of VM 100 (lxc)", "INFO: Backup started at 2026-12-20 03:00:00",
                "INFO: creating vzdump archive '/mnt/pve/bigdrive/dump/vzdump-lxc-100-2026_12_20-03_00_00.tar.zst'", "INFO: archive file size: 1.50GB", "INFO: Finished Backup of VM 100 (00:10:00)",
                "INFO: Starting Backup of VM 101 (lxc)", "INFO: Backup started at 2026-12-20 03:10:00", "INFO: creating vzdump archive '/mnt/pve/bigdrive/dump/x.tar.zst'",
                "ERROR: Backup of VM 101 failed - command 'zstd' failed: No space left on device", "TASK ERROR: job errors"]),
            "UPID:pve1:1:2:4:vzdump:102:root@pam:": log(["INFO: Starting Backup of VM 102 (qemu)", "INFO: Backup started at 2026-11-30 03:00:00", "INFO: creating Proxmox Backup Server archive 'vm/102/2026-11-30T09:00:00Z'",
                "INFO: Finished Backup of VM 102 (00:01:00)"]),
            "UPID:pve1:9:9:9:vzdump:100:root@pam:": log(["INFO: Starting Backup of VM 100 (lxc)"])}

    def answer(self, p):
        n = "/nodes/pve1"
        if p == "/version":
            return {"version": "9.3.1", "release": "9.3"}
        if p == "/access/permissions":
            return self.perms
        if p == "/nodes":
            return [{"node": "pve1", "status": "online"}]
        if p == "/cluster/resources":
            return self.guests + [{"type": "node", "node": "pve1", "status": "online", "cpu": 0.25, "maxcpu": 8, "mem": 8 * GiB, "maxmem": 32 * GiB, "disk": 20 * GiB, "maxdisk": 100 * GiB, "uptime": 500000},
                                  {"type": "storage", "storage": "local", "node": "pve1"}, {"type": "network", "status": "ok"}]
        if p == "/storage":
            return [{"storage": "local", "type": "dir"}, {"storage": "tank-vm", "type": "zfspool", "pool": "tank/data"}]
        if p == n + "/status":
            return {"loadavg": ["1.20", "1.00", "0.90"], "pveversion": "pve-manager/9.3.1/abc", "cpuinfo": {"sockets": 1}}
        if p == n + "/storage":
            return [{"storage": "local", "type": "dir", "active": 1, "enabled": 1, "used": 10, "total": 100}, {"storage": "bigdrive", "type": "dir", "active": 1, "enabled": 1, "used": self.store, "total": 1000},
                    {"storage": "bigdrive-too", "type": "dir", "active": 1, "enabled": 1, "used": self.store, "total": 1000}, {"storage": "tank-vm", "type": "zfspool", "active": 1, "enabled": 1, "used": 3, "total": 9},
                    {"storage": "unused", "type": "nfs", "active": 0, "enabled": 0}]
        if p == n + "/disks/zfs":
            return [{"name": "tank", "health": self.pool, "size": 1000, "alloc": 300}]
        if p == n + "/disks/zfs/tank":
            return {"name": "tank", "state": self.pool, "errors": "No known data errors", "scan": "scrub repaired 0B in 00:09:28 with 0 errors on Sun Dec 13 00:33:44 2026",
                    "children": [{"name": "mirror-0", "state": self.pool, "children": [{"name": "/dev/disk/by-id/disk-A", "state": "ONLINE", "read": 0, "write": 0, "cksum": 0},
                                                                                       {"name": "/dev/disk/by-id/disk-B", "state": "ONLINE" if self.pool == "ONLINE" else "FAULTED", "read": 0, "write": 0, "cksum": 0}]}]}
        if p == n + "/disks/list":
            return [{"devpath": "/dev/sda", "vendor": "ACME", "model": "HDD1", "size": 4 * 10 ** 12, "type": "hdd", "health": self.disk, "wearout": "N/A"},
                    {"devpath": "/dev/nvme0n1", "vendor": "unknown", "model": "FAST1", "size": 10 ** 12, "type": "nvme", "health": "PASSED", "wearout": 97}]
        if p == n + "/services":
            return [{"name": "pveproxy", "state": "running", "active-state": "active"}]
        if p == n + "/apt/update":
            return [{"Package": "a"}, {"Package": "b"}]
        if p == n + "/tasks":
            return self.tasks
        if p == n + "/netstat":
            k = int((time.time() - NOW) * 1000)
            return [{"vmid": "102", "dev": "net0", "in": "5", "out": "5"}, {"vmid": "102", "dev": "net1", "in": str(10 ** 9 + k * 12500), "out": str(10 ** 8 + k * 1250)}]
        if p == n + "/rrddata":
            return [{"time": NOW - 86400 + i * 60, "cpu": 0.1 + 0.05 * (i % 7), "maxcpu": 8, "memused": 8 * GiB, "memtotal": 32 * GiB, "netin": 125000, "netout": 12500} for i in range(1440)]
        m = re.fullmatch(n + r"/tasks/(.+)/log", p)
        if m:
            return self.logs.get(unquote(m.group(1)), [])
        m = re.fullmatch(n + r"/(lxc|qemu)/(\d+)/config", p)
        if m:
            return {"onboot": self.onboot.get(int(m.group(2)), 0)}
        if p == n + "/network":
            return [{"iface": "eno1", "type": "eth"}, {"iface": "vmbr0", "type": "bridge", "address": self.ip, "gateway": self.gateway}]
        if re.fullmatch(n + r"/lxc/\d+/interfaces", p):
            return [{"name": "lo", "ip-addresses": [{"ip-address-type": "inet", "ip-address": "127.0.0.1"}]}] + ([{"name": "eth0", "ip-addresses": [{"ip-address-type": "inet", "ip-address": self.ip}]}] if "/100/" in p else [])
        return None


def start(state, folder, port=0):
    crt, key = os.path.join(folder, "c.pem"), os.path.join(folder, "k.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt, "-days", "3", "-subj", "/CN=pve1"], check=True, capture_output=True)

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_GET(self):
            p = urlsplit(self.path).path
            state.seen.append(self.command + " " + p)
            if self.headers.get("Authorization") != "PVEAPIToken=%s=%s" % (TOKEN, SECRET):
                code, d = 401, None
            else:
                d = state.answer(p[len("/api2/json"):])
                code = 200 if d is not None else 501
            b = json.dumps({"data": d}).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        do_POST = do_PUT = do_DELETE = do_GET
    s = ThreadingHTTPServer(("0.0.0.0", port), H)
    s.daemon_threads = True
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(crt, key)
    s.socket = c.wrap_socket(s.socket, server_side=True, do_handshake_on_connect=False)
    s.handle_error = lambda *a: None
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s
