"use strict";
// First-time setup and the Settings tab. Everything a person can change is here; there are no files to edit.
const COMMANDS = "pveum user add dashboard@pve\npveum acl modify / --users dashboard@pve --roles PVEAuditor\npveum user token add dashboard@pve dash --privsep 0";
const field = (label, name, value, extra, help) => "<label>" + label + '<input name="' + name + '" value="' + esc(value) + '" ' + (extra || "") + ">" + (help ? "<small>" + help + "</small>" : "") + "</label>";
const tick_ = (label, name, on) => '<label class="tick"><input type="checkbox" name="' + name + '"' + (on ? " checked" : "") + "><span>" + label + "</span></label>";

const Connect = {
  html: p => '<ol class="steps"><li>In Proxmox, click your server on the left, then <b>Shell</b>. Paste this and press Enter:<div class="code"><pre>' + esc(COMMANDS) + '</pre><button type="button" class="btn copy">Copy</button></div><small>It makes a key that can only look, never change anything.</small></li>' +
    "<li>Proxmox shows a small table. Copy the long code next to <b>value</b>.</li><li>Fill this in:</li></ol>" +
    field("Proxmox address", "url", p.url, 'placeholder="192.168.1.10" autocomplete="off" spellcheck="false" required') + field("Token name", "token", p.token || "dashboard@pve!dash", 'autocomplete="off" spellcheck="false" required', "Leave this alone if you used the commands above") +
    field("Secret (the long code)", "secret", "", 'type="password" autocomplete="off"' + (p.set ? ' placeholder="Saved. Leave empty to keep it"' : " required")) + '<p class="err" role="alert"></p>',
  async save(form) {
    const r = await api("/api/connect", { url: form.url.value, token: form.token.value, secret: form.secret.value });
    toast("Connected to Proxmox " + r.version);
    return r;
  }
};
document.addEventListener("click", async e => {
  const b = e.target.closest(".copy"); if (!b) return;
  const pre = b.parentElement.querySelector("pre"), t = pre.textContent;
  try { await navigator.clipboard.writeText(t); } catch (x) { // plain http pages can't use the clipboard directly
    const r = document.createRange(); r.selectNodeContents(pre); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    try { if (!document.execCommand("copy")) throw x; s.removeAllRanges(); } catch (y) { toast("Selected. Press Ctrl+C to copy"); return; }
  }
  toast("Copied");
});

// ---- find apps ----
const Finder = {
  html(r) {
    if (!r.found.length) return '<p class="sub">No new apps found. You can add them by hand in Settings.</p>' + Finder.blind(r);
    return '<p class="sub">Tick the ones you want on your dashboard. You can change them later.</p><div class="found">' + r.found.map((f, i) => '<label class="tick"><input type="checkbox" value="' + i + '"' + (f.sure ? " checked" : "") + ">" + icon(f) + "<span><b>" + esc(f.name) + "</b><small>" + esc(f.url) + " \u00B7 in " + esc(f.from) + "</small></span></label>").join("") + "</div>" + Finder.blind(r);
  },
  blind: r => r.blind.length ? '<details><summary>Nothing found in ' + plural(r.blind.length, "other") + "</summary><p class=\"sub\">" + r.blind.map(b => esc(b.name) + " (" + esc(b.why) + ")").join(", ") + '. If one of these has a web page, use <b>Add an app by hand</b> and link it to the container. VMs need the QEMU guest agent for their address to show up.</p></details>' : "",
  picked: (box, r) => $$(".found input:checked", box).map(i => r.found[+i.value]).map(f => ({ name: f.name, url: f.url, icon: f.icon, desc: f.desc, group: f.group, check: "auto", guest: f.guest })),
  sort: l => { const o = ["Media", "Downloads", "Files", "Home", "Network", "Cameras", "Tools", "Apps", "Other"]; return l.slice().sort((a, b) => (o.indexOf(a.group) + 1 || 50) - (o.indexOf(b.group) + 1 || 50)); }
};

