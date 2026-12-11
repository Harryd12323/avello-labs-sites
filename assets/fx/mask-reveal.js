/* Mask reveal: the picture starts as a thin strip, stretches across, then opens to full size while it settles
   from a slight zoom. The words rise in after.
   Modes (data-fx-mode): none = plays once when it comes on screen, "scroll" = scrolling opens it,
   "mini" = replays on a loop (the showcase tile). */
FX.effects["mask-reveal"] = function (root, FX) {
  "use strict";
  var mask = root.querySelector(".fx-mask-clip"), img = root.querySelector(".fx-mask-img");
  if (FX.plain || !mask || !img) return;
  var mode = root.getAttribute("data-fx-mode") || "load";
  var STRIP = 4, gap = (100 - STRIP) / 2, ZOOM = 1.18, EASE = "cubic-bezier(.77,0,.18,1)";
  var timers = [];
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function stop() { timers.forEach(clearTimeout); timers = []; }

  // inset(top right bottom left), in percent of the box
  function clip(v) {
    var s = "inset(" + v[0].toFixed(2) + "% " + v[1].toFixed(2) + "% " + v[2].toFixed(2) + "% " + v[3].toFixed(2) + "%)";
    mask.style.webkitClipPath = s; mask.style.clipPath = s;
  }
  function along(k) { return [gap, 50 * (1 - k), gap, 50 * (1 - k)]; }     // the strip growing sideways
  function across(k) { var g = gap * (1 - k); return [g, 0, g, 0]; }       // the strip opening up and down
  function ease(ms) {
    var t = ms ? "clip-path " + ms + "ms " + EASE + ", -webkit-clip-path " + ms + "ms " + EASE : "none";
    mask.style.transition = t;
  }
  function start() {
    root.classList.remove("is-open");
    ease(0); clip(along(0));
    img.style.transition = "none"; img.style.transform = "scale(" + ZOOM + ")";
    void mask.offsetWidth;   // apply the starting shape before animating from it
  }
  function growStrip(then) {
    later(function () { ease(700); clip(along(1)); later(then, 760); }, 150);
  }
  function open(ms) {
    ease(ms); clip(across(1));
    img.style.transition = "transform " + (ms + 400) + "ms cubic-bezier(.2,.7,.2,1)";
    img.style.transform = "scale(1)";
    later(function () { root.classList.add("is-open"); }, ms * 0.55);
  }

  if (mode === "scroll") {
    var ready = false, lastP = 0;
    var paint = function (p) {
      lastP = p;
      if (!ready) return;
      var e = FX.ease(p);
      clip(across(e));
      img.style.transform = "scale(" + (ZOOM - (ZOOM - 1) * e).toFixed(4) + ")";
      if (p >= 0.9) root.classList.add("is-open"); else if (p < 0.6) root.classList.remove("is-open");
    };
    start();
    growStrip(function () { ease(0); ready = true; paint(lastP); });
    FX.scroll(root, paint);
    return;
  }

  if (mode === "mini") {
    var on = false;
    var cycle = function () {
      if (!on) return;
      start();
      growStrip(function () { open(1300); });
      later(function () {                      // close back to a dot, then play again
        root.classList.remove("is-open");
        ease(600); clip(along(0));
      }, 5600);
      later(cycle, 6500);
    };
    FX.watch(root, function (v) { if (v === on) return; on = v; stop(); if (v) cycle(); });
    return;
  }

  function play() { stop(); start(); growStrip(function () { open(1300); }); }
  var again = root.querySelector("[data-replay]");
  if (again) again.addEventListener("click", play);
  play();
};
