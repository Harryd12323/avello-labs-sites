/* Frame sequence: scrolling plays a set of pictures forwards and backwards on a pinned canvas.
   Used by two styles: scroll to build (data-fit="cover") and product flip (data-fit="contain", see-through
   frames over a background color that changes halfway, data-bg="#from,#to").
   Settings on the element: data-src="/path/f_{n}.webp" (plus data-src-mobile, data-src-mini), data-count
   (plus data-count-mini), data-len (how many screens of scrolling), data-auto (mini: milliseconds per pass).
   data-zoom=".72" draws the picture smaller on wide screens (fit "contain" only), leaving room for the words.
   data-smooth eases toward the frame you scrolled to and blends neighboring frames, so a turn reads as one motion;
   data-drag (with data-smooth) also lets a sideways drag or swipe turn it, with a little coasting after you let go.
   data-live="/assets/fx/ring3d/ring3d.js" (with data-smooth): draw the product live in 3D instead, when the device is up to
   it. It starts on the first scroll or tap, like the rest of the frames would. The frames are the fallback: only every
   8th loads at first, the rest if the live view can't start or turns out slow.
   ?ring=frames in the address always shows the frames; ?ring=live skips the device check (for testing).
   data-alt describes the moving picture for screen readers (otherwise the still picture's alt is used).
   Optional ending (the camera demo): data-end=".8" plays the frames over the first 80% of the scroll, then the
   picture simply fades to .fx-frames-photo.
   Words: any child with data-from / data-to (0 to 1) fades in for that part of the scroll.
   Plain version: the still pictures and the words, as written in the page. */