// ---- first visit ----
const Setup = {
  frame(n, title, body) { $("#app").innerHTML = '<form class="gate card wide" id="setup"><p class="sub">Step ' + n + " of 3</p><h1>" + title + "</h1>" + body + "</form>"; const i = $("#setup input"); if (i) i.focus(); return $("#setup"); },
  begin() {
    const f = Setup.frame(1, "Welcome! Pick a password", '<p class="sub">You\'ll use it to open your dashboard and change settings.</p><label>Password<input type="password" name="a" minlength="8" autocomplete="new-password" required></label><label>Same password again<input type="password" name="b" autocomplete="new-password" required></label><p class="err" role="alert"></p><button class="btn main">Next</button>');
    f.onsubmit = e => { e.preventDefault(); busy($("button", f), "Saving", async () => { if (f.a.value !== f.b.value) throw new Error("Those two don't match"); await api("/api/setup", { password: f.a.value }); Setup.proxmox(); }); };
  },
  proxmox() {
    const f = Setup.frame(2, "Connect to Proxmox", Connect.html({ url: "", token: "" }) + '<button class="btn main">Connect</button> <button type="button" class="btn quiet skip">Skip for now</button>');
    f.onsubmit = e => { e.preventDefault(); busy($("button.main", f), "Connecting", async () => { const r = await Connect.save(f); Setup.apps(r); }); };
    $(".skip", f).onclick = () => start();
  },
  async apps(info) {
    const warn = info.extra.length ? '<div class="box w"><b>! This key can do more than look</b><p>It works, but a read-only key is safer. The commands on the last page make one.</p></div>' : "";
    let f = Setup.frame(3, "Finding your apps", warn + '<p class="sub busy">Looking through your containers and VMs. This can take a minute.</p>'), r;
    try { r = await api("/api/discover", {}); } catch (e) { r = { found: [], blind: [], err: e.message }; }
    f = Setup.frame(3, r.found.length ? "Here's what we found" : "All set", warn + (r.err ? '<p class="err">' + esc(r.err) + "</p>" : Finder.html(r)) + '<p class="err" role="alert"></p><button class="btn main">Open my dashboard</button>');
    f.onsubmit = e => { e.preventDefault(); busy($("button.main", f), "Saving", async () => { await api("/api/settings", { tiles: Finder.sort(Finder.picked(f, r)) }); location.hash = ""; await start(); }); };
  }
};

