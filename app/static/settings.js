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
    return (r.found.length ? '<p class="sub">Tick the ones you want on your dashboard. You can change them later.</p><div class="found">' + r.found.map((f, i) => '<label class="tick"><input type="checkbox" value="' + i + '"' + (f.sure ? " checked" : "") + ">" + icon(f) + "<span><b>" + esc(f.name) + "</b><small>" + esc(f.url) + " \u00B7 " + (f.guest ? "in " : "") + esc(f.from) + "</small></span></label>").join("") + "</div>"
      : '<p class="sub">No new apps with a page found.</p>') + Finder.need(r.blind);
  },
  // No page found in these. They still work as tiles: up or down comes from the container itself
  need: l => l.length ? "<h3>Couldn't find a page for " + (l.length === 1 ? "this one" : "these " + l.length) + '</h3><p class="sub">Tick any you want anyway. If it has a page, type its address, otherwise leave that empty.</p><div class="need">' + l.map((b, i) => '<div class="row"><input type="checkbox" id="nd' + i + '" value="' + i + '"' + (b.known ? " checked" : "") + ">" + icon(b) + '<span><label for="nd' + i + '"><b>' + esc(b.name) + "</b><small>in " + esc(b.from) + " \u00B7 " + esc(b.why) + '</small></label><input type="text" data-at="' + i + '" placeholder="http://192.168.1.20" spellcheck="false" autocomplete="off" aria-label="Address of ' + esc(b.name) + ', if it has a page"></span></div>').join("") + "</div>" : "",
  wire: box => $$("[data-at]", box).forEach(i => { i.oninput = () => { if (i.value.trim()) $("#nd" + i.dataset.at, box).checked = true; }; }),
  picked: (box, r) => $$(".found input:checked", box).map(i => r.found[+i.value]).concat($$(".need input[type=checkbox]:checked", box).map(i => ({ ...r.blind[+i.value], guest: r.blind[+i.value].id, url: $('[data-at="' + i.value + '"]', box).value.trim() })))
    .map(f => ({ name: f.name, url: f.url, icon: f.icon, desc: f.desc, group: f.group, check: "auto", guest: f.guest })),
  sort: l => { const o = ["Media", "Downloads", "Files", "Home", "Network", "Cameras", "Computers", "Games", "Tools", "Apps", "Other"]; return l.slice().sort((a, b) => (o.indexOf(a.group) + 1 || 50) - (o.indexOf(b.group) + 1 || 50)); }
};

// ---- first visit ----
const Setup = {
  frame(n, title, body) { $("#app").innerHTML = '<form class="gate card wide" id="setup"><p class="sub">Step ' + n + " of 3</p><h1>" + title + "</h1>" + body + "</form>"; const i = $("#setup input"); if (i) i.focus(); return $("#setup"); },
  begin() {
    const f = Setup.frame(1, "Welcome! Pick a password", '<p class="sub">You\'ll use it to open your dashboard and change settings.</p><label>Password<input type="password" name="a" minlength="8" autocomplete="new-password" required></label><label>Same password again<input type="password" name="b" autocomplete="new-password" required></label><p class="err" role="alert"></p><button class="btn main">Next</button>');
    f.onsubmit = e => { e.preventDefault(); busy($("button", f), "Saving", async () => { if (f.a.value !== f.b.value) throw new Error("Those two don't match"); const r = await api("/api/setup", { password: f.a.value }); if (r.connected) await start(); else Setup.proxmox(); }); }; // already connected: that was a password reset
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
    f = Setup.frame(3, r.found.length ? "Here's what we found" : "All set", warn + (r.err ? '<p class="err">' + esc(r.err) + "</p>" : Finder.html(r)) + '<p class="err" role="alert"></p><button class="btn main">Open my dashboard</button>'); Finder.wire(f);
    f.onsubmit = e => { e.preventDefault(); busy($("button.main", f), "Saving", async () => { const p = Finder.picked(f, r), in_ = p.map(x => x.guest); await api("/api/settings", { tiles: Finder.sort(p), skip: r.found.map(x => x.guest).concat(r.blind.map(x => x.id)).filter(g => g && !in_.includes(g)) }); location.hash = ""; await start(); }); };
  }
};

