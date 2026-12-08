/* Frame sequence: scrolling plays a set of pictures forwards and backwards on a pinned canvas.
   Used by two styles: scroll to build (data-fit="cover") and product flip (data-fit="contain", see-through
   frames over a background color that changes halfway, data-bg="#from,#to").
   Settings on the element: data-src="/path/f_{n}.webp" (plus data-src-mobile, data-src-mini), data-count
   (plus data-count-mini), data-len (how many screens of scrolling), data-auto (mini: milliseconds per pass).
   data-zoom=".72" draws the picture smaller on wide screens (fit "contain" only), leaving room for the words.
   data-alt describes the moving picture for screen readers (otherwise the still picture's alt is used).
   Optional ending (the camera demo): data-end=".8" plays the frames over the first 80% of the scroll; a
   .fx-frames-flash element (data-flash="from,full,hold,gone", data-lens="x,y" as parts of the picture, plus
   data-lens-mobile) grows out of that point to white, then clears onto .fx-frames-photo.
   Words: any child with data-from / data-to (0 to 1) fades in for that part of the scroll.
   Plain version: the still pictures and the words, as written in the page. */
FX.effects.frames = function (root, FX) {
  "use strict";
  if (FX.plain) return;
  var pin = root.querySelector(".fx-frames-pin"), d = root.dataset, mini = FX.mini(root);
  var phone = window.innerWidth <= 700;
  var tpl = (mini && d.srcMini) || (phone && d.srcMobile) || d.src;
  var count = +((mini && d.countMini) || d.count) || 0;
  if (!pin || !tpl || !count) return;
  var contain = d.fit === "contain";
  function url(i) { return tpl.replace("{n}", ("00" + (i + 1)).slice(-3)); }

  var canvas = FX.el("canvas", "fx-frames-canvas"), ctx = canvas.getContext("2d");
  var still = root.querySelector(".fx-frames-still");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", d.alt || (still && still.alt) || "");
  pin.insertBefore(canvas, pin.firstChild);
  var bar = FX.el("div", "fx-frames-bar"), fill = FX.el("i");
  bar.appendChild(fill); pin.appendChild(bar);
  if (d.len) root.style.setProperty("--fx-len", d.len);
  root.classList.add("is-live");

  // Words that come and go with the scroll
  var caps = [].slice.call(root.querySelectorAll("[data-from]")).map(function (e) {
    return { el: e, from: +e.dataset.from || 0, to: e.dataset.to == null ? 1 : +e.dataset.to, last: -1 };
  });
  var FADE = 0.04;

  // The optional flash and photo ending
  var END = +d.end || 1, flash = root.querySelector(".fx-frames-flash"), photo = root.querySelector(".fx-frames-photo");
  var F = flash ? (flash.dataset.flash || "").split(",").map(Number) : null, lens = [0.5, 0.5], lastFlash = -1, lastPhoto = -1;
  if (flash) lens = ((phone && !mini && flash.dataset.lensMobile) || flash.dataset.lens || "0.5,0.5").split(",").map(Number);
  function ramp(x, a, b) { return FX.clamp((x - a) / (b - a), 0, 1); }

  // Background that changes color halfway (product flip)
  var bg = (d.bg || "").split(",").map(function (c) {
    var m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
    return m ? [parseInt(m[1].slice(0, 2), 16), parseInt(m[1].slice(2, 4), 16), parseInt(m[1].slice(4, 6), 16)] : null;
  });
  if (!(bg[0] && bg[1])) bg = null;
  var lastBg = "";

  // Preload every frame, coarse to fine (every 8th first), so scrubbing works early on a slow connection.
  var imgs = new Array(count), ready = new Array(count), loaded = 0, lastDrawn = -1, target = 0, cw = 0, ch = 0;
  var order = [], seen = {};
  [8, 4, 2, 1].forEach(function (step) { for (var i = 0; i < count; i += step) if (!seen[i]) { seen[i] = 1; order.push(i); } });
  function done(i, ok) {
    if (ok) ready[i] = true;
    loaded++;
    fill.style.transform = "scaleX(" + loaded / count + ")";
    if (loaded === count) bar.classList.add("is-done");
    if (ok && (lastDrawn < 0 || Math.abs(i - target) < Math.abs(lastDrawn - target))) { lastDrawn = -1; draw(target); }
  }
  order.forEach(function (i) {
    var im = new Image();
    im.decoding = "async"; imgs[i] = im;
    im.onload = function () {
      if (im.decode) im.decode().then(function () { done(i, true); }, function () { done(i, true); });
      else done(i, true);
    };
    im.onerror = function () { done(i, false); };
    im.src = url(i);
  });

  function measure() {
    var w = pin.clientWidth, h = pin.clientHeight, dpr = Math.min(window.devicePixelRatio || 1, 2);
    var bw = Math.round(w * dpr), bh = Math.round(h * dpr);
    if (bw && bh && (bw !== cw || bh !== ch)) { cw = canvas.width = bw; ch = canvas.height = bh; lastDrawn = -1; draw(target); }
  }
  function nearest(i) {
    if (ready[i]) return i;
    for (var k = 1; k < count; k++) { if (ready[i - k]) return i - k; if (ready[i + k]) return i + k; }
    return -1;
  }
  function draw(i) {
    var j = nearest(i);
    if (j < 0 || j === lastDrawn || !cw) return;
    if (contain) ctx.clearRect(0, 0, cw, ch);
    var z = contain && cw > ch ? +d.zoom || 1 : 1;
    if (z !== 1) ctx.setTransform(z, 0, 0, z, cw * (1 - z) / 2, ch * (1 - z) * 0.85);
    FX.fit(ctx, imgs[j], cw, ch, contain);
    if (z !== 1) ctx.setTransform(1, 0, 0, 1, 0, 0);
    lastDrawn = j;
    if (flash) {   // where the lens is on screen (the picture is cropped to fill it), so the flash starts from there
      var iw = imgs[j].naturalWidth, ih = imgs[j].naturalHeight, s = Math.max(cw / iw, ch / ih);
      flash.style.transformOrigin = (((cw - iw * s) / 2 + lens[0] * iw * s) / cw * 100).toFixed(1) + "% " +
        (((ch - ih * s) / 2 + lens[1] * ih * s) / ch * 100).toFixed(1) + "%";
      flash.style.setProperty("--fx-lens", flash.style.transformOrigin);
    }
  }

  function render(p) {
    target = Math.round(FX.clamp(p / END, 0, 1) * (count - 1));
    draw(target);
    if (F && F.length === 4) {
      var up = ramp(p, F[0], F[1]), fo = Math.round(Math.min(Math.min(1, up * 2.5), 1 - ramp(p, F[2], F[3])) * 100) / 100;
      if (fo !== lastFlash) { lastFlash = fo; flash.style.opacity = fo; }
      if (fo) flash.style.transform = "scale(" + (0.1 + 4.6 * up * up * up).toFixed(3) + ")";
      var po = p >= F[1] ? 1 : 0;
      if (photo && po !== lastPhoto) { lastPhoto = po; photo.style.opacity = po; }
      if (photo && po) photo.style.transform = "scale(" + (1.07 - 0.07 * ramp(p, F[1], 1)).toFixed(4) + ")";
    }
    for (var k = 0; k < caps.length; k++) {
      var c = caps[k], o = 0;
      if (p >= c.from && p <= c.to) {
        var a = c.from <= 0 ? 1 : (p - c.from) / FADE, b = c.to >= 1 ? 1 : (c.to - p) / FADE;
        o = FX.clamp(Math.min(a, b), 0, 1);
      }
      o = Math.round(o * 40) / 40;
      if (o !== c.last) {
        c.last = o;
        c.el.style.opacity = o;
        c.el.style.transform = "translate3d(0," + ((1 - o) * 16).toFixed(1) + "px,0)";
        c.el.style.visibility = o ? "visible" : "hidden";
      }
    }
    if (bg) {
      var t = FX.clamp((p - 0.42) / 0.16, 0, 1);
      t = t * t * (3 - 2 * t);
      var col = "rgb(" + bg[0].map(function (v, n) { return Math.round(v + (bg[1][n] - v) * t); }).join(",") + ")";
      if (col !== lastBg) { lastBg = col; pin.style.backgroundColor = col; }
    }
  }

  measure();
  if ("ResizeObserver" in window) new ResizeObserver(measure).observe(pin);
  else window.addEventListener("resize", measure, { passive: true });
  if (mini) FX.auto(root, { duration: +d.auto || 6000, hold: 1100 }, render);
  else FX.scroll(root, render);
};
