/* Image tunnel: scrolling flies you down a tube lined with pictures (CSS 3D, no WebGL).
   The pictures are laid out once; after that only one transform (the tube sliding toward you) changes per frame.
   Markup: .fx-tunnel > .fx-tunnel-pin > ul.fx-tunnel-list > li > img, plus an optional .fx-tunnel-end block that
   appears when you come out of the far end. Mini mode flies on a loop. Plain version: a normal grid. */
FX.effects["image-tunnel"] = function (root, FX) {
  "use strict";
  var pin = root.querySelector(".fx-tunnel-pin"), list = root.querySelector(".fx-tunnel-list");
  if (FX.plain || !pin || !list) return;
  var mini = FX.mini(root), el = FX.el;
  var srcs = [].slice.call(list.querySelectorAll("img")).map(function (im) { return im.getAttribute("src"); });
  if (srcs.length < 4) return;
  var endBox = root.querySelector(".fx-tunnel-end");

  var scene = el("div", "fx-tunnel-scene"), tube = el("div", "fx-tunnel-tube");
  scene.setAttribute("aria-hidden", "true");
  scene.appendChild(tube);
  pin.insertBefore(scene, pin.firstChild);
  if (root.dataset.len) root.style.setProperty("--fx-len", root.dataset.len);
  root.classList.add("is-live");

  var sides = 4, rings = 0, S = 400, P = 600, travel = 1, lastZ = null, built = "";
  function build() {
    var w = pin.clientWidth, h = pin.clientHeight;
    if (!w || !h) return;
    sides = w <= 700 ? 4 : 6;
    var key = sides + ":" + Math.round(w / 40) + ":" + Math.round(h / 40);
    if (key === built) return;
    built = key;
    var R = Math.min(w, h) * (sides === 4 ? 0.5 : 0.56);     // distance from the middle of the tube to its walls
    var W = 2 * R * Math.tan(Math.PI / sides) * 0.94;        // a picture's width along the wall
    var L = W * (sides === 4 ? 1.1 : 1.25);                  // and its length down the tube
    S = L * 1.06;
    P = Math.max(w, h) * 0.7;
    scene.style.perspective = P.toFixed(0) + "px";
    // Mini: two rings' worth of pictures repeat forever. Full: every picture in turn (at least nine rings), then you come out the end.
    rings = mini ? 8 : Math.max(9, Math.ceil(srcs.length / sides));
    tube.textContent = "";
    for (var i = 0; i < rings; i++) {
      for (var k = 0; k < sides; k++) {
        var idx = mini ? ((i % 2) * sides + k) % srcs.length : i * sides + k;
        if (idx >= srcs.length) idx = idx % srcs.length;
        var cell = el("div", "fx-tunnel-cell"), im = el("img");
        im.src = srcs[idx]; im.alt = ""; im.decoding = "async";
        cell.appendChild(im);
        cell.style.width = W.toFixed(1) + "px"; cell.style.height = L.toFixed(1) + "px";
        cell.style.left = (-W / 2).toFixed(1) + "px"; cell.style.top = (-L / 2).toFixed(1) + "px";
        var turn = k * 360 / sides + (i % 2) * 180 / sides;  // every other ring is twisted half a step
        cell.style.transform = "translateZ(" + (-i * S).toFixed(1) + "px) rotateZ(" + turn.toFixed(2) + "deg) translateY(" +
          R.toFixed(1) + "px) rotateX(90deg)";
        tube.appendChild(cell);
      }
    }
    travel = rings * S;
    lastZ = null;
  }
  function place(z, fade) {
    z = Math.round(z * 2) / 2;
    if (z !== lastZ) { lastZ = z; tube.style.transform = "translate3d(0,0," + z + "px)"; }
    if (fade != null) scene.style.opacity = fade;
  }

  build();
  if ("ResizeObserver" in window) new ResizeObserver(function () { build(); if (driver && driver.refresh) driver.refresh(); }).observe(pin);

  var driver;
  if (mini) {
    var z = 0;
    FX.loop(root, function (dt) {
      z = (z + dt * S / 2600) % (2 * S);                     // one ring every 2.6 seconds; the pattern repeats every two rings
      place(P * 0.55 + z);
    });
    return;
  }
  var endShown = null, topBox = root.querySelector("[data-fade-out]");   // the title over the entrance fades as you fly in
  driver = FX.scroll(root, function (p) {
    var e = p * p * (3 - 2 * p) * 0.25 + p * 0.75;           // ease gently in and out of the flight
    place(P * 0.5 + e * travel, FX.clamp((1 - p) / 0.1, 0, 1).toFixed(2));
    if (topBox) topBox.style.opacity = FX.clamp(1 - p / 0.1, 0, 1).toFixed(2);
    var show = p > 0.9;
    if (endBox && show !== endShown) { endShown = show; endBox.classList.toggle("is-in", show); }
  });
};
