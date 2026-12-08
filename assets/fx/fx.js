/* Style demos (/styles/): the shared engine.
   Every demo is an element with data-fx="<name>". Its script (/assets/fx/<name>.js) and pictures load only when
   the element comes near the screen. data-fx-mode="mini" is the small self-playing version used in the showcase
   tiles; without it the effect follows the visitor (scroll, drag, pointer).
   The plain version (reduced motion, or ?plain=1 in the address) is the page's own HTML: effects leave it alone.
   Pictures: every .webp in /assets/fx/img/ has a smaller .avif twin (scripts/fx/make_avif.py). The pages offer both
   with <picture>; pictures loaded by script go through FX.pic(), which picks the .avif when the browser can show it. */
(function () {
  "use strict";
  var doc = document.documentElement;
  var PLAIN = /[?&]plain=1(&|$)/.test(location.search) ||
    !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  doc.classList.add(PLAIN ? "fx-plain" : "fx-on");
  var here = document.currentScript && document.currentScript.src;
  var base = here ? here.replace(/[^/]+$/, "") : "/assets/fx/";

  function clamp(x, a, b) { return x < a ? a : x > b ? b : x; }
  var FX = window.FX = { plain: PLAIN, effects: {}, clamp: clamp };

  FX.el = function (tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  };
  FX.mini = function (el) { return el.getAttribute("data-fx-mode") === "mini"; };
  FX.ease = function (p) { return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2; };

  /* AVIF: a 2 pixel test picture tells us if the browser can show it. Effects start once we know (a few milliseconds). */
  var avif = false;
  var avifKnown = new Promise(function (resolve) {
    var im = new Image();
    im.onload = function () { avif = im.width === 2; resolve(); };
    im.onerror = function () { resolve(); };
    im.src = "data:image/avif;base64,AAAAIGZ0eXBhdmlmAAAAAGF2aWZtaWYxbWlhZk1BMUIAAADrbWV0YQAAAAAAAAAhaGRscgAAAAAAAAAAcGljdAAAAAAAAAAAAAAAAAAAAAAOcGl0bQAAAAAAAQAAAB5pbG9jAAAAAEQAAAEAAQAAAAEAAAETAAAAHgAAAChpaW5mAAAAAAABAAAAGmluZmUCAAAAAAEAAGF2MDFDb2xvcgAAAABqaXBycAAAAEtpcGNvAAAAFGlzcGUAAAAAAAAAAgAAAAIAAAAQcGl4aQAAAAADCAgIAAAADGF2MUOBAAwAAAAAE2NvbHJuY2x4AAEADQAGgAAAABdpcG1hAAAAAAAAAAEAAQQBAoMEAAAAJm1kYXQSAAoIGAA2iAhoNCAyEBxHh4Xd0000wsAAAJA1jdA=";
  });
  FX.pic = function (url) { return avif && url ? url.replace(/^(\/assets\/fx\/img\/.*)\.webp$/, "$1.avif") : url; };

  /* cb() runs once the visitor first scrolls, taps, clicks or presses a key (straight away if they already have).
     Big picture sets wait for this, so a page that is only glanced at stays light. */
  var began = false, waiting = [], EV = ["scroll", "pointerdown", "touchstart", "wheel", "keydown"];
  function begin() {
    if (began) return;
    began = true;
    EV.forEach(function (e) { window.removeEventListener(e, begin, true); });
    waiting.forEach(function (cb) { cb(); }); waiting = [];
  }
  EV.forEach(function (e) { window.addEventListener(e, begin, { capture: true, passive: true }); });
  FX.onBegin = function (cb) { if (began) cb(); else waiting.push(cb); };

  /* Calls cb(true/false) as el enters and leaves the screen. */
  FX.watch = function (el, cb, margin) {
    if (!("IntersectionObserver" in window)) { cb(true); return; }
    new IntersectionObserver(function (entries) {
      cb(entries[entries.length - 1].isIntersecting);
    }, { rootMargin: margin || "0px" }).observe(el);
  };

  /* A frame loop that only runs while el is on screen and the tab is visible.
     fn(dt, first) gets the milliseconds since the last frame; `first` is true on the first frame after a pause.
     Return false from fn to sleep until kick() is called. */
  FX.loop = function (el, fn) {
    var visible = false, raf = 0, last = 0, dead = false, busy = false, woken = false;
    function tick(t) {
      raf = 0;
      if (!visible || dead || document.hidden) { last = 0; return; }
      var first = !last, dt = last ? Math.min(64, t - last) : 16.7;
      last = t;
      busy = true; woken = false;
      var more = fn(dt, first) !== false || woken;      // a kick() from inside fn keeps the loop going
      busy = false;
      if (more) raf = requestAnimationFrame(tick); else last = 0;
    }
    function kick() {
      if (busy) { woken = true; return; }                // never start a second loop from inside a frame
      if (!raf && visible && !dead && !document.hidden) raf = requestAnimationFrame(tick);
    }
    FX.watch(el, function (v) { visible = v; kick(); }, "80px");
    document.addEventListener("visibilitychange", kick);
    return { kick: kick, stop: function () { dead = true; } };
  };

  /* cb(p): p runs 0 to 1 while the page scrolls through `section` (a tall element with a pinned child). */
  FX.scroll = function (section, cb) {
    var ticking = false, last = -1;
    function update() {
      ticking = false;
      var r = section.getBoundingClientRect();
      var p = clamp(-r.top / Math.max(1, r.height - window.innerHeight), 0, 1);
      p = Math.round(p * 2000) / 2000;
      if (p !== last) { last = p; cb(p); }
    }
    function request() { if (!ticking) { ticking = true; requestAnimationFrame(update); } }
    window.addEventListener("scroll", request, { passive: true });
    window.addEventListener("resize", function () { last = -1; request(); }, { passive: true });
    request();
    return { refresh: function () { last = -1; request(); } };
  };

  /* cb(p): p plays 0 to 1 and back on its own, with a pause at each end. Used by the mini versions. */
  FX.auto = function (el, o, cb) {
    var dur = o.duration || 6000, hold = o.hold == null ? 900 : o.hold, t = 0, total = 2 * (dur + hold);
    return FX.loop(el, function (dt) {
      t = (t + dt) % total;
      cb(t < dur ? t / dur : t < dur + hold ? 1 : t < 2 * dur + hold ? 1 - (t - dur - hold) / dur : 0);
    });
  };

  /* Draws img into a w x h box, filling it ("cover") or fitting inside it ("contain"). */
  FX.fit = function (ctx, img, w, h, contain) {
    var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
    if (!iw || !ih) return;
    var s = (contain ? Math.min : Math.max)(w / iw, h / ih), dw = iw * s, dh = ih * s;
    ctx.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
  };

  /* ---- Fade up on scroll (small enough to live here, so text is never hidden waiting for a download) ----
     Inside a data-fx="fade-up" element: .fx-rise items rise in one after another straight away,
     .fx-up items fade up the first time they enter the screen. */
  FX.effects["fade-up"] = function (root) {
    if (PLAIN) return;
    var rise = [].slice.call(root.querySelectorAll(".fx-rise")), ups = [].slice.call(root.querySelectorAll(".fx-up"));
    if (FX.mini(root)) {
      var all = rise.concat(ups), timers = [], on = false;
      var cycle = function () {
        if (!on) return;
        all.forEach(function (e, i) { timers.push(setTimeout(function () { e.classList.add("is-in"); }, 150 + i * 220)); });
        timers.push(setTimeout(function () { all.forEach(function (e) { e.classList.remove("is-in"); }); }, 3600 + all.length * 220));
        timers.push(setTimeout(cycle, 4700 + all.length * 220));
      };
      FX.watch(root, function (v) {
        if (v === on) return;
        on = v;
        timers.forEach(clearTimeout); timers = [];
        if (v) cycle();
      });
      return;
    }
    rise.forEach(function (e, i) { e.style.transitionDelay = (i * 0.13) + "s"; });
    requestAnimationFrame(function () { requestAnimationFrame(function () { rise.forEach(function (e) { e.classList.add("is-in"); }); }); });
    if (!("IntersectionObserver" in window)) { ups.forEach(function (e) { e.classList.add("is-in"); }); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add("is-in"); io.unobserve(en.target); } });
    }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" });
    ups.forEach(function (e) { io.observe(e); });
  };

  /* ---- Load each effect's script the first time one of its elements comes near the screen ---- */
  var loading = {};
  function load(name) {
    if (FX.effects[name]) return Promise.resolve();
    if (!loading[name]) {
      loading[name] = new Promise(function (resolve, reject) {
        var s = document.createElement("script");
        s.src = base + name + ".js"; s.onload = resolve; s.onerror = reject;
        document.head.appendChild(s);
      });
    }
    return loading[name];
  }
  function mount(el) {
    if (el._fx) return;
    el._fx = true;
    var name = el.getAttribute("data-fx");
    Promise.all([load(name), avifKnown]).then(function () {
      FX.effects[name](el, FX);
      el.classList.add("fx-ready");
    }).catch(function (err) {
      el.classList.add("fx-failed");   // the CSS then shows the plain version of this one demo
      if (window.console) console.warn("Style demo failed: " + name, err);
    });
  }
  function scan() {
    var els = [].slice.call(document.querySelectorAll("[data-fx]"));
    if (!("IntersectionObserver" in window)) { els.forEach(mount); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { io.unobserve(en.target); mount(en.target); } });
    }, { rootMargin: "500px 0px" });
    els.forEach(function (e) { io.observe(e); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", scan); else scan();
})();
