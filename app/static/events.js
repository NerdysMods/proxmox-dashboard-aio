"use strict";
// Camera events: the tab, the row on Home, and what the pop-up plays. Newest first everywhere.
const Events = {
  cam: "", kind: "", list: [], more: false, newest: "", root: null, row: null, busy: false,
  words: { person: "Person", vehicle: "Vehicle", animal: "Animal", package: "Package", motion: "Motion" },
  title: e => (D.events.cams[e.cam] ? D.events.cams[e.cam].name : e.cam) + ": " + e.types.map(t => Events.words[t] || t[0].toUpperCase() + t.slice(1)).join(", "),
  when(t) { const d = new Date(t * 1000), now = new Date(D.now * 1000), same = d.toDateString() === now.toDateString(); return (same ? "" : day(t) + ", ") + clock(t) + (D.now - t < 86400 ? " \u00B7 " + ago(t) : ""); },
  // What the pop-up needs to know about each event
  items: l => l.map(e => ({ id: e.id, clip: e.clip, thumb: e.thumb, sec: e.sec, title: Events.title(e), when: Events.when(e.t) })),
  tile(e, attr) {
    return '<button type="button" class="ev" ' + attr + '="' + esc(e.id) + '">' + (e.thumb ? '<img alt="" loading="lazy" src="' + esc(e.thumb) + '">' : "") + '<span class="evt"><b>' + esc(e.types.map(t => Events.words[t] || t).join(", ")) + "</b><span>" + esc(D.events.cams[e.cam] ? D.events.cams[e.cam].name : e.cam) + '</span></span><span class="evw">' + esc(clock(e.t)) + (D.now - e.t < 86400 ? "<small>" + esc(ago(e.t)) + "</small>" : "") + "</span></button>";
  },
  rowHtml: () => '<div class="grid evs">' + D.events.latest.map(e => Events.tile(e, "data-event")).join("") + "</div>",
  ask: (cam, kind, before) => api("/api/events?cam=" + encodeURIComponent(cam) + "&type=" + encodeURIComponent(kind) + (before ? "&before=" + before : "")),

  // ---- the tab ----
  async open(root, pop) {
    Events.root = root; root.innerHTML = '<p class="wait">Loading</p>';
    try { await Events.reload(); } catch (e) { root.innerHTML = '<p class="wait">' + esc(e.message) + "</p>"; return; }
    if (tab() !== "events") return;
    Events.draw(); if (pop) Events.watch();
  },
  async reload() { const r = await Events.ask(Events.cam, Events.kind); Events.list = r.events; Events.more = r.more; Events.newest = D.events.newest; },
  draw() {
    const chip_ = (kind, v, name) => '<button type="button" class="btn' + (Events[kind] === v ? " on" : "") + '" aria-pressed="' + (Events[kind] === v) + '" data-f="' + kind + '" data-v="' + esc(v) + '">' + esc(name) + "</button>", cams = Object.entries(D.events.cams).sort((a, b) => a[1].name.localeCompare(b[1].name));
    let last = "", h = '<div class="top evh"><div><div class="pick">' + chip_("cam", "", "All cameras") + cams.map(c => chip_("cam", c[0], c[1].name)).join("") + '</div><div class="pick">' + chip_("kind", "", "Everything") + D.events.types.map(t => chip_("kind", t, Events.words[t])).join("") + '</div></div><button type="button" class="btn main watch"' + (Events.list.length ? "" : " hidden") + ">Watch newest</button></div>";
    Events.list.forEach(e => { const d = new Date(e.t * 1000).toDateString(); if (d !== last) { h += (last ? "</div>" : "") + "<h2>" + (d === new Date().toDateString() ? "Today" : d === new Date(Date.now() - 864e5).toDateString() ? "Yesterday" : esc(day(e.t))) + '</h2><div class="grid evs">'; last = d; } h += Events.tile(e, "data-ev"); });
    h += last ? "</div>" : '<div class="card empty"><b>Nothing here</b><p>No events match what you picked.</p></div>';
    if (Events.more) h += '<p class="evm"><button type="button" class="btn older">Show more</button></p>';
    const y = scrollY; reuse(Events.root, '<section class="sect evtab">' + h + "</section>"); scrollTo(0, y);
    $$("[data-f]", Events.root).forEach(b => { b.onclick = async () => { Events[b.dataset.f] = b.dataset.v; try { await Events.reload(); } catch (e) { return toast(e.message, true); } Events.draw(); const n = $$("[data-f]", Events.root).find(x => x.dataset.f === b.dataset.f && x.dataset.v === b.dataset.v); if (n) n.focus(); }; });
    $(".watch", Events.root).onclick = () => Events.watch();
    const o = $(".older", Events.root); if (o) o.onclick = () => busy(o, "Loading", async () => { await Events.older(); Events.draw(); });
    $$("[data-ev]", Events.root).forEach(b => { b.onclick = () => Events.watch(b.dataset.ev); });
  },
  async older() {
    if (!Events.more || Events.busy) return; Events.busy = true;
    try { const r = await Events.ask(Events.cam, Events.kind, Events.list[Events.list.length - 1].t); Events.list = Events.list.concat(r.events); Events.more = r.more; } finally { Events.busy = false; }
  },

  // ---- the pop-up ----
  watch(id) {
    const i = id ? Events.list.findIndex(e => e.id === id) : 0; if (i < 0 || !Events.list[i]) return;
    Cameras.open(Events.items(Events.list), i, { clips: true, closed: () => { if (tab() === "events" && Events.root && Events.root.isConnected) Events.draw(); },
      shown: async n => { if (Events.more && n > Events.list.length - 6) { try { await Events.older(); Cameras.grow(Events.items(Events.list), 0); } catch (e) { /* the arrow just stops here */ } } } });
  },
  // From the row on Home: open that one, with the arrows going through all events
  async fromHome(id) {
    Events.cam = Events.kind = ""; const row = D.events.latest;
    try { await Events.reload(); for (let n = 0; n < 4 && Events.more && !Events.list.some(e => e.id === id); n++) await Events.older(); } catch (e) { return toast(e.message, true); }
    if (!Events.list.some(e => e.id === id)) { Events.list = row; Events.more = false; }
    Events.watch(id);
  },
  // Called with every refresh of the page: is there a new event?
  async tick() {
    if (!D.events.on || !Events.newest || D.events.newest === Events.newest || Events.busy) return;
    const showing = Cameras.clips(), here = tab() === "events" && Events.root && Events.root.isConnected; if (!showing && !here) return;
    Events.busy = true;
    try {
      const r = await Events.ask(Events.cam, Events.kind), known = new Set(Events.list.map(e => e.id)), add = r.events.filter(e => !known.has(e.id) && (!Events.list.length || e.t > Events.list[0].t)); Events.newest = D.events.newest;
      if (!add.length) return;
      Events.list = add.concat(Events.list);
      if (showing && Cameras.clips()) {
        const first = Cameras.place() === 0, v = $(".modal video"); Cameras.grow(Events.items(Events.list), add.length);
        if (first && (!v || v.ended)) Events.watch(); // you were waiting at the newest one, so play the new one
        else if (first) { const now = Cameras.place(); v.onended = () => { if (Cameras.place() === now) Events.watch(); }; }
      } else Events.draw();
    } catch (e) { /* next time */ } finally { Events.busy = false; }
  }
};
