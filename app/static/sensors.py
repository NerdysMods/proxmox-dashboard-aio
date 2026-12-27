#!/usr/bin/env python3
"""Optional helper for proxmox-dashboard-aio. Runs on the Proxmox server once a minute and sends its CPU temperature,
fan speeds and power use to your dashboard. It only reads sensors.

  dashboard-sensors install http://DASHBOARD:8088 KEY   start sending
  dashboard-sensors remove                              stop and clean up
  dashboard-sensors show                                print what it can read
"""
import glob, json, os, re, shutil, socket, subprocess, sys, urllib.request

CONF, CRON, ME = "/etc/dashboard-sensors.json", "/etc/cron.d/dashboard-sensors", "/usr/local/bin/dashboard-sensors"


def text(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def read():
    out, cpu, any_cpu, fans = {"node": socket.gethostname().split(".")[0], "fans": []}, [], [], []
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        name = text(h + "/name")
        for f in glob.glob(h + "/temp*_input"):
            v, label = text(f), text(f.replace("_input", "_label"))
            if re.fullmatch(r"-?\d+", v) and name in ("coretemp", "k10temp", "zenpower"):
                any_cpu.append(int(v) / 1000)
                if re.match(r"Package|Tctl|Tdie", label):
                    cpu.append(int(v) / 1000)
        for f in glob.glob(h + "/fan*_input"):
            v = text(f)
            if v.isdigit() and int(v) > 0:  # unused fan headers always say 0
                fans.append(int(v))
    if cpu or any_cpu:
        out["temp"] = max(cpu or any_cpu)
    if shutil.which("ipmitool") and glob.glob("/dev/ipmi*"):  # servers from Dell, HP, Supermicro and others
        try:
            rows = subprocess.run(["ipmitool", "sdr"], capture_output=True, text=True, timeout=30).stdout.splitlines()
        except (OSError, subprocess.SubprocessError):
            rows = []
        ipmi = []
        for r in rows:
            p = [x.strip() for x in r.split("|")]
            m = re.match(r"(-?[\d.]+) (RPM|Watts|degrees C)", p[1]) if len(p) > 2 else None
            if not m:
                continue
            v, unit = float(m.group(1)), m.group(2)
            if unit == "RPM":
                ipmi.append(v)
            elif unit == "Watts" and re.search(r"consum|pwr|power meter|total", p[0], re.I) and "watts" not in out:
                out["watts"] = v
            elif unit == "degrees C" and re.search(r"inlet|ambient", p[0], re.I) and "inlet" not in out:
                out["inlet"] = v
            elif unit == "degrees C" and re.search(r"exhaust", p[0], re.I) and "exhaust" not in out:
                out["exhaust"] = v
        fans = ipmi or fans
    out["fans"] = fans
    return out


def send(c):
    r = urllib.request.Request(c["url"] + "/api/sensors", data=json.dumps(read()).encode(), method="POST", headers={"Content-Type": "application/json", "X-Sensor-Key": c["key"]})
    urllib.request.urlopen(r, timeout=15).read()


def main():
    a = sys.argv[1:]
    if a[:1] == ["install"] and len(a) == 3 and re.match(r"https?://", a[1]):
        c = {"url": a[1].rstrip("/"), "key": a[2]}
        send(c)  # stops here with an error if the address or key is wrong
        with os.fdopen(os.open(CONF, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(c, f)
        with open(CRON, "w") as f:
            f.write("# proxmox-dashboard-aio: sends temperatures once a minute. Remove with: dashboard-sensors remove\n"
                    "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n* * * * * root %s send >/dev/null 2>&1\n" % ME)
        print("Working. Your dashboard will show the numbers in a moment.")
    elif a == ["remove"]:
        for p in (CONF, CRON, ME):
            if os.path.exists(p):
                os.remove(p)
        print("Removed.")
    elif a == ["send"]:
        send(json.loads(text(CONF)))
    elif a == ["show"]:
        print(json.dumps(read(), indent=1))
    else:
        print(__doc__)


main()