// ---- Settings tab ----
const Settings = {
  s: null, root: null,
  async open(root) {
    Settings.root = root; root.innerHTML = '<p class="wait">Loading</p>';
    try { Settings.s = await api("/api/settings"); } catch (e) { root.innerHTML = '<p class="wait">' + esc(e.message) + "</p>"; return; }
    if (tab() !== "settings") return;
    const parts = [["proxmox", "Proxmox"], ["tiles", "Apps"], ["guests", "Containers and VMs"], ["cameras", "Cameras"], ["alerts", "Phone alerts"], ["limits", "Warnings"], ["extras", "Internet speed and temperature"], ["general", "Name and password"]];
    root.innerHTML = '<div class="split"><div class="side">' + parts.map(p => '<a href="#settings/' + p[0] + '">' + p[1] + "</a>").join("") + '</div><div class="body">' + parts.map(p => '<section class="sect" id="s-' + p[0] + '"><h2>' + p[1] + '</h2><div class="card part"></div></section>').join("") + "</div></div>";
    parts.forEach(p => Settings[p[0]]($("#s-" + p[0] + " .part")));
    Settings.jump();
  },
  jump() { const s = $("#s-" + (location.hash.split("/")[1] || "none")); if (s) s.scrollIntoView(); },
  async save(part, words) { Settings.s = await api("/api/settings", part); toast(words || "Saved"); load(); },
  redraw(k) { Settings[k]($("#s-" + k + " .part")); },

  proxmox(el) {
    const p = Settings.s.pve;
    el.innerHTML = (p.set ? '<div class="top"><p>' + chip(D.snap.error ? "bad" : "good", D.snap.error ? "Not working" : "Connected") + " " + esc(p.url) + (D.snap.error ? '<span class="sub"> ' + esc(D.snap.error.text) + "</span>" : "") + '</p><span><button type="button" class="btn change">Change</button> <button type="button" class="btn quiet drop">Disconnect</button></span></div>' : "") + '<form' + (p.set ? " hidden" : "") + ">" + Connect.html(p) + '<button class="btn main">Connect</button></form>';
    const f = $("form", el);
    f.onsubmit = e => { e.preventDefault(); busy($("button.main", f), "Connecting", async () => { const r = await Connect.save(f); if (r.extra.length) toast("Connected, but this key can do more than look. A read-only key is safer"); Settings.s = await api("/api/settings"); await load(); Settings.redraw("proxmox"); }); };
    if (p.set) {
      $(".change", el).onclick = () => { f.hidden = !f.hidden; };
      $(".drop", el).onclick = e => { if (e.target.dataset.sure) busy(e.target, "Disconnecting", async () => { Settings.s = await api("/api/disconnect", {}); await load(); Settings.redraw("proxmox"); }); else { e.target.dataset.sure = 1; e.target.textContent = "Really disconnect?"; } };
    }
  },

  tiles(el) {
    const t = Settings.s.tiles, groups = [...new Set(t.map(x => x.group))], name = id => { const g = D.snap.guests.find(x => x.id === id); return g ? g.name : ""; };
    const free = D.snap.guests.filter(g => !t.some(x => x.guest === g.id));
    el.innerHTML = '<div class="acts"><button type="button" class="btn main find">Find my apps</button> <button type="button" class="btn add">Add an app by hand</button></div><p class="err" role="alert"></p><div class="res"></div>' +
      (t.length ? groups.map(g => '<h3>' + esc(g) + '</h3><div class="list">' + t.map((x, i) => x.group !== g ? "" : '<div class="row">' + icon(x) + "<span><b>" + esc(x.name) + "</b><small>" + esc([x.url, name(x.guest) && "in " + name(x.guest)].filter(Boolean).join(" \u00B7 ")) + '</small></span><span class="rb"><button type="button" class="sq" data-up="' + i + '" aria-label="Move ' + esc(x.name) + ' up" title="Move up">\u2191</button><button type="button" class="btn" data-edit="' + i + '">Edit</button></span></div>').join("") + "</div>").join("") : '<p class="sub">No apps yet.</p>') +
      (free.length && D.connected ? '<details><summary>Containers and VMs without an app (' + free.length + ')</summary><div class="list">' + free.map(g => '<div class="row">' + icon({ name: g.name }) + "<span><b>" + esc(g.name) + "</b><small>" + (g.type === "lxc" ? "Container " : "VM ") + g.id + '</small></span><button type="button" class="btn" data-link="' + g.id + '">Add</button></div>').join("") + "</div></details>" : "");
    $(".add", el).onclick = () => Settings.edit({ name: "", url: "", icon: "", desc: "", group: groups[0] || "Apps", check: "auto", guest: "" }, -1);
    $(".find", el).onclick = e => busy(e.target, "Looking. This can take a minute", async () => {
      const r = await api("/api/discover", {}), box = $(".res", el); box.innerHTML = '<div class="inset">' + Finder.html(r) + (r.found.length ? '<button type="button" class="btn main put">Add these</button>' : "") + "</div>";
      const b = $(".put", box); if (b) b.onclick = () => busy(b, "Adding", async () => { const p = Finder.picked(box, r); await Settings.save({ tiles: Settings.s.tiles.concat(Finder.sort(p)) }, plural(p.length, "app") + " added"); Settings.redraw("tiles"); });
    });
    $$("[data-edit]", el).forEach(b => { b.onclick = () => Settings.edit(t[+b.dataset.edit], +b.dataset.edit); });
    $$("[data-link]", el).forEach(b => { b.onclick = () => { const g = D.snap.guests.find(x => x.id === b.dataset.link); Settings.edit({ name: g.name, url: "", icon: "", desc: "", group: groups[0] || "Apps", check: "auto", guest: g.id }, -1); }; });
    $$("[data-up]", el).forEach(b => { b.onclick = () => busy(b, "\u2191", async () => {
      const i = +b.dataset.up, l = t.slice(); let j = i - 1; while (j >= 0 && l[j].group !== l[i].group) j--;
      if (j >= 0) { const [x] = l.splice(i, 1); l.splice(j, 0, x); } else { // first in its group: move the whole group up
        const gi = groups.indexOf(l[i].group); if (gi < 1) return; const o = groups.slice(); o.splice(gi - 1, 0, o.splice(gi, 1)[0]); l.sort((a, c) => o.indexOf(a.group) - o.indexOf(c.group)); }
      await Settings.save({ tiles: l }); Settings.redraw("tiles"); }); });
  },
  edit(x, i) {
    const m = document.createElement("div"); m.className = "modal"; m.setAttribute("role", "dialog"); m.setAttribute("aria-label", i < 0 ? "Add an app" : "Edit app");
    const groups = [...new Set(Settings.s.tiles.map(t => t.group).concat(["Media", "Files", "Network", "Tools"]))], custom = !["", "auto", "off"].includes(x.check);
    m.innerHTML = '<form class="gate card wide"><h1>' + (i < 0 ? "Add an app" : "Edit " + esc(x.name)) + "</h1>" + field("Name", "name", x.name, 'maxlength="60" required') + field("Web address", "url", x.url, 'placeholder="http://192.168.1.20:8096" spellcheck="false"', "What you'd type in your browser to open it. Leave empty if it has no page") +
      '<label>Runs in<select name="guest"><option value="">Something else, or not sure</option>' + D.snap.guests.map(g => '<option value="' + g.id + '"' + (g.id === x.guest ? " selected" : "") + ">" + esc(g.name) + " (" + g.id + ")</option>").join("") + "</select><small>Linking it shows the container's CPU and memory on the tile</small></label>" +
      field("Section", "group", x.group, 'list="gl" maxlength="40"') + '<datalist id="gl">' + groups.map(g => '<option value="' + esc(g) + '">').join("") + "</datalist>" + field("Description", "desc", x.desc, 'maxlength="80"') +
      field("Icon", "icon", x.icon, 'placeholder="plex" spellcheck="false"', 'A name from <a href="https://dashboardicons.com" target="_blank" rel="noopener noreferrer">dashboardicons.com</a>, or a picture\'s web address. Empty shows the first letter') +
      '<label>Check if it\'s up<select name="check"><option value="auto">Yes, by opening its address</option><option value="custom"' + (custom ? " selected" : "") + '>Yes, by another address</option><option value="off"' + (x.check === "off" ? " selected" : "") + ">No</option></select></label><div class=\"cu\"" + (custom ? "" : " hidden") + ">" + field("Address to check", "curl", custom ? x.check : "", 'placeholder="tcp://192.168.1.20:22" spellcheck="false"', "http://, https://, or tcp:// with a port") +
      '</div><p class="err" role="alert"></p><div class="acts"><button class="btn main">Save</button> <button type="button" class="btn quiet no">Cancel</button>' + (i < 0 ? "" : ' <button type="button" class="btn quiet del">Remove</button>') + "</div></form>";
    const f = $("form", m), close = () => { m.remove(); document.removeEventListener("keydown", k); }, k = e => { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", k); f.check.onchange = () => { $(".cu", f).hidden = f.check.value !== "custom"; }; $(".no", f).onclick = close;
    const put = (l, w) => busy($("button.main", f), "Saving", async () => { await Settings.save({ tiles: l }, w); close(); Settings.redraw("tiles"); });
    f.onsubmit = e => {
      e.preventDefault(); const l = Settings.s.tiles.slice(), n = { id: x.id, name: f.name.value, url: f.url.value, icon: f.icon.value.trim(), desc: f.desc.value, group: f.group.value, guest: f.guest.value, check: f.check.value === "custom" ? f.curl.value.trim() || "auto" : f.check.value };
      if (i < 0) l.push(n); else l[i] = n; put(l);
    };
    if (i >= 0) $(".del", f).onclick = () => put(Settings.s.tiles.filter((_, j) => j !== i), "Removed");
    document.body.appendChild(m); $("input", f).focus();
  },

  guests(el) {
    if (!D.snap.guests.length) { el.innerHTML = '<p class="sub">They show up here once Proxmox is connected.</p>'; return; }
    const o = Settings.s.guests;
    el.innerHTML = '<p class="sub">Untick a warning you don\'t want. "Off" only warns for ones set to start with the server.</p><table class="set"><thead><tr><th>Name</th><th>Warn if it\'s off</th><th>Warn about backups</th></tr></thead><tbody>' + D.snap.guests.map(g => { const x = o[g.id] || {}; return '<tr data-g="' + g.id + '"><th scope="row">' + esc(g.name) + '</th><td><input type="checkbox" class="a" aria-label="Warn if ' + esc(g.name) + ' is off"' + (x.off_ok ? "" : " checked") + '></td><td><input type="checkbox" class="b" aria-label="Warn about ' + esc(g.name) + ' backups"' + (x.no_backup_ok ? "" : " checked") + "></td></tr>"; }).join("") + '</tbody></table><p class="err" role="alert"></p><button type="button" class="btn main">Save</button>';
    $("button", el).onclick = e => busy(e.target, "Saving", () => { const n = { ...o }; $$("[data-g]", el).forEach(r => { n[r.dataset.g] = { off_ok: !$(".a", r).checked, no_backup_ok: !$(".b", r).checked }; }); return Settings.save({ guests: n }); });
  },

  cameras(el) {
    const c = Settings.s.cameras;
    el.innerHTML = '<p class="sub">Any camera with an RTSP address works. Reolink, for example: rtsp://admin:password@192.168.1.50/h264Preview_01_main</p>' + (c.length ? '<div class="list">' + c.map((x, i) => '<div class="row">' + icon(x) + "<span><b>" + esc(x.name) + "</b><small>" + esc(x.src) + '</small></span><button type="button" class="btn quiet" data-rm="' + i + '">Remove</button></div>').join("") + "</div>" : "") +
      "<form><h3>Add a camera</h3>" + field("Name", "name", "", 'placeholder="Front door" maxlength="60" required') + field("Stream address", "src", "", 'placeholder="rtsp://" spellcheck="false" autocomplete="off" required', "Chrome plays H.264 everywhere. H.265 depends on your computer") + '<p class="err" role="alert"></p><button class="btn main">Add camera</button></form>';
    const f = $("form", el); f.onsubmit = e => { e.preventDefault(); busy($("button", f), "Adding", async () => { await Settings.save({ cameras: c.concat({ name: f.name.value, src: f.src.value }) }, "Camera added"); Settings.redraw("cameras"); }); };
    $$("[data-rm]", el).forEach(b => { b.onclick = () => busy(b, "Removing", async () => { await Settings.save({ cameras: c.filter((_, j) => j !== +b.dataset.rm) }, "Removed"); Settings.redraw("cameras"); }); });
  },

  alerts(el) {
    const a = Settings.s.alerts;
    el.innerHTML = '<form><p class="sub">Uses <a href="https://ntfy.sh" target="_blank" rel="noopener noreferrer">ntfy</a>, a free app for Android and iPhone. In the app, subscribe to a topic with a name nobody would guess, then type the same one here.</p>' + field("Alert address", "url", a.url, 'placeholder="https://ntfy.sh/my-secret-topic" spellcheck="false" autocomplete="off"', "Your own ntfy server works too. Leave empty to turn alerts off") +
      field("Access token", "token", "", 'type="password" autocomplete="off" placeholder="' + (a.token_set ? "Saved. Leave empty to keep it" : "Only if your ntfy server needs one") + '"') + '<p class="err" role="alert"></p><button class="btn main">Save</button> <button type="button" class="btn test"' + (a.url ? "" : " hidden") + ">Send a test</button></form>";
    const f = $("form", el); f.onsubmit = e => { e.preventDefault(); busy($("button.main", f), "Saving", async () => { await Settings.save({ alerts: { url: f.url.value, token: f.token.value } }); Settings.redraw("alerts"); }); };
    $(".test", el).onclick = e => busy(e.target, "Sending", async () => { await api("/api/alerts/test", {}); toast("Sent. Check your phone"); });
  },

  limits(el) {
    const l = Settings.s.limits, names = [...new Set(D.snap.storages.map(s => s.name))];
    el.innerHTML = "<form>" + field("Warn when a backup is older than (days)", "days", l.backup_days, 'type="number" min="1" max="365" required') + field("Warn when storage is this full (%)", "stor", l.storage, 'type="number" min="50" max="99" required') + field("Warn when the CPU reaches (\u00B0C)", "temp", l.temp, 'type="number" min="40" max="110" required', "Only used if you set up temperatures below") +
      (names.length ? "<details" + (Object.keys(l.storages).length ? " open" : "") + '><summary>Different limits for some storage</summary><p class="sub">Handy for drives that are meant to run nearly full.</p>' + names.map(n => "<label>" + esc(n) + '<input type="number" min="50" max="99" data-s="' + esc(n) + '" value="' + esc(l.storages[n] || "") + '" placeholder="' + l.storage + '"></label>').join("") + "</details>" : "") + '<p class="err" role="alert"></p><button class="btn main">Save</button></form>';
    const f = $("form", el); f.onsubmit = e => { e.preventDefault(); busy($("button", f), "Saving", () => { const st = {}; $$("[data-s]", f).forEach(i => { if (i.value) st[i.dataset.s] = i.value; }); return Settings.save({ limits: { backup_days: f.days.value, storage: f.stor.value, temp: f.temp.value, storages: st } }); }); };
  },

  extras(el) {
    const w = Settings.s.wan, vms = D.snap.guests.filter(g => g.type === "qemu" || g.type === "lxc"), key = Settings.s.sensor_key;
    const cmd = "wget -O /usr/local/bin/dashboard-sensors " + location.origin + "/static/sensors.py\nchmod +x /usr/local/bin/dashboard-sensors\ndashboard-sensors install " + location.origin + " " + key;
    el.innerHTML = '<form><h3>Internet speed</h3><p class="sub">Only if your router (like OPNsense or pfSense) runs in Proxmox.</p><label>Router<select name="vm"><option value="">My router isn\'t in Proxmox</option>' + vms.map(g => '<option value="' + g.id + '"' + (g.id === w.vmid ? " selected" : "") + ">" + esc(g.name) + "</option>").join("") + '</select></label><label>Its internet card<select name="dev">' + ["net0", "net1", "net2", "net3", "net4", "net5"].map(n => "<option" + (n === (w.dev || "net1") ? " selected" : "") + ">" + n + "</option>").join("") + '</select><small>In Proxmox, open the router\'s Hardware page. It\'s the one your modem uses</small></label><p class="err" role="alert"></p><button class="btn main">Save</button></form>' +
      '<h3>Temperature, fans and power</h3><p class="sub">Proxmox doesn\'t share these, so they need one small helper on the server itself. In Proxmox\'s Shell, paste:</p><div class="code"><pre>' + esc(cmd) + '</pre><button type="button" class="btn copy">Copy</button></div><p class="sub">To remove it later: <code>dashboard-sensors remove</code></p>';
    const f = $("form", el); f.onsubmit = e => { e.preventDefault(); busy($("button", f), "Saving", () => Settings.save({ wan: { vmid: f.vm.value, dev: f.dev.value } }, f.vm.value ? "Saved. The speed shows up in a minute" : "Saved")); };
  },

  general(el) {
    const s = Settings.s;
    el.innerHTML = '<form class="n"><label>Dashboard name<input name="title" maxlength="40" value="' + esc(s.title) + '"></label>' + tick_("Let anyone on my network look without signing in<small>They still can't change settings</small>", "open", s.open_view) + '<p class="err" role="alert"></p><button class="btn main">Save</button></form><form class="p"><h3>Change password</h3><label>Current password<input type="password" name="old" autocomplete="current-password" required></label><label>New password<input type="password" name="new" minlength="8" autocomplete="new-password" required></label><p class="err" role="alert"></p><button class="btn">Change password</button></form><p class="sub">Version ' + esc(D.version) + "</p>";
    const n = $(".n", el), p = $(".p", el);
    n.onsubmit = e => { e.preventDefault(); busy($("button", n), "Saving", () => Settings.save({ title: n.title.value, open_view: n.open.checked })); };
    p.onsubmit = e => { e.preventDefault(); busy($("button", p), "Changing", async () => { await api("/api/password", { old: p.old.value, password: p.elements.new.value }); p.reset(); toast("Password changed. Other browsers were signed out"); }); };
  }
};
