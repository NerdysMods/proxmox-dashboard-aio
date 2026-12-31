"use strict";
// Small helpers shared by the other scripts
const $ = (s, el) => (el || document).querySelector(s), $$ = (s, el) => [...(el || document).querySelectorAll(s)];
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
const num = (n, k) => n == null ? "-" : Number(n).toLocaleString("en-US", { maximumFractionDigits: k || 0 });
const GiB = 1073741824;
const mem = b => b >= 10 * GiB ? num(b / GiB) + " GB" : b >= GiB ? num(b / GiB, 1) + " GB" : num(b / 1048576) + " MB";
const size = b => b >= 1e12 ? num(b / 1e12, 1) + " TB" : b >= 1e10 ? num(b / 1e9) + " GB" : b >= 1e9 ? num(b / 1e9, 1) + " GB" : num(b / 1e6) + " MB";
const pct = (a, b) => b ? Math.min(100, 100 * a / b) : 0;
const plural = (n, w) => num(n) + " " + w + (n === 1 ? "" : "s");
const small = n => num(n, n < 10 ? 1 : 0);
const dur = s => s >= 86400 ? plural(Math.floor(s / 86400), "day") : s >= 3600 ? plural(Math.floor(s / 3600), "hour") : plural(Math.max(1, Math.floor(s / 60)), "minute");
const day = t => new Date(t * 1000).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
const clock = t => new Date(t * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
const chip = (kind, text) => '<span class="chip c-' + kind + '">' + ({ good: "\u2713", warn: "!", bad: "\u2715", off: "\u2013" })[kind] + " " + esc(text) + "</span>";
function bar(p, warn, bad, mark) {
  const c = bad != null && p >= bad ? "bad" : warn != null && p >= warn ? "warn" : "";
  return '<div class="meter"><i class="' + c + '" style="width:' + Math.max(p > 0 ? 1 : 0, Math.min(100, p)).toFixed(1) + '%"></i>' + (mark ? '<b style="left:' + mark + '%"></b>' : "") + "</div>";
}
async function api(path, body) {
  let r, j;
  try {
    r = await fetch(path, body === undefined ? { cache: "no-store" } : { method: "POST", headers: { "Content-Type": "application/json", "X-Dash": "1" }, body: JSON.stringify(body) });
    j = await r.json();
  } catch (e) { throw new Error("Can't reach the dashboard. Is it still running?"); }
  if (r.status === 401 && path !== "/api/login") { D = null; start(); }
  if (!r.ok) throw new Error(j.error || "Something went wrong");
  return j;
}
function toast(text, bad) {
  const t = $("#toast"); t.textContent = text; t.className = bad ? "show bad" : "show";
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.className = ""; }, bad ? 6000 : 3000);
}
// Runs a button's job once, shows it's busy, and says what went wrong next to it
async function busy(btn, words, job) {
  if (btn.disabled) return;
  const old = btn.textContent, box = btn.closest("form,.card,section") || document;
  const err = $(".err", box); if (err) err.textContent = "";
  btn.disabled = true; btn.textContent = words;
  try { await job(); } catch (e) { if (err) err.textContent = e.message; else toast(e.message, true); }
  btn.disabled = false; btn.textContent = old;
}
const iconUrl = n => /^https?:/.test(n) ? n : "https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/" + n + ".png";
function icon(t) {
  const letter = '<span class="ico letter">' + esc((t.name || "?").trim()[0].toUpperCase()) + "</span>";
  return t.icon ? '<img class="ico" alt="" loading="lazy" referrerpolicy="no-referrer" src="' + esc(iconUrl(t.icon)) + '" data-l="' + esc((t.name || "?").trim()[0].toUpperCase()) + '">' : letter;
}
document.addEventListener("error", e => { // no icon with that name (or no internet): show the first letter instead
  const i = e.target; if (!i.matches || !i.matches("img.ico")) return;
  const s = document.createElement("span"); s.className = "ico letter"; s.textContent = i.dataset.l; i.replaceWith(s);
}, true);

