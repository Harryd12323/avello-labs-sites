/* Curved carousel: pictures sit around a big tilted cylinder (CSS 3D transforms). Drag, swipe, the arrow
   buttons or the arrow keys turn it; tapping the front picture opens it larger. One transform changes per frame.
   Markup: .fx-cc > ul.fx-cc-list > li > img + span (the title). Mini mode turns slowly on its own.
   Plain version: the list as a normal grid. */
FX.effects["curved-carousel"] = function (root, FX) {
  "use strict";
  var list = root.querySelector(".fx-cc-list");
  if (FX.plain || !list) return;
  var mini = FX.mini(root), el = FX.el;
  var items = [].slice.call(list.children).map(function (li) {
    var im = li.querySelector("img"), s = li.querySelector("span");
    return { src: FX.pic(im.getAttribute("src")), alt: im.alt, title: s ? s.textContent : "" };
  });
  if (items.length < 3) return;

  var stage = el("div", "fx-cc-stage"), tilt = el("div", "fx-cc-tilt"), ring = el("div", "fx-cc-ring");
  var n = Math.max(items.length, 8), step = 360 / n, panels = [];
  for (var p = 0; p < n; p++) {
    var it = items[p % items.length], real = p < items.length && !mini;
    var b = el(real ? "button" : "div", "fx-cc-panel"), im = el("img");
    if (real) b.type = "button";
    im.src = it.src; im.alt = real ? it.alt : ""; im.decoding = "async"; im.draggable = false;
    b.appendChild(im);
    if (it.title) b.appendChild(el("span", null, it.title));
    if (!real) b.setAttribute("aria-hidden", "true");
    b._slot = p;
    ring.appendChild(b); panels.push(b);
  }
  tilt.appendChild(ring); stage.appendChild(tilt);
  root.insertBefore(stage, list);

  var now, prev, next;
  if (!mini) {
    var controls = el("div", "fx-cc-controls");
    prev = el("button", "fx-cc-arrow"); next = el("button", "fx-cc-arrow"); now = el("p", "fx-cc-now");
    prev.type = next.type = "button";
    prev.textContent = "←"; next.textContent = "→";
    prev.setAttribute("aria-label", "Previous"); next.setAttribute("aria-label", "Next");
    now.setAttribute("aria-live", "polite");
    controls.appendChild(prev); controls.appendChild(now); controls.appendChild(next);
    root.insertBefore(controls, list);
    stage.tabIndex = 0;
    stage.setAttribute("role", "group");
    stage.setAttribute("aria-label", root.getAttribute("data-label") || "Picture carousel. Use the left and right arrow keys.");
  }
  root.classList.add("is-live");

  var radius = 300, degPerPx = 0.1, offset = 0, target = 0, lastAngle = null, front = -1;
  function layout() {
    var cw = root.clientWidth;
    if (!cw) return;
    var w = FX.clamp(cw * (mini ? 0.4 : 0.5), 96, 300), gap = mini ? 10 : 18;
    root.style.setProperty("--fx-pw", w.toFixed(0) + "px");
    root.style.setProperty("--fx-ph", (w * 1.25).toFixed(0) + "px");
    radius = ((w + gap) / 2) / Math.tan(Math.PI / n);
    degPerPx = (180 / Math.PI) / radius;         // the front picture follows the finger
    panels.forEach(function (b, i) { b.style.transform = "rotateY(" + (i * step) + "deg) translateZ(" + radius.toFixed(1) + "px)"; });
    lastAngle = null; render();
  }
  function render() {
    if (offset !== lastAngle) {
      lastAngle = offset;
      ring.style.transform = "translateZ(" + (-radius).toFixed(1) + "px) rotateY(" + offset.toFixed(3) + "deg)";
      // Hide the far side ourselves too (backface-visibility alone is not always honoured).
      for (var i = 0; i < n; i++) {
        var rel = (((i * step + offset) % 360) + 540) % 360 - 180, back = Math.abs(rel) > 92;
        if (back !== panels[i]._back) { panels[i]._back = back; panels[i].style.visibility = back ? "hidden" : ""; }
      }
    }
    var fr = ((Math.round(-offset / step) % n) + n) % n;
    if (fr !== front) {
      front = fr;
      if (now) now.textContent = (items[fr % items.length].title || "") + "  ·  " + ((fr % items.length) + 1) + " / " + items.length;
    }
  }

  var drifting = mini || root.hasAttribute("data-autoplay");   // turns slowly until someone takes over
  var loop = FX.loop(root, function (dt) {
    if (drifting) { offset -= dt * (mini ? 0.014 : 0.008); target = offset; render(); return; }
    offset += (target - offset) * (1 - Math.pow(0.86, dt / 16.7));   // smooth follow, the same at 60 or 120 Hz
    var settled = Math.abs(target - offset) < 0.02;
    if (settled) offset = target;
    render();
    if (settled) return false;
  });
  function snap(t) { return Math.round(t / step) * step; }
  function go(dir) { drifting = false; target = snap(target) - dir * step; loop.kick(); }
  function bringToFront(slot) {
    drifting = false;
    var d = ((-slot * step - target) % 360 + 540) % 360 - 180;       // the shortest way round
    target += d; loop.kick();
  }

  if ("ResizeObserver" in window) new ResizeObserver(layout).observe(root);
  else window.addEventListener("resize", layout, { passive: true });
  layout();
  if (mini) return;

  /* ---- The pop-up ---- */
  var dlg = el("dialog", "fx-cc-dialog"), dImg = el("img"), dTitle = el("p", "fx-cc-d-title"), dClose = el("button", "fx-cc-d-close", "Close");
  dClose.type = "button";
  dlg.appendChild(dImg); dlg.appendChild(dTitle); dlg.appendChild(dClose);
  root.appendChild(dlg);
  function openItem(i) {
    if (!dlg.showModal) return;
    dImg.src = items[i].src; dImg.alt = items[i].alt; dTitle.textContent = items[i].title;
    dlg.showModal();
  }
  dClose.addEventListener("click", function () { dlg.close(); });
  dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });   // a tap outside the box

  prev.addEventListener("click", function () { go(-1); });
  next.addEventListener("click", function () { go(1); });
  stage.addEventListener("keydown", function (e) {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); go(e.key === "ArrowRight" ? 1 : -1); }
  });
  panels.forEach(function (b, i) {
    if (i < items.length) b.addEventListener("focus", function () { if (!ptr.down) bringToFront(i); });
  });

  /* Drag and swipe (pointer events cover mouse, touch and pen). Up and down swipes still scroll the page. */
  var ptr = { down: false, dragging: false, dragged: false, x: 0, lastX: 0, lastT: 0, v: 0, id: null };
  stage.addEventListener("click", function (e) {
    if (ptr.dragged) { ptr.dragged = false; return; }
    var b = e.target.closest ? e.target.closest(".fx-cc-panel") : null;
    if (!b) return;
    if (b._slot === front) openItem(b._slot % items.length); else bringToFront(b._slot);
  });
  stage.addEventListener("pointerdown", function (e) {
    if (e.button !== 0) return;
    ptr.down = true; ptr.dragging = false; ptr.id = e.pointerId;
    ptr.x = ptr.lastX = e.clientX; ptr.lastT = e.timeStamp; ptr.v = 0;
  });
  stage.addEventListener("pointermove", function (e) {
    if (!ptr.down || e.pointerId !== ptr.id) return;
    if (!ptr.dragging) {
      if (Math.abs(e.clientX - ptr.x) < 7) return;
      ptr.dragging = true; drifting = false; target = offset;
      stage.classList.add("is-dragging");
      try { stage.setPointerCapture(e.pointerId); } catch (err) {}
    }
    var dx = e.clientX - ptr.lastX, dt = Math.max(1, e.timeStamp - ptr.lastT);
    offset += dx * degPerPx; target = offset;
    ptr.v = 0.8 * (dx * degPerPx / dt) + 0.2 * ptr.v;             // degrees per millisecond, smoothed
    ptr.lastX = e.clientX; ptr.lastT = e.timeStamp;
    render();
  });
  function release(e) {
    if (!ptr.down || (e && e.pointerId !== ptr.id)) return;
    ptr.down = false;
    if (ptr.dragging) {
      ptr.dragged = true; stage.classList.remove("is-dragging");
      setTimeout(function () { ptr.dragged = false; }, 50);
      target = snap(offset + FX.clamp(ptr.v, -2, 2) * 260);       // a flick keeps it turning a little
      loop.kick();
    }
    ptr.dragging = false;
  }
  stage.addEventListener("pointerup", release);
  stage.addEventListener("pointercancel", release);
};