// ---- Settings tab ----
const DOTS = '<svg width="12" height="18" aria-hidden="true">' + [3, 9, 15].map(y => '<circle cx="3" cy="' + y + '" r="1.6"/><circle cx="9" cy="' + y + '" r="1.6"/>').join("") + "</svg>";
const Settings = {
  s: null, root: null, trying: false,
  async open(root) {
    Settings.root = root; root.innerHTML = '<p class="wait">Loading</p>';
    try { Settings.s = await api("/api/settings"); } catch (e) { root.innerHTML = '<p class="wait">' + esc(e.message) + "</p>"; return; }
    if (tab() !== "settings") return;
    const parts = [["proxmox", "Proxmox"], ["tiles", "Apps"], ["tabs", "Tabs"], ["look", "Layout and colors"], ["guests", "Containers and VMs"], ["cameras", "Cameras"], ["alerts", "Phone alerts"], ["limits", "Warnings"], ["extras", "Internet speed and temperature"], ["general", "Name and password"]];
    root.innerHTML = '<div class="split"><div class="side">' + parts.map(p => '<a href="#settings/' + p[0] + '">' + p[1] + "</a>").join("") + '</div><div class="body">' + parts.map(p => '<section class="sect" id="s-' + p[0] + '"><h2>' + p[1] + '</h2><div class="card part"></div></section>').join("") + "</div></div>";
    parts.forEach(p => Settings[p[0]]($("#s-" + p[0] + " .part")));
    Settings.jump();
  },
  jump() { const s = $("#s-" + (location.hash.split("/")[1] || "none")); if (s) s.scrollIntoView(); },
  async save(part, words) { Settings.s = await api("/api/settings", part); toast(words || "Saved"); await load(); },
  redraw(k) { const el = $("#s-" + k + " .part"); if (el) Settings[k](el); }, // the form can also be open on another page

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
    const t = Settings.s.tiles, l = Settings.s.look, names = sections(t, Settings.s.cameras, l), name = id => { const g = D.snap.guests.find(x => x.id === id); return g ? g.name : ""; };
    const free = D.snap.guests.filter(g => !t.some(x => x.guest === g.id)), dots = DOTS;
    el.innerHTML = '<div class="acts"><button type="button" class="btn main find">Find my apps</button> <button type="button" class="btn add">Add an app by hand</button></div><p class="err" role="alert"></p><div class="res"></div>' +
      (free.length && D.connected ? '<h3>Not on your dashboard yet</h3><div class="list">' + free.map(g => { const h = Settings.s.hints[g.id] || { name: g.name, icon: "" }; return '<div class="row">' + icon(h) + "<span><b>" + esc(h.name) + "</b><small>" + (g.type === "lxc" ? "Container " : "VM ") + g.id + ", " + esc(g.name) + '</small></span><button type="button" class="btn" data-link="' + g.id + '">Add</button></div>'; }).join("") + "</div>" : "") +
      (t.length ? '<h3>On your dashboard</h3><p class="sub">Drag the dots to move an app, also into another section. Click a section\'s name to rename it.</p>' : '<p class="sub">No apps yet.</p>') +
      names.map((g, i) => { const own = !NAMED[g]; return '<div class="sec" data-sec="' + esc(g) + '"><div class="sech">' + (own ? '<input value="' + esc(g) + '" maxlength="40" aria-label="Section name">' : "<b>" + NAMED[g] + "<small>" + (g === "*cameras" ? plural(Settings.s.cameras.length, "camera") : "can be turned off in Layout and colors") + "</small></b>") +
        '<button type="button" class="sq" data-mv="-1" aria-label="Move ' + esc(NAMED[g] || g) + ' up" title="Move section up"' + (i ? "" : " disabled") + '>\u2191</button><button type="button" class="sq" data-mv="1" aria-label="Move ' + esc(NAMED[g] || g) + ' down" title="Move section down"' + (i < names.length - 1 ? "" : " disabled") + ">\u2193</button></div>" +
        (own ? '<div class="list">' + t.map((x, j) => x.group !== g ? "" : '<div class="row" data-i="' + j + '"><button type="button" class="grab" title="Drag to move" aria-label="Move ' + esc(x.name) + '. Drag, or press the up and down arrow keys">' + dots + "</button>" + icon(x) + "<span><b>" + esc(x.name) + "</b><small>" + esc([x.url, name(x.guest) && "in " + name(x.guest)].filter(Boolean).join(" \u00B7 ")) + '</small></span><button type="button" class="btn" data-edit="' + j + '">Edit</button></div>').join("") + "</div>" : "") + "</div>"; }).join("");
    $(".add", el).onclick = () => Settings.edit({ name: "", url: "", icon: "", desc: "", group: "", check: "auto", guest: "" }, -1);
    $(".find", el).onclick = e => busy(e.target, "Looking. This can take a minute", async () => {
      const r = await api("/api/discover", {}), box = $(".res", el); box.innerHTML = '<div class="inset">' + Finder.html(r) + (r.found.length + r.blind.length ? '<button type="button" class="btn main put">Add these</button>' : "") + "</div>"; Finder.wire(box);
      const b = $(".put", box); if (b) b.onclick = () => busy(b, "Adding", async () => { const p = Finder.picked(box, r); if (!p.length) throw new Error("Tick at least one first"); await Settings.save({ tiles: Settings.s.tiles.concat(Finder.sort(p)) }, plural(p.length, "app") + " added"); Settings.redraw("tiles"); });
    });
    $$("[data-edit]", el).forEach(b => { b.onclick = () => Settings.edit(t[+b.dataset.edit], +b.dataset.edit); });
    $$("[data-link]", el).forEach(b => { b.onclick = () => { const g = D.snap.guests.find(x => x.id === b.dataset.link); Settings.edit({ url: "", check: "auto", ...(Settings.s.hints[g.id] || { name: g.name, icon: "", desc: "", group: "" }), guest: g.id }, -1); }; });
    const fail = e => { toast(e.message, true); Settings.redraw("tiles"); };
    $$("[data-mv]", el).forEach(b => { b.onclick = async () => {
      const g = b.closest(".sec").dataset.sec, o = names.slice(), i = o.indexOf(g), d = +b.dataset.mv; o.splice(i, 1); o.splice(i + d, 0, g);
      try { await Settings.save({ look: { ...l, order: o } }, "Moved"); } catch (e) { return fail(e); }
      Settings.redraw("tiles"); const n = $$(".sec", el).find(x => x.dataset.sec === g); ($('[data-mv="' + d + '"]:not(:disabled)', n) || $("[data-mv]:not(:disabled)", n)).focus();
    }; });
    $$(".sech input", el).forEach(i => { i.onkeydown = e => { if (e.key === "Enter") i.blur(); }; i.onchange = async () => {
      const was = i.closest(".sec").dataset.sec, now = i.value.trim().replace(/^[*\s]+/, ""); if (!now || now === was) { i.value = was; return; }
      try { await Settings.save({ tiles: t.map(x => x.group === was ? { ...x, group: now } : x), look: { ...l, order: names.map(x => x === was ? now : x) } }, "Renamed"); } catch (e) { return fail(e); }
      Settings.redraw("tiles");
    }; });
    // Moving apps: the row follows the finger or mouse, and is saved when it's let go
    const store = async focus => {
      const n = $$(".sec .row", el).map(r => ({ ...t[+r.dataset.i], group: r.closest(".sec").dataset.sec })), same = n.every((x, i) => x.id === t[i].id && x.group === t[i].group);
      const at = focus ? n.findIndex(x => x.id === focus) : -1;
      if (!same || $$(".sec .row", el).some((r, i) => +r.dataset.i !== i)) try { await Settings.save({ tiles: n, look: { ...l, order: names } }, "Moved"); } catch (e) { return fail(e); }
      Settings.redraw("tiles"); if (at >= 0) { const r = $('.sec .row[data-i="' + at + '"] .grab', el); if (r) r.focus(); }
    };
    $$(".grab", el).forEach(h => { const row = h.closest(".row"); Settings.drag(h, row, $$(".sec .list", el), keys => store(keys && t[+row.dataset.i].id), () => Settings.redraw("tiles")); });
  },
  // Move a row by its dots, within a list or into another one. done(true) means it was moved with the arrow keys
  drag(h, row, lists, done, cancel) {
    h.onpointerdown = e => {
      if (e.button) return; e.preventDefault(); let y = e.clientY, grip = y - row.getBoundingClientRect().top, frame = 0, live = true; row.classList.add("moving");
      const step = () => {
        if (!live) return;
        const edge = y < 70 ? -12 : y > innerHeight - 70 ? 12 : 0; if (edge) scrollBy(0, edge);
        const box = lists.map(x => ({ x, r: x.getBoundingClientRect() })).sort((a, b) => Math.max(a.r.top - y, y - a.r.bottom, 0) - Math.max(b.r.top - y, y - b.r.bottom, 0))[0].x;
        const next = [...box.children].find(c => { if (c === row) return false; const r = c.getBoundingClientRect(); return y < r.top + r.height / 2; }) || null;
        if (row.parentElement !== box || (next !== row.nextElementSibling && next !== row)) box.insertBefore(row, next);
        row.style.transform = ""; row.style.transform = "translateY(" + (y - grip - row.getBoundingClientRect().top) + "px)";
        frame = requestAnimationFrame(step);
      };
      const move = m => { if (m.pointerId === e.pointerId) y = m.clientY; }; frame = requestAnimationFrame(step);
      const end = keep => { if (!live) return; live = false; cancelAnimationFrame(frame); removeEventListener("pointermove", move); removeEventListener("pointerup", up); removeEventListener("pointercancel", drop); row.classList.remove("moving"); row.style.transform = ""; if (keep) done(); else cancel(); };
      const up = () => end(true), drop = () => end(false); // on the window, because the row itself moves around the page
      addEventListener("pointermove", move); addEventListener("pointerup", up); addEventListener("pointercancel", drop);
    };
    h.onkeydown = e => {
      const up = e.key === "ArrowUp"; if (!up && e.key !== "ArrowDown") return; e.preventDefault();
      const li = row.parentElement, k = lists.indexOf(li), sib = up ? row.previousElementSibling : row.nextElementSibling;
      if (sib) li.insertBefore(row, up ? sib : sib.nextElementSibling); else if (lists[k + (up ? -1 : 1)]) { const to = lists[k + (up ? -1 : 1)]; to.insertBefore(row, up ? null : to.firstElementChild); } else return;
      done(true);
    };
  },
  // Where an app like this goes: the section with that name, or the one where similar apps already are
  place(g) { const t = Settings.s.tiles, kind = x => (Settings.s.apps.find(a => a.icon === x.icon) || {}).group; return !g || t.some(x => x.group === g) ? g : (t.find(x => kind(x) === g) || { group: g }).group; },
  edit(x, i) {
    const m = document.createElement("div"); m.className = "modal"; m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true"); m.setAttribute("aria-label", i < 0 ? "Add an app" : "Edit app");
    const groups = [...new Set(Settings.s.tiles.map(t => t.group).concat(["Media", "Files", "Network", "Tools"]))], custom = !["", "auto", "off"].includes(x.check), back = document.activeElement;
    m.innerHTML = '<form class="gate card wide"><h1>' + (i < 0 ? "Add " + esc(x.name || "an app") : "Edit " + esc(x.name)) + '</h1><label for="eu">Web address</label><div class="ask"><input id="eu" name="url" value="' + esc(x.url) + '" placeholder="http://192.168.1.20:8096" spellcheck="false" autocomplete="off"><button type="button" class="btn try">Check it</button></div><p class="said" role="status"></p><small class="sub">What you\'d type in your browser to open it. Leave it empty if it has no page</small>' + field("Name", "name", x.name, 'maxlength="60" required') +
      '<label>Runs in<select name="guest"><option value="">Something else, or not sure</option>' + D.snap.guests.map(g => '<option value="' + g.id + '"' + (g.id === x.guest ? " selected" : "") + ">" + esc(g.name) + " (" + g.id + ")</option>").join("") + "</select><small>Linking it shows the container's CPU and memory on the tile</small></label>" +
      field("Section", "group", (i < 0 ? Settings.place(x.group) : x.group) || groups[0], 'list="gl" maxlength="40"', "Pick one, or type a new name") + '<datalist id="gl">' + groups.map(g => '<option value="' + esc(g) + '">').join("") + "</datalist>" + field("Description", "desc", x.desc, 'maxlength="80"') +
      '<label for="ei">Icon</label><div class="iconrow"><span class="pv"></span><input id="ei" name="icon" value="' + esc(x.icon) + '" placeholder="plex" spellcheck="false" autocomplete="off"></div><details class="pick2"><summary>Pick from common apps</summary><div class="icons"></div></details><small class="sub">Or a name from <a href="https://dashboardicons.com" target="_blank" rel="noopener noreferrer">dashboardicons.com</a>, or a picture\'s web address. Empty shows the first letter</small>' +
      '<label>Check if it\'s up<select name="check"><option value="auto">Yes, by opening its address</option><option value="custom"' + (custom ? " selected" : "") + '>Yes, by another address</option><option value="off"' + (x.check === "off" && x.url ? " selected" : "") + ">No</option></select></label><div class=\"cu\"" + (custom ? "" : " hidden") + ">" + field("Address to check", "curl", custom ? x.check : "", 'placeholder="tcp://192.168.1.20:22" spellcheck="false"', "http://, https://, or tcp:// with a port") +
      '</div><p class="err" role="alert"></p><div class="acts"><button class="btn main">Save</button> <button type="button" class="btn quiet no">Cancel</button>' + (i < 0 ? "" : ' <button type="button" class="btn quiet del">Remove</button>') + "</div></form>";
    const f = $("form", m), close = () => { m.remove(); document.removeEventListener("keydown", k); if (back && back.isConnected) back.focus(); }, k = e => { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", k); f.check.onchange = () => { $(".cu", f).hidden = f.check.value !== "custom"; }; $(".no", f).onclick = close;
    // Fill in what we can work out, but never overwrite something typed by hand
    const typed = new Set(i < 0 ? [] : ["name", "icon", "desc", "group"]), preview = () => { $(".pv", f).innerHTML = icon({ name: f.name.value || "?", icon: f.icon.value.trim() }); $$(".icons button", f).forEach(b => b.setAttribute("aria-pressed", b.title === f.icon.dataset.n || b.dataset.n === f.icon.value.trim())); };
    const fill = a => { ["name", "icon", "desc", "group"].forEach(n => { if (a[n] && !typed.has(n)) f.elements[n].value = n === "group" ? Settings.place(a[n]) : a[n]; }); preview(); };
    ["name", "icon", "desc", "group"].forEach(n => f.elements[n].addEventListener("input", () => { if (f.elements[n].value.trim()) typed.add(n); else typed.delete(n); preview(); }));
    f.elements.name.addEventListener("input", () => { const v = f.elements.name.value.trim().toLowerCase(), a = v.length > 2 && Settings.s.apps.find(a => a.name.toLowerCase() === v || a.icon === v.replace(/\s+/g, "-")); if (a) fill({ ...a, name: "" }); });
    const say = $(".said", f), found = '<b>Filled in for you.</b> Check it, change what you like, and press Save';
    // Picked a container but no address yet: go and find its page
    const seek = async () => {
      const g = f.guest.value; if (!g || f.url.value.trim()) return; say.innerHTML = "Looking for its page...";
      let r; try { r = await api("/api/look-in", { guest: g }); } catch (e) { r = {}; }
      if (!f.isConnected || f.guest.value !== g) return;
      if (r.url && !f.url.value.trim()) { f.url.value = r.url; fill(r); say.innerHTML = chip("good", "Found it") + " " + found; } else if (!r.url) say.textContent = "Couldn't find a page in there. If it has one, type its address";
    };
    f.guest.onchange = () => { const h = Settings.s.hints[f.guest.value]; if (h) fill(h); seek(); };
    let asked = x.url;
    f.url.onchange = () => { if (f.url.value.trim() && f.url.value !== asked) $(".try", f).click(); }; // typed an address: check it without being asked
    $(".pick2", f).ontoggle = e => { const b = $(".icons", f); if (e.target.open && !b.childElementCount) { b.innerHTML = Settings.s.apps.map(a => '<button type="button" data-n="' + a.icon + '" title="' + esc(a.name) + '" aria-label="' + esc(a.name) + '">' + icon(a) + "</button>").join(""); preview(); } };
    $(".icons", f).onclick = e => { const b = e.target.closest("button"); if (b) { f.icon.value = b.dataset.n; typed.add("icon"); preview(); } };
    $(".try", f).onclick = e => busy(e.target, "Checking", async () => {
      say.textContent = ""; asked = f.url.value; const r = await api("/api/look", { url: f.url.value });
      f.url.value = asked = r.url; if (r.app) fill(r.app); if (r.guest && !f.guest.value) f.guest.value = r.guest;
      say.innerHTML = r.up ? chip("good", "It answers") + (r.app ? " Looks like " + esc(r.app.name) : "") : chip("warn", "No answer") + " Check the address and port. You can still save it";
    });
    const put = (l, w) => busy($("button.main", f), "Saving", async () => { await Settings.save({ tiles: l }, w); close(); Settings.redraw("tiles"); });
    f.onsubmit = e => {
      e.preventDefault(); const l = Settings.s.tiles.slice(), n = { id: x.id, name: f.elements.name.value, url: f.url.value, icon: f.icon.value.trim(), desc: f.desc.value, group: f.group.value, guest: f.guest.value, check: f.check.value === "custom" ? f.curl.value.trim() || "auto" : f.check.value };
      if (i < 0) l.push(n); else l[i] = n; put(l, i < 0 ? n.name + " added" : "Saved");
    };
    if (i >= 0) $(".del", f).onclick = () => put(Settings.s.tiles.filter((_, j) => j !== i), "Removed");
    document.body.appendChild(m); preview(); if (i < 0 && x.url) say.innerHTML = chip("good", "Found it") + " " + found; else if (i < 0 && x.guest) seek(); (x.name ? $(x.url ? "[name=name]" : "#eu", f) : $("#eu", f)).focus();
  },

  tabs(el) {
    const l = Settings.s.look, list = tabOrder(l).filter(t => t[0] !== "events" || D.events.on);
    el.innerHTML = '<p class="sub">The bar at the top of the dashboard. Drag the dots to change the order, and untick a tab to hide it. Changes save by themselves.</p><div class="list tabs">' + list.map(t => '<div class="row" data-tab="' + t[0] + '"><button type="button" class="grab" title="Drag to move" aria-label="Move ' + t[1] + '. Drag, or press the up and down arrow keys">' + DOTS + "</button>" +
      (t[0] === "home" || t[0] === "settings" ? "<span>" + t[1] + "<small>Always shown</small></span>" : "<span>" + tick_(t[1], "tab-" + t[0], !l.hide.includes(t[0])) + "</span>") + "</div>").join("") + '</div><p class="err" role="alert"></p><button type="button" class="btn usual">Back to the usual order</button>';
    const box = $(".tabs", el), store = async look_ => { try { await Settings.save({ look: { ...Settings.s.look, ...look_ } }); } catch (e) { toast(e.message, true); } Settings.redraw("tabs"); };
    const read = () => { const o = $$("[data-tab]", el).map(r => r.dataset.tab), usual = TABS.map(t => t[0]).filter(t => o.includes(t)); // the Events tab isn't in the list until it's turned on
      return { tabs: o.join() === usual.join() ? [] : o, hide: ["events", "server", "storage", "backups"].filter(t => { const i = $('[name="tab-' + t + '"]', el); return i ? !i.checked : l.hide.includes(t); }) }; };
    box.onchange = async e => { const n = e.target.name; await store(read()); $('[name="' + n + '"]', el).focus(); };
    $$(".grab", box).forEach(h => { const row = h.closest(".row"), id = row.dataset.tab; Settings.drag(h, row, [box], async keys => { await store(read()); if (keys) $('[data-tab="' + id + '"] .grab', el).focus(); }, () => Settings.redraw("tabs")); });
    $(".usual", el).onclick = () => store({ tabs: [], hide: [] });
  },
  look(el) {
    const themes = [["Slate", "#1e293b", "#338ced"], ["Black", "#0b0d10", "#3b9cff"], ["Graphite", "#26282c", "#2fa8a0"], ["Midnight", "#101a36", "#7c8cff"], ["Forest", "#14251d", "#2fb59a"], ["Plum", "#281d36", "#c084fc"], ["Coffee", "#2a211b", "#d98a5b"], ["Light", "#e9eef5", "#1f6fd0"], ["Sand", "#efe7da", "#22727a"]];
    const l = Settings.s.look, seg = (label, n, o) => "<fieldset><legend>" + label + '</legend><div class="seg">' + o.map(x => '<label><input type="radio" name="' + n + '" value="' + x[0] + '"' + (l[n] === x[0] ? " checked" : "") + "><span>" + x[1] + "</span></label>").join("") + "</div></fieldset>";
    el.innerHTML = '<form><p class="sub">Changes show right away and save by themselves.</p><h3>Colors</h3><div class="themes">' + themes.map((t, i) => '<button type="button" class="theme" data-t="' + i + '" aria-pressed="' + (t[1] === l.bg && t[2] === l.accent) + '"><i style="background:' + t[1] + '"><u style="background:' + palette({ bg: t[1], accent: t[2] }).accent + '"></u><u style="background:' + palette({ bg: t[1], accent: t[2] }).vars["--dim"] + '"></u></i><span>' + t[0] + "</span></button>").join("") + '</div><div class="own"><label><input type="color" name="bg" value="' + l.bg + '">Background</label><label><input type="color" name="accent" value="' + l.accent + '">Highlights</label></div><p class="sub">Pick any two colors. Text adjusts so it stays readable. Red, yellow and green also mean warnings here, so another highlight color works best.</p>' +
      seg("Tile size", "size", [["s", "Small"], ["m", "Medium"], ["l", "Large"]]) + seg("Page width", "width", [["normal", "Normal"], ["wide", "Wide"], ["full", "Full screen"]]) +
      "<fieldset><legend>Show on Home</legend>" + tick_("CPU and memory on each app", "stats", l.stats) + tick_("Descriptions under app names", "desc", l.desc) + tick_("A row of server numbers", "strip", l.strip) + (D.events.on ? tick_("The latest camera events", "events", l.events) : "") + '</fieldset><p class="sub">To move things around, go to <a href="#settings/tiles">Apps</a> for the Home page or <a href="#settings/tabs">Tabs</a> for the bar at the top.</p><p class="err" role="alert"></p><button type="button" class="btn reset">Back to the original look</button></form>';
    const f = $("form", el), read = () => ({ ...Settings.s.look, bg: f.bg.value, accent: f.accent.value, size: f.size.value, width: f.width.value, stats: f.stats.checked, desc: f.desc.checked, strip: f.strip.checked, events: f.events ? f.events.checked : l.events });
    const save = async (n, again) => { // one at a time, and the newest wins
      if (n.strip && !Settings.s.look.strip) n.order = ["*server"].concat(sections(Settings.s.tiles, Settings.s.cameras, Settings.s.look));
      look(n); const me = Settings.trying = {};
      try { await Settings.save({ look: n }); $(".err", f).textContent = ""; } catch (e) { $(".err", f).textContent = e.message; }
      if (Settings.trying === me) { Settings.trying = false; look(Settings.s.look); }
      $$(".theme", f).forEach((b, i) => b.setAttribute("aria-pressed", themes[i][1] === n.bg && themes[i][2] === n.accent)); draw(); if (again) Settings.redraw("look"); Settings.redraw("tiles");
    };
    $$("[type=color]", f).forEach(c => { c.oninput = () => { Settings.trying = Settings.trying || {}; look(read()); }; });
    f.onchange = () => save(read()); f.onsubmit = e => e.preventDefault();
    $$(".theme", f).forEach(b => { b.onclick = () => { const t = themes[+b.dataset.t]; f.bg.value = t[1]; f.accent.value = t[2]; save(read()); }; });
    $(".reset", f).onclick = () => save({ ...Settings.s.look, bg: "#1e293b", accent: "#338ced", size: "m", width: "normal", stats: true, desc: true, strip: false, events: true }, true);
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
      "<form><h3>Add a camera</h3>" + field("Name", "name", "", 'placeholder="Front door" maxlength="60" required') + field("Stream address", "src", "", 'placeholder="rtsp://" spellcheck="false" autocomplete="off" required', "Chrome plays H.264 everywhere. H.265 depends on your computer") + '<p class="err" role="alert"></p><button class="btn main">Add camera</button></form><h3>Recorded events</h3>' +
      (D.events.on ? "<p>" + chip("good", "Working") + " " + plural(D.events.count, "event") + " from " + plural(Object.keys(D.events.cams).length, "camera") + '. See the <a href="#events">Events</a> tab.</p><p class="sub">A camera gets its events when its stream address has the same name in it as its recordings folder, like cam1.</p>'
        : '<p class="sub">If you record with <a href="https://github.com/borexola/Neolink.NET" target="_blank" rel="noopener noreferrer">Neolink.NET</a>, this dashboard can play the clips. In the folder where you installed it, run these with your own recordings folder:</p><div class="code"><pre>echo "RECORDINGS=/path/to/recordings" >> .env\ndocker compose up -d</pre><button type="button" class="btn copy">Copy</button></div><p class="sub">The folder is only ever read, never changed.</p>');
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
    el.innerHTML = '<form class="n"><label>Dashboard name<input name="title" maxlength="40" value="' + esc(s.title) + '"></label>' + tick_("Let anyone on my network look without signing in<small>They still can't change settings</small>", "open", s.open_view) + '<p class="err" role="alert"></p><button class="btn main">Save</button></form><form class="p"><h3>Change password</h3><label>Current password<input type="password" name="old" autocomplete="current-password" required></label><label>New password<input type="password" name="new" minlength="8" autocomplete="new-password" required></label><p class="err" role="alert"></p><button class="btn">Change password</button></form><form class="o"><h3>Signed-in devices</h3><p class="sub"></p><p class="err" role="alert"></p><button class="btn one">Sign out</button> <button type="button" class="btn all" hidden>Sign out everywhere</button></form>';
    const n = $(".n", el), p = $(".p", el), o = $(".o", el);
    const out = (btn, all) => busy(btn, "Signing out", async () => { await api("/api/logout", { all }); D = null; location.hash = ""; await start(); });
    o.onsubmit = e => { e.preventDefault(); out($(".one", o), false); };
    $(".all", o).onclick = e => out(e.target, true);
    if (D.demo) o.remove();
    else api("/api/devices").then(d => {
      $(".sub", o).textContent = "This device stays signed in " + ({ close: "until you close the browser, for a day at most", always: "until you sign out" }[d.keep] || "until " + new Date(d.until * 1000).toLocaleString(undefined, { dateStyle: "long", timeStyle: "short" })) + ". " + (d.count > 1 ? d.count + " browsers are signed in, counting this one." : "No other browser is signed in.");
      $(".all", o).hidden = d.count < 2;
    }).catch(() => {});
    n.onsubmit = e => { e.preventDefault(); busy($("button", n), "Saving", () => Settings.save({ title: n.title.value, open_view: n.open.checked })); };
    p.onsubmit = e => { e.preventDefault(); busy($("button", p), "Changing", async () => { await api("/api/password", { old: p.old.value, password: p.elements.new.value }); p.reset(); toast("Password changed. Other browsers were signed out"); Settings.redraw("general"); }); };
  }
};