// ---- colors and layout ----
// People pick two colors. Everything else is worked out from them, so text stays readable on any background.
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), hex = c => "#" + c.map(v => Math.round(v).toString(16).padStart(2, "0")).join("");
const mix = (a, b, t) => { a = rgb(a); b = rgb(b); return hex(a.map((v, i) => v + (b[i] - v) * t)); };
const lum = h => { const c = rgb(h).map(v => (v /= 255) <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
const contrast = (a, b) => { a = lum(a); b = lum(b); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); };
const reach = (from, to, need, on) => { let c = from; for (let t = 0.05; t <= 1.001 && Math.min(...on.map(o => contrast(c, o))) < need; t += 0.05) c = mix(from, to, Math.min(1, t)); return c; };
const hue = h => { const [r, g, b] = rgb(h), x = Math.max(r, g, b), d = x - Math.min(r, g, b); return d < 24 ? null : (60 * (x === r ? (g - b) / d : x === g ? 2 + (b - r) / d : 4 + (r - g) / d) + 360) % 360; };
function palette(l) {
  const dark = contrast("#ffffff", l.bg) >= contrast("#000000", l.bg), end = dark ? "#ffffff" : "#000000";
  const mid = dark && contrast("#ffffff", mix(l.bg, "#ffffff", 0.11)) < 5; // on mid-tones a lighter card would wash the text out, so make it darker
  const card = dark ? mix(l.bg, mid ? "#000000" : "#ffffff", mid ? 0.12 : 0.05) : mix(l.bg, "#ffffff", 0.75), raised = dark ? mix(l.bg, mid ? "#000000" : "#ffffff", mid ? 0.2 : 0.06) : "#ffffff", on = [l.bg, card, raised];
  const ink = reach(dark ? "#e2e8f0" : "#1e293b", end, 7, on), dim = reach(mix(ink, l.bg, 0.3), end, 4.6, on), hu = hue(l.accent), warm = hu != null && (hu < 75 || hu > 330);
  let btn = l.accent, btnink = "#ffffff"; const deep = reach(btn, "#000000", 4.6, ["#ffffff"]);
  if (contrast(btn, "#ffffff") < 2.6) btnink = "#111111"; else btn = deep;
  return { dark, accent: reach(l.accent, end, 3.05, on), accent2: reach(warm ? "#338ced" : "#e76624", end, 3.05, on), vars: { "--bg": l.bg, "--fg": dark ? "255 255 255" : "15 23 42", "--ink": ink, "--dim": dim, "--card": mid ? "rgb(0 0 0 / .12)" : dark ? "rgb(255 255 255 / .05)" : "rgb(255 255 255 / .75)",
    "--field": dark ? "rgb(0 0 0 / .22)" : "rgb(15 23 42 / .05)", "--solid": dark ? mix(l.bg, "#000000", 0.4) : "#ffffff", "--raised": raised, "--link": reach(l.accent, end, 4.6, on.concat(dark && !mid ? mix(l.bg, "#ffffff", 0.11) : [])), "--btn": btn, "--btnink": btnink, "--err": reach("#dc3c3d", end, 4.6, on) } };
}
let LOOK = null, LOOKED = "";
function look(l) {
  const k = JSON.stringify(l); if (!l || k === LOOKED) return; LOOKED = k; LOOK = l;
  const p = palette(l), r = document.documentElement;
  Object.entries({ ...p.vars, "--accent": p.accent, "--accent2": p.accent2, "--tile": { s: "175px", m: "240px", l: "330px" }[l.size], "--page": { normal: "1320px", wide: "1800px", full: "none" }[l.width] }).forEach(x => r.style.setProperty(x[0], x[1]));
  r.style.colorScheme = p.dark ? "dark" : "light"; r.className = "sz-" + l.size;
  try { localStorage.setItem("look", k); } catch (e) { /* private window: it just loads a moment later */ }
}
try { look(JSON.parse(localStorage.getItem("look"))); } catch (e) { /* first visit */ }
const NAMED = { "*cameras": "Cameras", "*events": "Camera events", "*server": "Server numbers" };
// Section names from top to bottom. New ones go last, with the cameras after the apps
function sections(tiles, cams, l) {
  const evs = D && D.events.on && l.events, all = [...(l.strip ? ["*server"] : []), ...new Set(tiles.map(t => t.group)), ...(evs ? ["*events"] : []), ...(cams.length ? ["*cameras"] : [])], o = l.order.filter(x => all.includes(x));
  if (evs && !o.includes("*events") && o.includes("*cameras")) o.splice(o.indexOf("*cameras"), 0, "*events"); // events sit above the cameras until they're moved
  return o.concat(all.filter(x => !o.includes(x)));
}

let D = null, H = {}, node = "", drawn = "", misses = 0, timer = 0;
const TABS = [["home", "Home"], ["events", "Events"], ["server", "Server"], ["storage", "Storage"], ["backups", "Backups"], ["settings", "Settings"]];
// Tabs in the order picked in Settings. Ones added by a later version keep their usual spot
function tabOrder(l) {
  const o = TABS.filter(t => l.tabs.includes(t[0])).sort((a, b) => l.tabs.indexOf(a[0]) - l.tabs.indexOf(b[0]));
  TABS.forEach((t, i) => { if (!o.includes(t)) o.splice(i ? o.indexOf(TABS[i - 1]) + 1 : 0, 0, t); }); return o;
}
const tab = () => { const h = location.hash.slice(1).split("/")[0]; return TABS.some(t => t[0] === h) ? h : "home"; };
const ago = t => { const s = D.now - t; return s < 90 ? "just now" : dur(s) + " ago"; };
const card = (label, value, sub, extra) => '<div class="card"><div class="lab">' + esc(label) + '</div><div class="val">' + value + "</div>" + (extra || "") + '<div class="sub">' + esc(sub) + "</div></div>";
const sect = (title, body, note) => '<section class="sect"><h2>' + esc(title) + (note ? "<small>" + esc(note) + "</small>" : "") + "</h2>" + body + "</section>";
const many = () => D.snap.nodes.length > 1;

// ---- Home ----
function tileHtml(t) {
  const g = t.guest && D.snap.guests.find(x => x.id === t.guest), off = g && g.status !== "running";
  const st = off || t.status === "down" ? "down" : t.status === "up" || (t.status === "off" && g) ? "up" : t.status;
  const word = { up: "Up", down: off ? "Container is off" : "Down", checking: "Checking", off: "Not checked" }[st];
  const inner = icon(t) + '<span class="tx"><b>' + esc(t.name) + "</b>" + (t.desc && LOOK.desc ? "<span>" + esc(t.desc) + "</span>" : "") + '</span><i class="st s-' + st + '" title="' + word + '"></i><span class="vh">' + word + "</span>" +
    (g && !off && LOOK.stats ? '<span class="mini"><span>CPU ' + small(g.cpu) + "%</span><span>Memory " + mem(g.mem) + "</span></span>" : "");
  return t.url ? '<a class="tile' + (st === "down" ? " isdown" : "") + '" href="' + esc(t.url) + '" target="_blank" rel="noopener noreferrer">' + inner + "</a>" : '<div class="tile' + (st === "down" ? " isdown" : "") + '">' + inner + "</div>";
}
// How a camera is doing: events since midnight, and the last one
function camMini(c) {
  const e = D.events.on && LOOK.stats && Object.values(D.events.cams).find(x => x.id === c.id); if (!e) return "";
  const n = e.recent.filter(t => t * 1000 >= new Date().setHours(0, 0, 0, 0)).length;
  return '<span class="mini"><span>' + plural(n, "event") + " today</span>" + (e.last ? "<span>Last " + esc(D.now - e.last < 3600 ? ago(e.last).replace(" minutes", " min").replace(" minute", " min") : ago(e.last)) + "</span>" : "") + "</span>";
}
const camsHtml = () => '<div class="grid tiles"><button type="button" class="tile" data-wall>' + icon({ name: "All" }) + '<span class="tx"><b>All cameras</b>' + (LOOK.desc ? "<span>Watch them together</span>" : "") + "</span></button>" +
  D.cameras.map((c, i) => '<button type="button" class="tile" data-cam="' + i + '">' + icon({ name: c.name }) + '<span class="tx"><b>' + esc(c.name) + "</b>" + (LOOK.desc ? "<span>Live view</span>" : "") + "</span>" + camMini(c) + "</button>").join("") + "</div>";
function stripHtml() {
  const s = D.snap, up = s.nodes.filter(n => n.online); if (!up.length) return "";
  const sum = f => up.reduce((a, n) => a + f(n), 0), cpu = sum(n => n.cpu * n.cores) / (sum(n => n.cores) || 1), m = sum(n => n.mem), mm = sum(n => n.maxmem), st = s.storages.filter(x => x.active && x.total).map(x => ({ x, u: pct(x.used, x.total), lim: D.limits.storages[x.name] || D.limits.storage })).sort((a, b) => b.u - a.u)[0];
  const c = [card("CPU", num(cpu) + "%", "of " + plural(sum(n => n.cores), "thread"), bar(cpu, 85, 95)), card("Memory", num(pct(m, mm)) + "%", mem(m) + " of " + mem(mm), bar(pct(m, mm), 90, 95))];
  if (st) c.push(card("Fullest storage", num(st.u) + "%", st.x.name + ", " + size(st.x.total - st.x.used) + " free", bar(st.u, st.lim, Math.max(95, st.lim + 3))));
  c.push(s.net ? card("Internet", small(s.net.down) + " Mbps", "down, and " + small(s.net.up) + " Mbps up") : card("Running", num(s.guests.filter(g => g.status === "running").length), "of " + plural(s.guests.length, "container") + " and VMs"));
  return '<div class="grid g4">' + c.join("") + "</div>";
}
function homeHtml() {
  let h = sections(D.tiles, D.cameras, LOOK).map(g => {
    if (g === "*server") { const x = stripHtml(); return x ? sect("Server", x) : ""; }
    if (g === "*events") return sect("Camera events", Events.rowHtml());
    return sect(NAMED[g] || g, g === "*cameras" ? camsHtml() : '<div class="grid tiles">' + D.tiles.filter(t => t.group === g).map(tileHtml).join("") + "</div>");
  }).join("");
  if (!D.tiles.length) h += '<div class="card empty"><b>No apps here yet</b><p>' + (D.admin ? 'Let the dashboard find them, or add your own.</p><a class="btn main" href="#settings/tiles">Add apps</a>' : "Sign in to add some.</p>") + "</div>";
  else if (D.admin) h += '<div class="foot"><a class="btn quiet" href="#settings/tiles">+ Add or move apps</a><a class="btn quiet" href="#settings/look">Layout and colors</a></div>';
  return h;
}
function statusHtml() {
  if (misses > 2) return '<div class="box w"><b>! Lost contact with the dashboard. These numbers are old</b></div>';
  const p = D.problems;
  if (!p.length) return D.connected && !D.snap.t ? '<div class="box w"><b>Reading your server for the first time</b></div>' : D.connected || D.tiles.length ? '<div class="box"><b>\u2713 Everything looks good</b></div>' : "";
  return '<div class="box ' + (p.some(x => x.level === "bad") ? "b" : "w") + '"><b>' + plural(p.length, "problem") + " to look at</b>" + p.map(x => {
    const c = chip(x.level, x.level === "bad" ? "Problem" : "Warning") + "<span>" + esc(x.text) + "</span>";
    return x.tab === "home" ? "<div>" + c + "</div>" : '<a href="#' + x.tab + '">' + c + "<u>Show me</u></a>";
  }).join("") + "</div>";
}

// Containers and VMs that turned up and aren't on the dashboard yet
function newHtml() {
  const l = D.new || []; if (!l.length) return "";
  return '<div class="box w new"><b>! ' + (l.length === 1 ? "New app found" : l.length + " new apps found") + "</b><p>Would you like to add " + (l.length === 1 ? "it" : "them") + " to your dashboard?</p>" + l.slice(0, 3).map(n => "<div>" + icon(n) + "<span><b>" + esc(n.name) + "</b><small>" + esc((n.type === "lxc" ? "Container " : "VM ") + n.guest + ", " + n.in + (n.url ? " \u00B7 " + n.url.replace(/^https?:\/\//, "") : "")) + '</small></span><span class="yn"><button type="button" class="btn main" data-new="' + esc(n.guest) + '" aria-label="Add ' + esc(n.name) + '">Add it</button><button type="button" class="btn" data-skip="' + esc(n.guest) + '" aria-label="Don\'t add ' + esc(n.name) + '">No thanks</button></span></div>').join("") +
    (l.length > 3 ? '<p class="more"><a href="#settings/tiles">See all ' + l.length + '</a> <button type="button" class="btn quiet" data-skip="">No thanks to all of them</button></p>' : "") + "</div>";
}

// ---- Server ----
const needPve = () => '<div class="card empty"><b>Proxmox isn\'t connected</b><p>This page fills in by itself once it is.</p>' + (D.admin ? '<a class="btn main" href="#settings/proxmox">Connect Proxmox</a>' : "") + "</div>";
const waiting = () => '<div class="card empty"><b>Reading your server</b><p>The first look can take a minute.</p></div>';
function serverHtml() {
  const s = D.snap; if (!D.connected) return needPve(); if (!s.t) return waiting();
  let h = s.nodes.map(n => {
    if (!n.online) return sect(n.name, '<div class="card">' + chip("bad", "Offline") + "</div>");
    const mp = pct(n.mem, n.maxmem), x = s.sensors[n.name], c = [
      card("CPU", num(n.cpu) + "%", "of " + plural(n.cores, "thread") + (n.load != null ? ", load " + num(n.load, 1) : ""), bar(n.cpu, 85, 95)),
      card("Memory", num(mp) + "%", mem(n.mem) + " of " + mem(n.maxmem), bar(mp, 90, 95)),
      card("System disk", num(pct(n.root, n.maxroot)) + "%", size(n.root) + " of " + size(n.maxroot), bar(pct(n.root, n.maxroot), 85, 95)),
      card("Running for", dur(n.uptime), "Proxmox " + n.pve)];
    if (x && x.temp != null) c.push(card("CPU temperature", num(x.temp) + "\u00B0C", "Too hot at " + D.limits.temp + "\u00B0C", bar(x.temp, D.limits.temp, D.limits.temp + 8)));
    if (x && x.watts != null) c.push(card("Power", num(x.watts) + " W", x.inlet != null && x.exhaust != null ? "Air in " + num(x.inlet) + "\u00B0C, air out " + num(x.exhaust) + "\u00B0C" : "right now"));
    if (x && x.fans.length) c.push(card("Fans", num(x.fans.reduce((a, b) => a + b, 0) / x.fans.length) + " RPM", x.fans.filter(f => f > 0).length + " of " + x.fans.length + " turning"));
    if (s.net && n === s.nodes[0]) c.push(card("Internet", small(s.net.down) + " Mbps", "down, and " + small(s.net.up) + " Mbps up"));
    if (n.updates != null) c.push(card("Proxmox updates", n.updates ? num(n.updates) : "None", n.updates ? "waiting to be installed" : "Up to date"));
    return sect(many() ? n.name : "Server", '<div class="grid g4">' + c.join("") + "</div>");
  }).join("");
  const g = s.guests.slice().sort((a, b) => (b.status === "running") - (a.status === "running") || b.cpu - a.cpu || b.mem - a.mem);
  const rows = g.map(x => {
    const name = '<th scope="row"><i class="dot' + (x.status === "running" ? " on" : "") + '"></i>' + esc(x.name) + (many() ? "<small>" + esc(x.node) + "</small>" : "") + "</th>";
    if (x.status !== "running") return '<tr class="dim">' + name + '<td colspan="4">' + (x.status === "stopped" ? "Off" : esc(x.status)) + "</td></tr>";
    const dp = pct(x.disk, x.maxdisk);
    return "<tr>" + name + "<td>" + bar(x.cpu) + "<span>" + (x.cpu < 0.1 ? "0" : small(x.cpu)) + "%</span></td><td>" + bar(pct(x.mem, x.maxmem)) + "<span>" + mem(Math.min(x.mem, x.maxmem)) + " of " + mem(x.maxmem) + '</span></td><td class="hide">' +
      (x.type === "lxc" && x.disk ? bar(dp, 85, 95) + "<span>" + num(dp) + "% full</span>" : "<span>-</span>") + '</td><td class="hide">' + dur(x.uptime) + "</td></tr>";
  }).join("");
  return h + sect("Containers and VMs", rows ? '<div class="card wrap"><table><thead><tr><th>Name</th><th>CPU</th><th>Memory</th><th class="hide">Disk</th><th class="hide">Running for</th></tr></thead><tbody>' + rows + "</tbody></table></div>" : '<div class="card empty">None yet</div>',
    "busiest first. CPU is the share of the whole server. VMs often show all the memory they were given");
}

// ---- Storage ----
function storageHtml() {
  const s = D.snap; if (!D.connected) return needPve(); if (!s.t) return waiting();
  const st = s.storages.map(p => {
    const u = pct(p.used, p.total), lim = D.limits.storages[p.name] || D.limits.storage;
    return '<div class="card"><div class="top"><div><div class="name">' + esc(p.name) + '</div><div class="sub">' + esc((many() && !p.shared ? p.node + ", " : "") + p.type) + "</div></div>" + chip(p.active ? "good" : "bad", p.active ? "Online" : "Offline") + "</div>" +
      (p.active && p.total ? '<div class="val">' + num(u) + "% <small>full</small></div>" + bar(u, lim, Math.max(95, lim + 3), lim) + '<div class="sub hi">' + size(p.used) + " of " + size(p.total) + " used, " + size(p.total - p.used) + ' free</div><div class="sub">Warns at ' + lim + "%</div>" : "") + "</div>";
  }).join("");
  const pools = s.pools.map(p => {
    const good = p.health === "ONLINE" && !p.errors && !p.bad.length;
    return '<div class="card"><div class="top"><div class="name">' + esc(p.name) + (many() ? " <small>" + esc(p.node) + "</small>" : "") + "</div>" + chip(good ? "good" : "bad", good ? "Healthy" : p.health === "ONLINE" ? "Errors found" : p.health.toLowerCase()) + "</div>" +
      (p.bad.length ? '<div class="sub hi">Check: ' + esc(p.bad.join(", ")) + "</div>" : "") + '<div class="sub">' + (p.scrub ? "Last full check " + esc(p.scrub.when.replace(/ \d\d:\d\d:\d\d/, "")) + ": " + (p.scrub.errors ? plural(p.scrub.errors, "error") : "no errors") : "No finished full check yet") + "</div></div>";
  }).join("");
  const disks = s.disks.map(d => {
    const bad = /FAIL/.test(d.health), ok = /^(OK|PASSED)$/.test(d.health);
    return '<tr><th scope="row">' + esc(d.model || "Drive") + "<small>" + esc((many() ? d.node + " " : "") + d.dev.replace("/dev/", "")) + '</small></th><td>' + size(d.size) + '</td><td class="hide">' + esc({ hdd: "Hard drive", ssd: "SSD", nvme: "NVMe" }[d.type] || d.type) + '</td><td class="hide">' + (d.life == null ? "-" : num(d.life) + "%") + "</td><td>" + chip(bad ? "bad" : ok ? "good" : "off", bad ? "Failing" : ok ? "Healthy" : "Can't tell") + "</td></tr>";
  }).join("");
  return sect("Storage", '<div class="grid g3">' + st + "</div>", "the mark on each bar is where it starts to warn") + (pools ? sect("ZFS pools", '<div class="grid g3">' + pools + "</div>") : "") +
    (disks ? sect("Drives", '<div class="card wrap"><table><thead><tr><th>Drive</th><th>Size</th><th class="hide">Type</th><th class="hide">Life left</th><th>Health</th></tr></thead><tbody>' + disks + "</tbody></table></div>") : "");
}

// ---- Backups ----
function backupsHtml() {
  const s = D.snap; if (!D.connected) return needPve(); if (!s.t) return waiting();
  const max = D.limits.backup_days * 86400, skip = g => (D.guests[g.id] || {}).no_backup_ok, list = s.guests.filter(g => !skip(g));
  const okOf = g => (s.backups[g.id] || {}).ok, have = list.filter(okOf), fresh = have.filter(g => D.now - okOf(g).t <= max), newest = have.length ? Math.max(...have.map(g => okOf(g).t)) : 0;
  const fails = list.filter(g => (s.backups[g.id] || {}).last && !s.backups[g.id].last.ok).length;
  const rows = s.guests.map(g => {
    const b = s.backups[g.id] || {}, o = b.ok, f = b.last && !b.last.ok;
    const st = f ? chip("bad", "Last one failed") : !o ? chip(skip(g) ? "off" : "warn", skip(g) ? "Not needed" : "No backup") : D.now - o.t > max ? chip(skip(g) ? "off" : "warn", "Out of date") : chip("good", "OK");
    return "<tr" + (skip(g) ? ' class="dim"' : "") + '><th scope="row">' + esc(g.name) + "</th><td>" + (o ? day(o.t) + ' <span class="hide">' + clock(o.t) + "</span>" : "-") + '</td><td class="hide">' + (o ? ago(o.t) : "-") + '</td><td class="hide">' + (o && o.size ? size(o.size) : "-") + '</td><td class="hide">' + esc(o && o.where || "-") + "</td><td>" + st + (f && b.last.error ? '<div class="sub">' + esc(b.last.error) + "</div>" : "") + "</td></tr>";
  }).join("");
  return sect("Backups", '<div class="grid g3">' + card("Up to date", fresh.length + " <small>of " + list.length + "</small>", "backed up in the last " + plural(D.limits.backup_days, "day"), bar(pct(fresh.length, list.length))) +
    card("Newest backup", newest ? day(newest) : "None", newest ? ago(newest) : "Set some up in Proxmox under Datacenter, Backup") + card("Failed", num(fails), fails ? "Check the list below" : "The last run of each one worked") + "</div>") +
    sect("Every container and VM", '<div class="card wrap"><table><thead><tr><th>Name</th><th>Last good backup</th><th class="hide">How long ago</th><th class="hide">Size</th><th class="hide">Saved to</th><th>Status</th></tr></thead><tbody>' + rows + "</tbody></table></div>", "read from Proxmox's backup logs");
}

// ---- 24-hour graphs ----
function charts() {
  const BLUE = "var(--accent)", ORANGE = "var(--accent2)"; // the two graph colors follow the look
  const has = k => (H.rows || []).some(r => r[k] != null), c = [{ id: "cpu", title: "CPU", unit: "%", s: [["cpu", "CPU", BLUE]], lo: 0, hi: 100 }, { id: "mem", title: "Memory", unit: "%", s: [["mem", "Memory", BLUE]], lo: 0, hi: 100 }];
  c.push(has("down") ? { id: "net", title: "Internet", unit: " Mbps", s: [["down", "Download", BLUE], ["up", "Upload", ORANGE]], lo: 0 } : { id: "net", title: "Network", unit: " Mbps", s: [["in", "In", BLUE], ["out", "Out", ORANGE]], lo: 0 });
  if (has("temp")) c.push({ id: "temp", title: "CPU temperature", unit: "\u00B0C", s: [["temp", "Temperature", BLUE]], lo: 20, hi: 100, ref: [D.limits.temp, "Too hot"] });
  if (has("watts")) c.push({ id: "watts", title: "Power", unit: " W", s: [["watts", "Power", BLUE]], lo: 0 });
  return c;
}
function nice(m) { if (m <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(m))); return [1, 2, 4, 5, 10].map(x => x * p).find(x => x >= m * 0.999); }
function drawChart(box, c) {
  const W = box.clientWidth, h = 170, L = 44, R = 12, T = 10, B = 22, now = D.now, t0 = now - 86400;
  if (W < 80) return;
  const pts = (H.rows || []).filter(r => r.t >= t0 && c.s.some(s => r[s[0]] != null));
  if (pts.length < 3) { box.innerHTML = '<div class="empty">This graph will fill in over the next day.</div>'; return; }
  const hi = c.hi || nice(Math.max(...pts.map(r => Math.max(...c.s.map(s => r[s[0]] || 0))))), lo = c.lo;
  const x = t => L + (t - t0) / 86400 * (W - L - R), y = v => T + (1 - (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * (h - T - B);
  let g = "";
  for (let i = 0; i <= 4; i++) { const v = lo + (hi - lo) * i / 4; g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '" class="gl"/><text x="' + (L - 6) + '" y="' + (y(v) + 4) + '" text-anchor="end">' + num(v, hi < 4 ? 1 : 0) + "</text>"; }
  const step = W < 420 ? 6 : 4, first = new Date(t0 * 1000); first.setMinutes(0, 0, 0);
  for (let t = first.getTime() / 1000; t < now; t += 3600) {
    const d = new Date(t * 1000); if (t < t0 || d.getHours() % step || x(t) < L + 14 || x(t) > W - R - 14) continue;
    g += '<text x="' + x(t) + '" y="' + (h - 6) + '" text-anchor="middle">' + esc(d.toLocaleTimeString(undefined, { hour: "numeric" })) + "</text>";
  }
  if (c.ref) g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(c.ref[0]) + '" y2="' + y(c.ref[0]) + '" class="ref"/><text x="' + (W - R) + '" y="' + (y(c.ref[0]) - 5) + '" text-anchor="end">' + c.ref[1] + " " + c.ref[0] + c.unit + "</text>";
  c.s.forEach(s => {
    const runs = []; let last = null;
    pts.forEach(r => { if (r[s[0]] == null) return; if (last == null || r.t - last > 2000) runs.push([]); runs[runs.length - 1].push(r); last = r.t; });
    runs.forEach(r => {
      const p = r.map((q, i) => (i ? "L" : "M") + x(q.t).toFixed(1) + " " + y(q[s[0]]).toFixed(1)).join("");
      if (c.s.length === 1) g += '<path d="' + p + "L" + x(r[r.length - 1].t).toFixed(1) + " " + y(lo) + "L" + x(r[0].t).toFixed(1) + " " + y(lo) + 'Z" style="fill:' + s[2] + '" opacity=".1"/>';
      g += '<path d="' + p + '" fill="none" style="stroke:' + s[2] + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>';
    });
  });
  box.innerHTML = '<svg width="' + W + '" height="' + h + '" role="img" aria-label="' + esc(c.title) + ' over the last 24 hours">' + g + '<line class="cross" y1="' + T + '" y2="' + (h - B) + '" visibility="hidden"/></svg><div class="tip" hidden></div>';
  const cross = $(".cross", box), tip = $(".tip", box);
  box.onpointermove = e => {
    const px = e.clientX - box.getBoundingClientRect().left, t = t0 + (px - L) / (W - L - R) * 86400;
    const r = pts.reduce((a, b) => Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a), hx = x(r.t);
    cross.setAttribute("x1", hx); cross.setAttribute("x2", hx); cross.setAttribute("visibility", "visible");
    tip.innerHTML = "<b>" + clock(r.t) + "</b>" + c.s.filter(s => r[s[0]] != null).map(s => '<div><i style="background:' + s[2] + '"></i>' + s[1] + " " + small(r[s[0]]) + c.unit + "</div>").join("");
    tip.hidden = false; tip.style.left = Math.min(W - tip.offsetWidth - 4, Math.max(4, hx + (hx > W / 2 ? -tip.offsetWidth - 10 : 10))) + "px";
  };
  box.onpointerleave = () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; };
}
async function drawCharts() {
  const box = $("#charts"); if (!box) return;
  if (tab() !== "server" || !D.connected || !D.snap.nodes.length) { box.innerHTML = ""; H.key = ""; return; }
  const up = D.snap.nodes.filter(n => n.online).map(n => n.name); if (!up.includes(node)) node = up[0] || "";
  if (!node) { box.innerHTML = ""; return; }
  if (H.node !== node || Date.now() - (H.at || 0) > 120000) {
    const want = node, at = Date.now(); H.at = at;
    try { const rows = await api("/api/history?node=" + encodeURIComponent(want)); if (want !== node) return; H = { node: want, at, rows, key: "" }; } catch (e) { H = { node: want, at, rows: H.node === want ? H.rows : [] }; }
  }
  if (tab() !== "server" || !$("#charts")) return;
  const key = box.clientWidth + "|" + H.node + "|" + H.at; if (H.key === key && box.childElementCount) return;
  H.key = key; const list = charts();
  box.innerHTML = sect("Last 24 hours", (up.length > 1 ? '<div class="pick">' + up.map(n => '<button type="button" class="btn' + (n === node ? " on" : "") + '" data-node="' + esc(n) + '">' + esc(n) + "</button>").join("") + "</div>" : "") + '<div class="grid g2">' + list.map(c => {
    const v = (H.rows || []).map(r => r[c.s[0][0]]).filter(n => n != null);
    return '<div class="card"><div class="top"><div class="name">' + c.title + '</div><div class="sub">' + (c.s.length > 1 ? c.s.map(s => '<span class="key"><i style="background:' + s[2] + '"></i>' + s[1] + "</span>").join("") : v.length > 2 ? "Low " + num(Math.min(...v)) + ", high " + num(Math.max(...v)) + c.unit : "") + '</div></div><div class="chart" data-c="' + c.id + '"></div></div>';
  }).join("") + "</div>", "each point is a 5-minute average");
  $$(".chart", box).forEach(b => drawChart(b, list.find(c => c.id === b.dataset.c)));
}

// ---- the page ----
// Put new content in place, but keep pictures that are already loaded, so they don't flicker
function reuse(el, html) {
  const old = new Map($$("img", el).filter(i => i.complete && i.naturalWidth).map(i => [i.getAttribute("src") + i.className, i])); el.innerHTML = html;
  $$("img", el).forEach(i => { const k = i.getAttribute("src") + i.className, o = old.get(k); if (o) { i.replaceWith(o); old.delete(k); } });
}
function shell() {
  $("#app").innerHTML = '<header><h1></h1><nav aria-label="Pages"></nav><div class="right"><span id="clock"></span><span id="who"></span></div></header><div id="new" role="status"></div><div id="status"></div><main id="main" tabindex="-1"></main><div id="charts"></div><footer></footer>';
  drawn = "";
}
function draw() {
  if (!D) return;
  if (!$("#main")) shell();
  const t = tab() === "settings" && !D.admin || tab() === "events" && !D.events.on ? "home" : tab();
  document.title = (D.problems.length ? "(" + D.problems.length + ") " : "") + D.title;
  $("header h1").textContent = D.title;
  $("footer").innerHTML = "Version " + esc(D.version) + ' \u00B7 <a href="https://github.com/NerdysMods/proxmox-dashboard-aio/blob/main/CHANGELOG.md" target="_blank" rel="noopener noreferrer">What\'s new</a>';
  const nav = tabOrder(LOOK).filter(x => (x[0] !== "settings" || D.admin) && !LOOK.hide.includes(x[0]) && (x[0] !== "events" || D.events.on)).map(x => {
    const mine = D.problems.filter(p => p.tab === x[0] && x[0] !== "home");
    return '<a href="#' + (x[0] === "home" ? "" : x[0]) + '"' + (x[0] === t ? ' aria-current="page"' : "") + ">" + x[1] + (mine.length ? '<em class="' + (mine.some(p => p.level === "bad") ? "bad" : "") + '" title="' + plural(mine.length, "problem") + '">' + mine.length + "</em>" : "") + "</a>";
  }).join("");
  if ($("nav").dataset.h !== nav) { $("nav").innerHTML = nav; $("nav").dataset.h = nav; }
  const who = D.demo ? "Demo" : D.admin ? '<button type="button" class="btn quiet" id="out">Sign out</button>' : '<button type="button" class="btn quiet" id="in">Sign in</button>';
  if ($("#who").dataset.h !== who) { $("#who").innerHTML = who; $("#who").dataset.h = who; }
  tick();
  const fresh = t === "settings" ? "" : newHtml(); if ($("#new").dataset.h !== fresh) { $("#new").innerHTML = fresh; $("#new").dataset.h = fresh; }
  const key = t + "|" + misses + "|" + location.hash + "|" + JSON.stringify([{ ...D.snap, t: !!D.snap.t }, D.problems, D.tiles, D.cameras, D.guests, D.limits, D.notes, D.look, D.events, Math.floor(D.now / 60)]);
  if (t === "settings") { if (!drawn.startsWith("settings")) { drawn = "settings"; $("#status").innerHTML = ""; $("#charts").innerHTML = ""; Settings.open($("#main")); } return; }
  if (t === "events") { if (drawn !== "events") { drawn = "events"; $("#status").innerHTML = ""; $("#charts").innerHTML = ""; Events.open($("#main")); } else Events.tick(); return; }
  Events.tick();
  if (key !== drawn) {
    drawn = key;
    $("#status").innerHTML = (t === "home" ? statusHtml() : "") + (D.notes || []).map(n => '<div class="box w"><b>! ' + esc(n) + "</b></div>").join("");
    reuse($("#main"), { home: homeHtml, server: serverHtml, storage: storageHtml, backups: backupsHtml }[t]());
  }
  drawCharts();
}
function tick() { const c = $("#clock"); if (c) c.textContent = new Date().toLocaleString(undefined, { dateStyle: "long", timeStyle: "short" }); }
async function load() {
  try { D = await api("/api/data"); misses = 0; } catch (e) { misses++; }
  if (D) { if (!Settings.trying) look(D.look); draw(); }
}
// How long this browser stays signed in. The last choice is offered again next time
const KEEP = { close: "Until I close the browser", day: "1 day", week: "1 week", month: "30 days", always: "Unlimited, until I sign out" };
function signIn() {
  let last = "month"; try { last = localStorage.keep || last; } catch (e) { /* private window */ }
  Cameras.shut();
  $("#app").innerHTML = '<form class="gate card" id="login"><h1>Sign in</h1><label>Password<input type="password" name="p" autocomplete="current-password" required autofocus></label><label>Remember me on this device<select name="keep">' + Object.keys(KEEP).map(k => '<option value="' + k + '"' + (k === last ? " selected" : "") + ">" + KEEP[k] + "</option>").join("") + '</select></label><p class="err" role="alert"></p><button class="btn main">Sign in</button></form>';
  $("#login input").focus();
  $("#login").addEventListener("submit", e => { e.preventDefault(); busy($("#login button"), "Signing in", async () => { const keep = e.target.keep.value; await api("/api/login", { password: e.target.p.value, keep }); try { localStorage.keep = keep; } catch (x) { /* private window */ } await start(); }); });
}
async function start() {
  clearInterval(timer);
  let s; try { s = await api("/api/state"); } catch (e) { $("#app").innerHTML = '<p class="wait">' + esc(e.message) + "</p>"; setTimeout(start, 5000); return; }
  look(s.look);
  if (!s.setup) return Setup.begin();
  if (!s.view) return signIn();
  await load(); timer = setInterval(load, 10000);
}
document.addEventListener("click", e => {
  const t = e.target.closest("button,a"); if (!t) return;
  if (t.id === "in") signIn();
  else if (t.id === "out") api("/api/logout", {}).then(() => { D = null; location.hash = ""; start(); }).catch(x => toast(x.message, true));
  else if (t.dataset.new) busy(t, "Opening", async () => { const n = D.new.find(x => x.guest === t.dataset.new); Settings.s = await api("/api/settings"); if (n) Settings.edit({ name: n.name, url: n.url, icon: n.icon, desc: n.desc, group: n.group, check: "auto", guest: n.guest }, -1); }).catch(() => {});
  else if (t.dataset.skip !== undefined) busy(t, "OK", async () => { await api("/api/settings", { skip: t.dataset.skip ? [t.dataset.skip] : D.new.map(x => x.guest) }); toast("OK. You can still add it later in Settings, under Apps"); await load(); });
  else if (t.dataset.node) { node = t.dataset.node; H.key = ""; drawCharts(); }
  else if (t.dataset.wall !== undefined) Cameras.wall(D.cameras);
  else if (t.dataset.cam) Cameras.open(D.cameras, +t.dataset.cam);
  else if (t.dataset.event) Events.fromHome(t.dataset.event);
});
window.addEventListener("hashchange", () => { window.scrollTo(0, 0); if (D && !(tab() === "settings" && drawn.startsWith("settings"))) draw(); else if (D) Settings.jump(); });
window.addEventListener("resize", () => { clearTimeout(window.rz); window.rz = setTimeout(() => D && drawCharts(), 200); });
setInterval(tick, 5000);
start();
