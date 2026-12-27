"""Phone alerts through ntfy: one message per problem, and a quiet one when it's fixed."""
import json, ssl, threading, time, urllib.request
from . import store


def send(cfg, title, message, priority=3, tag="warning"):
    a = cfg["alerts"]
    base, _, topic = a["url"].rstrip("/").rpartition("/")
    body = {"topic": topic, "title": title, "message": message, "priority": priority, "tags": [tag]}
    req = urllib.request.Request(base + "/", data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
    if a.get("token"):
        req.add_header("Authorization", "Bearer " + a["token"])
    urllib.request.urlopen(req, timeout=10, context=ssl.create_default_context()).read()


def step(problems, state, post, blind=False):
    """Called once a minute. Real problems alert after 2 minutes, warnings after 5, so blips stay quiet."""
    cur, new, fixed = {p["key"]: p for p in problems}, [], []
    for k, p in cur.items():
        e = state.setdefault(k, {"seen": 0, "gone": 0, "sent": ""})
        e.update(seen=e["seen"] + 1, gone=0, text=p["text"])
        if e["sent"] not in ("bad", p["level"]) and e["seen"] >= (2 if p["level"] == "bad" else 5):
            new.append((k, p))
    for k in [k for k in state if k not in cur]:
        if blind:
            continue  # Proxmox isn't answering, so nothing can be called fixed
        e = state[k]
        e["gone"] += 1
        if not e["sent"]:
            if e["gone"] >= 2:
                del state[k]
        elif e["gone"] >= 10:
            fixed.append(k)
    if new:
        bad = any(p["level"] == "bad" for _, p in new)
        if len(new) == 1:
            post(new[0][1]["text"], "Open your dashboard for details.", 4 if bad else 3, "rotating_light" if bad else "warning")
        else:
            post("%d problems" % len(new), "\n".join("- " + p["text"] for _, p in new), 4 if bad else 3, "rotating_light" if bad else "warning")
        for k, p in new:
            state[k]["sent"] = p["level"]
    if fixed:
        post("Fixed", "No longer a problem:\n" + "\n".join("- " + state[k]["text"] for k in fixed), 2, "white_check_mark")
        for k in fixed:
            del state[k]


class Alerts(threading.Thread):
    def __init__(self, config, get_problems):
        super().__init__(daemon=True)
        self.config, self.get_problems = config, get_problems
        self.state = store.read_json("alerts.json", {})
        self.error = ""

    def run(self):
        while True:
            time.sleep(60)
            cfg = self.config.get()
            if not cfg["alerts"]["url"]:
                self.state, self.error = {}, ""
                continue
            try:
                probs, blind = self.get_problems()
                step(probs, self.state, lambda *a: send(cfg, *a), blind)
                self.error = ""
            except Exception as e:  # not marked as sent, so it tries again next minute
                self.error = "Couldn't send the last alert (%s)" % (getattr(e, "reason", None) or e)
                print("alerts:", self.error, flush=True)
            store.write_json("alerts.json", self.state)
