/* Cursor reveal: moving the pointer (or dragging a finger sideways) wipes the top picture away like liquid and
   shows a second picture underneath. The wiped area slowly closes again.
   Markup: .fx-reveal > img.fx-reveal-under + img.fx-reveal-top. A canvas is drawn over them.
   Until someone touches it, a pretend pointer wanders so the effect is seen on phones too.
   Plain version (reduced motion or ?plain=1): a before/after slider. */
FX.effects["cursor-reveal"] = function (root, FX) {
  "use strict";
  var top = root.querySelector(".fx-reveal-top");
  if (!top) return;

  /* ---- Plain: a before/after slider ---- */
  if (FX.plain) {
    var range = FX.el("input", "fx-reveal-range"), line = FX.el("i", "fx-reveal-line");
    if (FX.mini(root)) range.tabIndex = -1;      // a showcase tile is a still picture, half and half
    range.type = "range"; range.min = 0; range.max = 100; range.value = 50;
    range.setAttribute("aria-label", root.getAttribute("data-slider-label") || "Slide to compare the two pictures");
    var set = function () {
      var v = +range.value, c = "inset(0 " + (100 - v) + "% 0 0)";
      top.style.webkitClipPath = c; top.style.clipPath = c;
      line.style.left = v + "%";
    };
    range.addEventListener("input", set);
    root.appendChild(line); root.appendChild(range);
    root.classList.add("is-slider");
    set();
    return;
  }

  /* ---- Live: a canvas with the top picture, and a soft mask of fading blobs cut out of it ---- */
  var mini = FX.mini(root);
  var canvas = FX.el("canvas", "fx-reveal-canvas"), ctx = canvas.getContext("2d");
  var mask = document.createElement("canvas"), mctx = mask.getContext("2d");
  var pic = document.createElement("canvas"), pctx = pic.getContext("2d");   // the top picture, fitted once, then copied each frame
  canvas.setAttribute("aria-hidden", "true");
  root.appendChild(canvas);
  var SCALE = 4;                       // the mask is drawn 4x smaller than the picture: soft edges for free
  var LIFE = mini ? 1500 : 2100;       // milliseconds a blob lasts
  var w = 0, h = 0, dpr = 1, blobs = [], drawn = false, fitted = false;

  // One soft round brush, drawn once and stamped many times
  var brush = document.createElement("canvas");
  brush.width = brush.height = 64;
  (function () {
    var b = brush.getContext("2d"), g = b.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, "rgba(0,0,0,1)"); g.addColorStop(0.55, "rgba(0,0,0,.85)"); g.addColorStop(1, "rgba(0,0,0,0)");
    b.fillStyle = g; b.fillRect(0, 0, 64, 64);
  })();

  function measure() {
    var cw = root.clientWidth, chh = root.clientHeight;
    if (!cw || !chh || (cw === w && chh === h)) return;
    w = cw; h = chh; dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    mask.width = Math.ceil(w / SCALE); mask.height = Math.ceil(h / SCALE);
    pic.width = canvas.width; pic.height = canvas.height; fitted = false;
    drawn = false; loop.kick();
  }

  var px = null, py = null;
  function stamp(x, y) {
    var R = Math.max(46, Math.min(w, h) * (mini ? 0.2 : 0.16));
    if (px == null) { px = x; py = y; }
    var dx = x - px, dy = y - py, dist = Math.sqrt(dx * dx + dy * dy), n = Math.min(12, Math.max(1, Math.floor(dist / (R * 0.3))));
    for (var i = 1; i <= n; i++) blobs.push({ x: px + dx * i / n, y: py + dy * i / n, r: R * (0.75 + Math.random() * 0.5), age: 0 });
    px = x; py = y;
    if (blobs.length > 220) blobs.splice(0, blobs.length - 220);
    loop.kick();
  }

  // The pretend pointer: a slow looping figure
  var ghost = true, ghostT = Math.random() * 1000, quiet = 0;
  function ghostMove(dt) {
    ghostT += dt;
    var t = ghostT / 1000;
    stamp(w * (0.5 + 0.34 * Math.sin(t * 0.9)), h * (0.5 + 0.3 * Math.sin(t * 1.7 + 0.6)));
  }

  var loop = FX.loop(root, function (dt) {
    if (!w || !top.complete || !top.naturalWidth) return;      // wait for the picture
    if (ghost) ghostMove(dt);
    else if (!mini && (quiet += dt) > 4500) { ghost = true; px = py = null; }
    // The mask: each blob swells quickly, then shrinks away
    mctx.clearRect(0, 0, mask.width, mask.height);
    for (var i = blobs.length - 1; i >= 0; i--) {
      var b = blobs[i];
      b.age += dt;
      var a = b.age / LIFE;
      if (a >= 1) { blobs.splice(i, 1); continue; }
      var grow = Math.min(1, a * 8), r = b.r * (0.5 + 0.5 * grow) * (1 - a * a * a) / SCALE;
      mctx.drawImage(brush, b.x / SCALE - r, b.y / SCALE - r, r * 2, r * 2);
    }
    if (!fitted) { fitted = true; pctx.clearRect(0, 0, pic.width, pic.height); FX.fit(pctx, top, pic.width, pic.height, false); }
    ctx.globalCompositeOperation = "copy";
    ctx.drawImage(pic, 0, 0);
    ctx.globalCompositeOperation = "destination-out";
    // Cutting the soft mask out three times over steepens its edge, so blobs merge like liquid
    for (var k = 0; k < 3; k++) ctx.drawImage(mask, 0, 0, mask.width, mask.height, 0, 0, canvas.width, canvas.height);
    if (!drawn) { drawn = true; root.classList.add("is-live"); }
    if (!blobs.length && !ghost) return false;                 // nothing left to animate: sleep
  });

  // The real pointer. In a showcase tile the whole tile listens, so hovering anywhere on it works.
  var area = (mini && root.closest && root.closest(".fx-tile")) || root;
  function point(e) {
    var r = root.getBoundingClientRect();
    if (e.type === "pointerdown" || ghost) { px = py = null; }
    ghost = false; quiet = 0;
    stamp(e.clientX - r.left, e.clientY - r.top);
  }
  area.addEventListener("pointermove", point, { passive: true });
  area.addEventListener("pointerdown", point, { passive: true });
  area.addEventListener("pointerleave", function () { px = py = null; if (mini) ghost = true; });

  if ("ResizeObserver" in window) new ResizeObserver(measure).observe(root);
  else window.addEventListener("resize", measure, { passive: true });
  if (!top.complete) top.addEventListener("load", function () { loop.kick(); });
  measure();
};
