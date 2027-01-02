"use strict";
// The pop-up for live cameras and recorded events, with zoom and arrows, and a wall that shows all cameras at once.
const Cameras = (function () {
  let bg = null, wall = null, timer = 0, list = [], at = 0, opt = {}, still = null, sound = true;
  try { sound = localStorage.getItem("sound") !== "off"; } catch (e) { /* not allowed to remember it */ }
  const PLAY = "\u25B6", PAUSE = "\u275A\u275A";
  const loud = on => { sound = on; try { localStorage.setItem("sound", on ? "on" : "off"); } catch (e) { /* then only until the page is closed */ } };
  const Z = { z: 1, l: 0, t: 0 };
  const src = c => "/cams/stream.html?src=" + encodeURIComponent(c.id) + "&mode=mse";
  const videoOf = f => { try { return f.contentDocument.querySelector("video"); } catch (e) { return null; } };
  const media = () => { if (!bg) return null; const f = $("iframe", bg); return f ? still || videoOf(f) : $(".stage > video, .stage > img", bg); };
  function tidy(f, live) { // no player buttons, never paused
    f.addEventListener("load", () => {
      try {
        const st = f.contentDocument.createElement("style");
        st.textContent = "html,body{overflow:hidden!important;margin:0;background:#000;touch-action:none} video,canvas{object-fit:contain;transform-origin:0 0} canvas{position:fixed;inset:0;width:100%;height:100%;background:#000} .mode{display:none!important}";
        f.contentDocument.head.appendChild(st);
        const v = videoOf(f); if (v && !(live && sound)) v.muted = true;
        if (live) live(f.contentDocument);
      } catch (e) { /* the player page didn't load */ }
    });
  }
  function keep(root) {
    clearInterval(timer);
    timer = setInterval(() => { $$("iframe", root).forEach(f => { const v = videoOf(f); if (v) { v.controls = false; if (!bg || still || !sound) v.muted = true; if (v.paused) v.play().catch(() => {}); } }); if (bg && Z.z > 1.001) paint(); if (bg && !opt.clips) buttons(); }, 700);
  }
  // The buttons of a live camera. Live video can't wait, so pausing freezes the picture and playing goes on with what's happening now
  function buttons() {
    const v = videoOf($("iframe", bg)), p = $(".play", bg), s = $(".snd", bg); face(p, still ? PLAY : PAUSE, still ? "Play" : "Pause");
    speaker(s, still ? !sound : !v || v.muted); $(".live", bg).textContent = still ? "\u275A\u275A PAUSED" : "\u25CF LIVE"; $(".live", bg).classList.toggle("held", !!still);
  }
  function hold() {
    const v = videoOf($("iframe", bg)); if (!v) return;
    if (still) { still.remove(); still = null; v.style.visibility = ""; if (sound) v.muted = false; if (v.paused) v.play().catch(() => {}); }
    else if (v.videoWidth) { still = v.ownerDocument.createElement("canvas"); still.width = v.videoWidth; still.height = v.videoHeight; still.getContext("2d").drawImage(v, 0, 0); v.ownerDocument.body.appendChild(still); v.style.visibility = "hidden"; v.muted = true; }
    paint(); buttons();
  }
  function paint() {
    const w = 1 / Z.z; Z.l = Math.min(Math.max(Z.l, 0), 1 - w); Z.t = Math.min(Math.max(Z.t, 0), 1 - w);
    const v = media(); if (!v) return;
    v.style.transform = Z.z > 1.001 ? "translate(" + (-Z.l * Z.z * 100).toFixed(3) + "%," + (-Z.t * Z.z * 100).toFixed(3) + "%) scale(" + Z.z.toFixed(4) + ")" : "none";
    $(".zoom", bg).textContent = Z.z.toFixed(1) + "\u00D7";
  }
  function zoom(f, px, py) {
    const n = Math.min(8, Math.max(1, Z.z * f)), ux = Z.l + px / Z.z, uy = Z.t + py / Z.z;
    Z.z = n; Z.l = ux - px / n; Z.t = uy - py / n; if (n <= 1.001) { Z.z = 1; Z.l = 0; Z.t = 0; } requestAnimationFrame(paint);
  }
  function wire(doc, box) { // doc hears the mouse and fingers, box is the picture's frame
    const live = !box; box = box || doc.documentElement;
    const pts = new Map(); let drag = null, pinch = null;
    const rel = (x, y) => { const r = box.getBoundingClientRect(); return [(x - r.left) / r.width, (y - r.top) / r.height]; };
    doc.addEventListener("wheel", e => { e.preventDefault(); const [x, y] = rel(e.clientX, e.clientY); zoom(Math.exp(-e.deltaY * 0.0015), x, y); }, { passive: false });
    doc.addEventListener("dblclick", e => { e.preventDefault(); const [x, y] = rel(e.clientX, e.clientY); zoom(Z.z > 1.01 ? 0.01 : 2.5, x, y); });
    if (live) { doc.addEventListener("click", e => { e.preventDefault(); e.stopPropagation(); }, true); doc.addEventListener("keydown", keys); }
    doc.addEventListener("pointerdown", e => {
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pts.size === 1) drag = { x: e.clientX, y: e.clientY, l: Z.l, t: Z.t };
      else if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, z: Z.z }; drag = null; }
    });
    doc.addEventListener("pointermove", e => {
      if (!pts.has(e.pointerId)) return; pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pinch && pts.size === 2) { const [a, b] = [...pts.values()], [x, y] = rel((a.x + b.x) / 2, (a.y + b.y) / 2); zoom(pinch.z * Math.hypot(a.x - b.x, a.y - b.y) / pinch.d / Z.z, x, y); return; }
      if (!drag || Z.z <= 1.001) return; const r = box.getBoundingClientRect();
      Z.l = drag.l - (e.clientX - drag.x) / r.width / Z.z; Z.t = drag.t - (e.clientY - drag.y) / r.height / Z.z; requestAnimationFrame(paint);
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach(n => doc.addEventListener(n, e => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; if (!pts.size) drag = null; }));
  }
  function keys(e) {
    if (e.key === "Escape") back();
    else if (bg && list.length > 1 && (e.key === "ArrowLeft" || e.key === "ArrowRight") && e.target.type !== "range") { e.preventDefault(); if (!e.repeat) step(e.key === "ArrowLeft" ? -1 : 1); }
    else if (e.key === " " && bg && !/^(BUTTON|INPUT)$/.test(e.target.tagName)) { e.preventDefault(); $(".play", bg).click(); }
  }
  // Live cameras go round in a circle. Events run from newest to oldest and stop at the ends
  function step(d) { const n = at + d; if (!opt.clips) open(list, (n + list.length) % list.length); else if (list[n]) open(list, n, opt); }
  // The phone's Back button closes the pop-up instead of leaving the dashboard
  function layer() { history.pushState({ pop: 1 }, ""); }
  function back() { if (history.state && history.state.pop) history.back(); else if (bg) close(); else closeWall(); }
  addEventListener("popstate", () => { if (bg) close(); else closeWall(); });
  function close() { if (!bg) return; const o = opt; bg.remove(); bg = still = null; opt = {}; clearInterval(timer); if (o.closed) o.closed(); if (wall) keep(wall); else document.removeEventListener("keydown", keys); }
  function closeWall() { if (!wall) return; if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); wall.remove(); wall = null; clearInterval(timer); document.removeEventListener("keydown", keys); document.documentElement.style.overflow = ""; }
  const face = (b, sign, label) => { if (b.title === label) return; b.textContent = sign; b.title = label; b.setAttribute("aria-label", label); };
  const speaker = (b, off) => face(b, off ? "\uD83D\uDD07 Sound off" : "\uD83D\uDD0A Sound on", off ? "Turn sound on" : "Turn sound off");
  const btn = (c, label, sign) => '<button type="button" class="sq ' + c + '" title="' + label + '" aria-label="' + label + '">' + sign + "</button>";
  const mins = s => { s = Math.max(0, Math.floor(s || 0)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
  function openClip(l, i, o) {
    const e = l[i], had = bg && document.activeElement && bg.contains(document.activeElement) ? document.activeElement.className : "";
    if (bg) bg.remove(); else layer(); still = null;
    list = l; at = i; opt = { ...o, clips: true }; Z.z = 1; Z.l = Z.t = 0; clearInterval(timer);
    bg = document.createElement("div"); bg.className = "modal"; bg.setAttribute("role", "dialog"); bg.setAttribute("aria-label", e.title);
    bg.innerHTML = '<div class="player"><div class="pbar">' + (i ? "" : '<span class="live">NEWEST</span>') + "<b>" + esc(e.title) + "<small>" + esc(e.when) + '</small></b><button type="button" class="btn fresh" hidden></button>' + btn("zo", "Zoom out", "\u2212") + '<span class="zoom">1.0\u00D7</span>' + btn("zi", "Zoom in", "+") + btn("x", "Close", "\u2715") +
      '</div><div class="view"><div class="stage">' + (e.clip ? '<video autoplay playsinline src="' + esc(e.clip) + '"' + (e.thumb ? ' poster="' + esc(e.thumb) + '"' : "") + "></video>" : '<img alt="' + esc(e.title) + '" src="' + esc(e.thumb) + '">') + '</div><p class="oops" hidden></p>' +
      (i ? btn("arrow prev", "Newer event", "\u2039") : "") + (l[i + 1] ? btn("arrow next", "Older event", "\u203A") : "") + "</div>" +
      '<div class="pbar cbar"' + (e.clip ? "" : " hidden") + ">" + btn("play", "Pause", PAUSE) + '<input type="range" min="0" max="1000" value="0" aria-label="Where you are in the clip"><span class="time">0:00 / ' + mins(e.sec) + "</span>" + btn("snd", "", "") + "</div></div>";
    const v = $("video", bg), stage = $(".stage", bg); wire(stage, stage);
    $(".x", bg).onclick = back; $(".zi", bg).onclick = () => zoom(1.5, 0.5, 0.5); $(".zo", bg).onclick = () => zoom(1 / 1.5, 0.5, 0.5); $(".fresh", bg).onclick = () => open(list, 0, opt);
    if (i) $(".prev", bg).onclick = () => step(-1); if (l[i + 1]) $(".next", bg).onclick = () => step(1);
    if (v) {
      const play = $(".play", bg), seek = $("[type=range]", bg), time = $(".time", bg), snd = $(".snd", bg); let held = false;
      const show = () => { face(play, v.paused ? PLAY : PAUSE, v.paused ? "Play" : "Pause"); };
      v.muted = !sound; const voice = () => speaker(snd, v.muted); voice();
      snd.onclick = () => { v.muted = !v.muted; loud(!v.muted); voice(); };
      play.onclick = () => { if (v.paused) v.play().catch(() => {}); else v.pause(); }; v.onplay = v.onpause = show;
      v.ontimeupdate = () => { if (!held && v.duration) seek.value = v.currentTime / v.duration * 1000; time.textContent = mins(v.currentTime) + " / " + mins(v.duration || e.sec); };
      seek.oninput = () => { held = true; if (v.duration) v.currentTime = seek.value / 1000 * v.duration; }; seek.onchange = () => { held = false; };
      v.onended = () => { show(); if (opt.ended) opt.ended(at); };
      v.onerror = () => { const p = $(".oops", bg); if (!p) return; p.hidden = false; p.innerHTML = 'This browser can\'t play this clip. <a href="' + esc(e.clip) + '" download>Download it</a>'; };
      v.play().catch(() => { if (!v.muted) { v.muted = true; voice(); v.play().catch(show); } else show(); }); // browsers can refuse sound until you've clicked something
    }
    bg.addEventListener("click", x => { if (x.target === bg) back(); });
    document.body.appendChild(bg); document.removeEventListener("keydown", keys); document.addEventListener("keydown", keys);
    (/next/.test(had) && $(".next", bg) || /prev/.test(had) && $(".prev", bg) || $(".x", bg)).focus();
    if (opt.shown) opt.shown(i);
  }
  // New events came in while the pop-up is open. l is the new list, extra how many were added at the front
  function grow(l, extra) {
    if (!bg || !opt.clips) return; const more = l.length > list.length + extra; at += extra; list = l;
    if (extra) { const b = $(".fresh", bg), n = (+b.dataset.n || 0) + extra; b.dataset.n = n; b.textContent = n + " new"; b.hidden = false; const tag = $(".live", bg); if (tag) tag.remove(); }
    if ((more || extra) && !$(at ? ".prev" : ".next", bg)) { const a = document.createElement("div"); a.innerHTML = at ? btn("arrow prev", "Newer event", "\u2039") : btn("arrow next", "Older event", "\u203A"); a.firstChild.onclick = () => step(at ? -1 : 1); $(".view", bg).appendChild(a.firstChild); }
    if (list[at + 1] && !$(".next", bg)) { const a = document.createElement("div"); a.innerHTML = btn("arrow next", "Older event", "\u203A"); a.firstChild.onclick = () => step(1); $(".view", bg).appendChild(a.firstChild); }
  }
  function open(l, i, o) {
    if (o && o.clips !== undefined || l[i].clip !== undefined) return openClip(l, i, o);
    if (bg) { bg.remove(); bg = null; } else layer(); still = null;
    opt = {}; list = l; at = i; Z.z = 1; Z.l = Z.t = 0; const more = l.length > 1;
    bg = document.createElement("div"); bg.className = "modal"; bg.setAttribute("role", "dialog"); bg.setAttribute("aria-label", l[i].name);
    bg.innerHTML = '<div class="player"><div class="pbar"><span class="live">\u25CF LIVE</span><b>' + esc(l[i].name) + (more ? " (" + (i + 1) + " of " + l.length + ")" : "") + "</b>" + btn("zo", "Zoom out", "\u2212") + '<span class="zoom">1.0\u00D7</span>' + btn("zi", "Zoom in", "+") + btn("x", "Close", "\u2715") +
      '</div><div class="view"><iframe allow="autoplay; fullscreen" title="' + esc(l[i].name) + '"></iframe>' + (more ? btn("arrow prev", "Previous", "\u2039") + btn("arrow next", "Next", "\u203A") : "") + '</div><div class="pbar cbar">' + btn("play", "Pause", PAUSE) + '<span class="gap"></span>' + btn("snd", "", "") + "</div></div>";
    const f = $("iframe", bg); tidy(f, wire); f.src = src(l[i]);
    $(".x", bg).onclick = back; $(".zi", bg).onclick = () => zoom(1.5, 0.5, 0.5); $(".zo", bg).onclick = () => zoom(1 / 1.5, 0.5, 0.5);
    if (more) { $(".prev", bg).onclick = () => step(-1); $(".next", bg).onclick = () => step(1); }
    speaker($(".snd", bg), !sound); $(".play", bg).onclick = hold;
    $(".snd", bg).onclick = () => { const v = videoOf(f); loud(still ? !sound : !v || v.muted); if (v && !still) { v.muted = !sound; if (v.paused) v.play().catch(() => {}); } buttons(); };
    bg.addEventListener("click", e => { if (e.target === bg) back(); });
    document.body.appendChild(bg); document.removeEventListener("keydown", keys); document.addEventListener("keydown", keys); $(".x", bg).focus(); keep(bg);
  }
  function showWall(l) {
    if (wall) closeWall(); else layer(); const cols = Math.ceil(Math.sqrt(l.length));
    wall = document.createElement("div"); wall.className = "wall"; wall.setAttribute("role", "dialog"); wall.setAttribute("aria-label", "All cameras");
    wall.innerHTML = '<div class="pbar"><span class="live">\u25CF LIVE</span><b>All cameras</b>' + btn("full", "Full screen", "\u26F6") + btn("x", "Close", "\u2715") + '</div><div class="wbody"><div class="wgrid" style="--c:' + cols + ";--r:" + Math.ceil(l.length / cols) + '"></div></div>';
    l.forEach((c, i) => {
      const d = document.createElement("div"); d.className = "cell"; d.innerHTML = '<iframe allow="autoplay" tabindex="-1" title="' + esc(c.name) + '"></iframe><button type="button"><span>' + esc(c.name) + "</span></button>";
      const f = $("iframe", d); tidy(f); f.src = src(c); $("button", d).onclick = () => open(l, i); $(".wgrid", wall).appendChild(d);
    });
    $(".x", wall).onclick = back;
    $(".full", wall).onclick = () => { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen().catch(() => {}); };
    document.addEventListener("keydown", keys); document.documentElement.style.overflow = "hidden"; document.body.appendChild(wall); $(".x", wall).focus(); keep(wall);
  }
  const shut = () => { if (bg || wall) history.replaceState(null, ""); close(); closeWall(); };
  return { open, shut, wall: showWall, grow, clips: () => !!bg && !!opt.clips, place: () => at };
})();
