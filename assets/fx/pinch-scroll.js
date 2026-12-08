/* Pinch scroll: cards lean and squash the faster the page scrolls, then spring back with a small wobble.
   Two CSS variables change per frame while moving; the loop sleeps when the cards settle.
   Mini mode: the list scrolls itself inside its box in short flicks. Plain version: a normal list. */
FX.effects["pinch-scroll"] = function (root, FX) {
  "use strict";
  if (FX.plain) return;
  var list = root.querySelector(".fx-pinch-list") || root, mini = FX.mini(root);
  var MAX_LEAN = mini ? 7 : 6, MAX_SQUASH = 0.12, K = 220, D = 16;
  var lastY = 0, speed = 0, x = 0, v = 0, idle = 0, lastSkew = "", lastSy = "";

  // Mini: a pretend scroll position that flicks between stops (fast start, slow finish) and rests in between.
  var clock = 0, FLICK = 850, REST = 1150, stops = [0, 0.5, 1, 0.5], seg = 0, range = 0;
  function pretendY(dt) {
    clock += dt;
    if (clock > FLICK + REST) { clock = 0; seg = (seg + 1) % stops.length; range = Math.max(0, list.scrollHeight - root.clientHeight); }
    var a = stops[seg], b = stops[(seg + 1) % stops.length], t = Math.min(1, clock / FLICK);
    var y = (a + (b - a) * (1 - Math.pow(1 - t, 4))) * range;
    list.style.transform = "translate3d(0," + (-y).toFixed(1) + "px,0)";
    return y;
  }

  var loop = FX.loop(root, function (dt, first) {
    var y = mini ? pretendY(dt) : window.pageYOffset;
    if (first) { lastY = y; speed = 0; }                 // no jump after a pause
    var raw = (y - lastY) / dt;
    lastY = y;
    speed += (raw - speed) * Math.min(1, dt / 50);       // smooth out jittery wheel and touch steps
    var target = FX.clamp(speed * (mini ? 1.1 : 0.35), -1, 1);
    var s = dt / 1000;
    v += (K * (target - x) - D * v) * s;                 // a spring pulls x toward the target and overshoots a little
    x = FX.clamp(x + v * s, -1.2, 1.2);

    var skew = (x * MAX_LEAN).toFixed(2) + "deg", sy = (1 - Math.min(1, Math.abs(x)) * MAX_SQUASH).toFixed(4);
    if (skew !== lastSkew) { lastSkew = skew; list.style.setProperty("--fx-skew", skew); }
    if (sy !== lastSy) { lastSy = sy; list.style.setProperty("--fx-sy", sy); }
    if (mini) return;

    idle = (Math.abs(raw) < 0.01 && Math.abs(x) < 0.002 && Math.abs(v) < 0.01) ? idle + 1 : 0;
    if (idle > 6) {                                      // settled: sleep until the next scroll
      x = v = speed = 0; idle = 0; lastSkew = lastSy = "";
      list.style.setProperty("--fx-skew", "0deg"); list.style.setProperty("--fx-sy", "1");
      list.classList.remove("is-moving");
      return false;
    }
  });
  if (mini) { range = Math.max(0, list.scrollHeight - root.clientHeight); return; }
  window.addEventListener("scroll", function () { list.classList.add("is-moving"); loop.kick(); }, { passive: true });
};
