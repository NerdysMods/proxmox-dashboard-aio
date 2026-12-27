"use strict";
// Live cameras: a pop-up with zoom and arrows, and a wall that shows all of them at once.
const Cameras = (function () {
  let bg = null, wall = null, timer = 0, list = [], at = 0;
  const Z = { z: 1, l: 0, t: 0 };
  const src = c => "/cams/stream.html?src=" + encodeURIComponent(c.id) + "&mode=mse";
  const videoOf = f => { try { return f.contentDocument.querySelector("video"); } catch (e) { return null; } };
  function tidy(f, live) { // no player buttons, never paused
    f.addEventListener("load", () => {
      try {
        const st = f.contentDocument.createElement("style");
        st.textContent = "html,body{overflow:hidden!important;margin:0;background:#000;touch-action:none} video{object-fit:contain;transform-origin:0 0} .mode{display:none!important}";
        f.contentDocument.head.appendChild(st);
        if (live) live(f.contentDocument);
      } catch (e) { /* the player page didn't load */ }
    });
  }
  function keep(root) {
    clearInterval(timer);
    timer = setInterval(() => { $$("iframe", root).forEach(f => { const v = videoOf(f); if (v) { v.controls = false; if (wall) v.muted = true; if (v.paused) v.play().catch(() => {}); } }); if (bg && Z.z > 1.001) paint(); }, 700);
  }
  function paint() {
    const w = 1 / Z.z; Z.l = Math.min(Math.max(Z.l, 0), 1 - w); Z.t = Math.min(Math.max(Z.t, 0), 1 - w);
    const v = bg && videoOf($("iframe", bg)); if (!v) return;
    v.style.transform = Z.z > 1.001 ? "translate(" + (-Z.l * Z.z * 100).toFixed(3) + "%," + (-Z.t * Z.z * 100).toFixed(3) + "%) scale(" + Z.z.toFixed(4) + ")" : "none";
    $(".zoom", bg).textContent = Z.z.toFixed(1) + "\u00D7";
  }
  function zoom(f, px, py) {
    const n = Math.min(8, Math.max(1, Z.z * f)), ux = Z.l + px / Z.z, uy = Z.t + py / Z.z;
    Z.z = n; Z.l = ux - px / n; Z.t = uy - py / n; if (n <= 1.001) { Z.z = 1; Z.l = 0; Z.t = 0; } requestAnimationFrame(paint);
  }
  function wire(doc) {
    const pts = new Map(); let drag = null, pinch = null;
    const rel = (x, y) => { const r = doc.documentElement.getBoundingClientRect(); return [(x - r.left) / r.width, (y - r.top) / r.height]; };
    doc.addEventListener("wheel", e => { e.preventDefault(); const [x, y] = rel(e.clientX, e.clientY); zoom(Math.exp(-e.deltaY * 0.0015), x, y); }, { passive: false });
    doc.addEventListener("dblclick", e => { e.preventDefault(); const [x, y] = rel(e.clientX, e.clientY); zoom(Z.z > 1.01 ? 0.01 : 2.5, x, y); });
    doc.addEventListener("click", e => { e.preventDefault(); e.stopPropagation(); }, true);
    doc.addEventListener("keydown", keys);
    doc.addEventListener("pointerdown", e => {
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pts.size === 1) drag = { x: e.clientX, y: e.clientY, l: Z.l, t: Z.t };
      else if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, z: Z.z }; drag = null; }
    });
    doc.addEventListener("pointermove", e => {
      if (!pts.has(e.pointerId)) return; pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pinch && pts.size === 2) { const [a, b] = [...pts.values()], [x, y] = rel((a.x + b.x) / 2, (a.y + b.y) / 2); zoom(pinch.z * Math.hypot(a.x - b.x, a.y - b.y) / pinch.d / Z.z, x, y); return; }
      if (!drag || Z.z <= 1.001) return; const r = doc.documentElement.getBoundingClientRect();
      Z.l = drag.l - (e.clientX - drag.x) / r.width / Z.z; Z.t = drag.t - (e.clientY - drag.y) / r.height / Z.z; requestAnimationFrame(paint);
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach(n => doc.addEventListener(n, e => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; if (!pts.size) drag = null; }));
  }
  function keys(e) {
    if (e.key === "Escape") { if (bg) close(); else closeWall(); }
    else if (bg && list.length > 1 && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); step(e.key === "ArrowLeft" ? -1 : 1); }
  }
  const step = d => open(list, (at + d + list.length) % list.length);
  function close() { if (!bg) return; bg.remove(); bg = null; clearInterval(timer); if (wall) keep(wall); else document.removeEventListener("keydown", keys); }
  function closeWall() { if (!wall) return; if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); wall.remove(); wall = null; clearInterval(timer); document.removeEventListener("keydown", keys); document.documentElement.style.overflow = ""; }
  const btn = (c, label, sign) => '<button type="button" class="sq ' + c + '" title="' + label + '" aria-label="' + label + '">' + sign + "</button>";
  function open(l, i) {
    if (bg) { bg.remove(); bg = null; }
    list = l; at = i; Z.z = 1; Z.l = Z.t = 0; const more = l.length > 1;
    bg = document.createElement("div"); bg.className = "modal"; bg.setAttribute("role", "dialog"); bg.setAttribute("aria-label", l[i].name);
    bg.innerHTML = '<div class="player"><div class="pbar"><span class="live">\u25CF LIVE</span><b>' + esc(l[i].name) + (more ? " (" + (i + 1) + " of " + l.length + ")" : "") + "</b>" + btn("zo", "Zoom out", "\u2212") + '<span class="zoom">1.0\u00D7</span>' + btn("zi", "Zoom in", "+") + btn("x", "Close", "\u2715") +
      '</div><div class="view"><iframe allow="autoplay; fullscreen" title="' + esc(l[i].name) + '"></iframe>' + (more ? btn("arrow prev", "Previous", "\u2039") + btn("arrow next", "Next", "\u203A") : "") + "</div></div>";
    const f = $("iframe", bg); tidy(f, wire); f.src = src(l[i]);
    $(".x", bg).onclick = close; $(".zi", bg).onclick = () => zoom(1.5, 0.5, 0.5); $(".zo", bg).onclick = () => zoom(1 / 1.5, 0.5, 0.5);
    if (more) { $(".prev", bg).onclick = () => step(-1); $(".next", bg).onclick = () => step(1); }
    bg.addEventListener("click", e => { if (e.target === bg) close(); });
    document.body.appendChild(bg); document.removeEventListener("keydown", keys); document.addEventListener("keydown", keys); $(".x", bg).focus(); keep(bg);
  }
  function showWall(l) {
    closeWall(); const cols = Math.ceil(Math.sqrt(l.length));
    wall = document.createElement("div"); wall.className = "wall"; wall.setAttribute("role", "dialog"); wall.setAttribute("aria-label", "All cameras");
    wall.innerHTML = '<div class="pbar"><span class="live">\u25CF LIVE</span><b>All cameras</b>' + btn("full", "Full screen", "\u26F6") + btn("x", "Close", "\u2715") + '</div><div class="wbody"><div class="wgrid" style="--c:' + cols + ";--r:" + Math.ceil(l.length / cols) + '"></div></div>';
    l.forEach((c, i) => {
      const d = document.createElement("div"); d.className = "cell"; d.innerHTML = '<iframe allow="autoplay" tabindex="-1" title="' + esc(c.name) + '"></iframe><button type="button"><span>' + esc(c.name) + "</span></button>";
      const f = $("iframe", d); tidy(f); f.src = src(c); $("button", d).onclick = () => open(l, i); $(".wgrid", wall).appendChild(d);
    });
    $(".x", wall).onclick = closeWall;
    $(".full", wall).onclick = () => { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen().catch(() => {}); };
    document.addEventListener("keydown", keys); document.documentElement.style.overflow = "hidden"; document.body.appendChild(wall); $(".x", wall).focus(); keep(wall);
  }
  return { open, wall: showWall };
})();