FX.effects.frames = function (root, FX) {
  "use strict";
  if (FX.plain) return;
  var pin = root.querySelector(".fx-frames-pin"), d = root.dataset, mini = FX.mini(root);
  var phone = window.innerWidth <= 700;
  var tpl = FX.pic((mini && d.srcMini) || (phone && d.srcMobile) || d.src);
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

  // The optional ending: a plain fade from the last frame to a photo
  var END = +d.end || 1, photo = root.querySelector(".fx-frames-photo"), lastPhoto = -1;
  function ramp(x, a, b) { return FX.clamp((x - a) / (b - a), 0, 1); }

  // Background that changes color halfway (product flip)
  var bg = (d.bg || "").split(",").map(function (c) {
    var m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
    return m ? [parseInt(m[1].slice(0, 2), 16), parseInt(m[1].slice(2, 4), 16), parseInt(m[1].slice(4, 6), 16)] : null;
  });
  if (!(bg[0] && bg[1])) bg = null;
  var lastBg = "";

  // Loading, coarse to fine: every 8th frame straight away, so the first picture shows and scrubbing roughly works.
  // The rest wait until the visitor starts to scroll or tap (the mini version, already on screen, takes them all).
  var imgs = new Array(count), ready = new Array(count), loaded = 0, lastDrawn = -1, lastKey = "", target = 0, cw = 0, ch = 0;
  var order = [], seen = {}, coarse = 0;
  [8, 4, 2, 1].forEach(function (step) {
    for (var i = 0; i < count; i += step) if (!seen[i]) { seen[i] = 1; order.push(i); }
    if (step === 8) coarse = order.length;
  });
  function done(i, ok) {
    if (ok) ready[i] = true;
    loaded++;
    fill.style.transform = "scaleX(" + loaded / count + ")";
    if (loaded === count) bar.classList.add("is-done");
    if (ok && (lastDrawn < 0 || Math.abs(i - target) <= Math.abs(lastDrawn - target) + 1)) { lastDrawn = -1; lastKey = ""; draw(target); }
  }
  function fetchFrame(i) {
    var im = new Image();
    im.decoding = "async"; imgs[i] = im;
    im.onload = function () {
      if (im.decode) im.decode().then(function () { done(i, true); }, function () { done(i, true); });
      else done(i, true);
    };
    im.onerror = function () { done(i, false); };
    im.src = url(i);
  }
  order.slice(0, coarse).forEach(fetchFrame);
  function rest() { bar.classList.add("is-on"); order.slice(coarse).forEach(fetchFrame); }
  var wantLive = d.live && d.smooth != null && !mini && !/[?&]ring=frames(&|$)/.test(location.search), live = null, liveTried = false;
  var restAsked = false, restDone = false;
  function more() { restAsked = true; if (!restDone && (!wantLive || liveTried) && !live) { restDone = true; rest(); } }
  if (mini || window.pageYOffset > 4) more(); else FX.onBegin(more);

  function measure() {
    var w = pin.clientWidth, h = pin.clientHeight, dpr = Math.min(window.devicePixelRatio || 1, 2);
    var bw = Math.round(w * dpr), bh = Math.round(h * dpr);
    if (bw && bh && (bw !== cw || bh !== ch)) { cw = canvas.width = bw; ch = canvas.height = bh; lastDrawn = -1; lastKey = ""; draw(target); }
  }
  function nearest(i) {
    if (ready[i]) return i;
    for (var k = 1; k < count; k++) { if (ready[i - k]) return i - k; if (ready[i + k]) return i + k; }
    return -1;
  }
  function draw(x) {      // x may fall between two frames: the next one is then laid over at that strength
    var i0 = Math.floor(x), f = x - i0, j = nearest(f < 0.5 ? i0 : Math.min(i0 + 1, count - 1)), j2 = -1;
    if (f > 0.04 && f < 0.96 && ready[i0] && ready[i0 + 1]) { j = i0; j2 = i0 + 1; }
    var key = j + ":" + j2 + ":" + (j2 < 0 ? 0 : Math.round(f * 24));
    if (j < 0 || key === lastKey || !cw) return;
    if (contain) ctx.clearRect(0, 0, cw, ch);
    var z = contain && cw > ch ? +d.zoom || 1 : 1;
    if (z !== 1) ctx.setTransform(z, 0, 0, z, cw * (1 - z) / 2, ch * (1 - z) * 0.85);
    FX.fit(ctx, imgs[j], cw, ch, contain);
    if (j2 >= 0) { ctx.globalAlpha = f; FX.fit(ctx, imgs[j2], cw, ch, contain); ctx.globalAlpha = 1; }
    if (contain) {   // where the picture's own side edges fall inside the screen, fade them so a shadow isn't cut off
      var iw0 = imgs[j].naturalWidth, ih0 = imgs[j].naturalHeight, s0 = Math.min(cw / iw0, ch / ih0), dw = iw0 * s0, x0 = (cw - dw) / 2, e = dw * 0.14;
      if (z !== 1 || x0 > 1) {
        ctx.globalCompositeOperation = "destination-out";
        [[x0, x0 + e], [x0 + dw, x0 + dw - e]].forEach(function (g) {
          var grad = ctx.createLinearGradient(g[0], 0, g[1], 0);
          grad.addColorStop(0, "rgba(0,0,0,1)"); grad.addColorStop(1, "rgba(0,0,0,0)");
          ctx.fillStyle = grad; ctx.fillRect(Math.min(g[0], g[1]) - 1, 0, e + 2, ch);
        });
        ctx.globalCompositeOperation = "source-over";
      }
    }
    if (z !== 1) ctx.setTransform(1, 0, 0, 1, 0, 0);
    lastDrawn = j; lastKey = key;
  }

  // Smooth mode: the picture eases toward where the scroll (plus any drag) says it should be.
  var smooth = d.smooth != null && !mini, cur = -1, scrollP = 0, dragOff = 0, vel = 0, dragging = false, glide = null;
  function wanted() { return FX.clamp(FX.clamp(scrollP / END, 0, 1) * (count - 1) + dragOff, 0, count - 1); }
  function render(p) {
    if (!smooth) { paint(p, Math.round(FX.clamp(p / END, 0, 1) * (count - 1))); return; }
    if (Math.abs(p - scrollP) > 0.0004 && !dragging) dragOff *= 0.8;      // scrolling takes the turn back from a drag
    scrollP = p;
    if (cur < 0) { cur = wanted(); paint(p, cur); }
    glide.kick();
  }
  if (smooth) {
    glide = FX.loop(root, function () {
      if (!dragging && Math.abs(vel) > 0.01) { dragOff += vel; vel *= 0.93; } else if (!dragging) vel = 0;
      var w = wanted();
      dragOff = w - FX.clamp(scrollP / END, 0, 1) * (count - 1);          // never bank a drag past either end
      var gap = w - cur;
      cur = Math.abs(gap) < 0.02 ? w : cur + gap * 0.2;
      paint(cur / (count - 1) * END, cur);
      return dragging || cur !== w || Math.abs(vel) > 0.01;
    });
    if (d.drag != null) {
      var lastX = 0;
      pin.style.touchAction = "pan-y"; pin.style.cursor = "grab";
      pin.addEventListener("pointerdown", function (e) {
        if (e.target.closest && e.target.closest("a, button")) return;
        dragging = true; lastX = e.clientX; vel = 0; pin.style.cursor = "grabbing"; glide.kick();
      });
      window.addEventListener("pointermove", function (e) {
        if (!dragging) return;
        var step = (e.clientX - lastX) * (count - 1) / Math.max(320, pin.clientWidth * 0.9);
        lastX = e.clientX; dragOff += step; vel = step; glide.kick();
      }, { passive: true });
      ["pointerup", "pointercancel"].forEach(function (t) {
        window.addEventListener(t, function () { if (dragging) { dragging = false; pin.style.cursor = "grab"; glide.kick(); } }, { passive: true });
      });
    }
  }

  function paint(p, at) {
    target = Math.round(at);
    if (live) live.draw(at / count, FX.clamp((at - 53) / 15, 0, 1), smooth && (dragging || Math.abs(wanted() - cur) > 0.05));
    else draw(at);
    if (photo && END < 1) {
      var po = Math.round(ramp(p, END, END + 0.07) * 50) / 50;
      if (po !== lastPhoto) { lastPhoto = po; photo.style.opacity = po; }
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

  if (wantLive) {
    var liveReady = function (view) {
      liveTried = true;
      if (view) {
        live = view; canvas.style.visibility = "hidden"; root.classList.add("is-3d");
        view.onSlow = function () {                      // too slow here after all: back to the frames
          live = null; view.dispose(); canvas.style.visibility = ""; root.classList.remove("is-3d");
          lastKey = ""; if (restAsked) more(); draw(cur < 0 ? target : cur);
        };
        paint(scrollP, cur < 0 ? wanted() : cur);
      }
      if (restAsked) more();
    };
    var go3d = function () {
      FX.ring3d(pin, { zoom: d.zoom, force: /[?&]ring=live(&|$)/.test(location.search) }).then(liveReady, function (e) {
        if (window.console) console.info("Live 3D not used here, showing the frames:", e && e.message);
        liveReady(null);
      });
    };
    var load3d = function () {                         // only once the visitor scrolls or taps, so opening the page stays light
      if (FX.ring3d) { go3d(); return; }
      var sc = document.createElement("script");
      sc.src = d.live; sc.onload = go3d; sc.onerror = function () { liveReady(null); };
      document.head.appendChild(sc);
    };
    if (window.pageYOffset > 4) load3d(); else FX.onBegin(load3d);
  }

  measure();
  if ("ResizeObserver" in window) new ResizeObserver(measure).observe(pin);
  else window.addEventListener("resize", measure, { passive: true });
  if (mini) FX.auto(root, { duration: +d.auto || 6000, hold: 1100 }, render);
  else FX.scroll(root, render);
};
