/* Sparkle: brings a still product photo to life as the visitor scrolls, without moving the product. Three quiet layers:
   - a soft band of light that sweeps across the metal (held to the metal by a mask made from the photo itself),
   - a few brief star glints on the stone's brightest facets,
   - a slight parallax drift of the photo.
   Markup: an empty .fx-sparkle inside the picture's frame, next to the <img>:
     data-gold / data-gold-tall    the metal masks (see-through WebP, same framing as the photo and its tall version)
     data-glints / data-glints-tall  "x,y;x,y" facet points as parts of the photo's width and height
     data-size / data-size-tall    the photo's own width x height (to place the glints where the photo is cropped)
     data-tall                     the media query that picks the tall photo (the same one as its <picture>)
   Plain version (reduced motion, ?plain=1): nothing; the still photo is the page. */
FX.effects.sparkle = function (root, FX) {
  "use strict";
  if (FX.plain) return;
  var d = root.dataset, frame = root.parentElement, img = frame.querySelector("img");
  var tall = d.tall && window.matchMedia(d.tall).matches;
  var mask = tall ? d.goldTall : d.gold, size = ((tall ? d.sizeTall : d.size) || "1920x1200").split("x").map(Number);
  var pts = ((tall ? d.glintsTall : d.glints) || "").split(";").filter(Boolean).map(function (p) { return p.split(",").map(Number); });

  var sweep = FX.el("div", "fx-sparkle-sweep");
  if (mask) { sweep.style.webkitMaskImage = sweep.style.maskImage = "url(" + FX.pic(mask) + ")"; }
  root.appendChild(sweep);
  var glints = pts.map(function (p, i) {
    var g = FX.el("i", "fx-glint"); root.appendChild(g);
    return { el: g, x: p[0], y: p[1], phase: i * 1.9 + 0.6, speed: 5.5 + (i % 3) * 1.3, last: -1 };
  });
  root.classList.add("is-live");

  function place() {      // the photo is drawn to cover its frame: put each glint where its facet lands
    var W = frame.clientWidth, H = frame.clientHeight, s = Math.max(W / size[0], H / size[1]);
    var ox = (W - size[0] * s) / 2, oy = (H - size[1] * s) / 2;
    glints.forEach(function (g) { g.el.style.left = (ox + g.x * size[0] * s).toFixed(1) + "px"; g.el.style.top = (oy + g.y * size[1] * s).toFixed(1) + "px"; });
  }
  place();
  if ("ResizeObserver" in window) new ResizeObserver(place).observe(frame);

  var lastP = -1, intro = 0;
  function show(p) {
    // the sweep crosses once over the first screen of scrolling (and once on its own as the page opens)
    var sw = Math.max(p * 1.15, intro);
    sweep.style.backgroundPosition = (115 - 130 * Math.min(1, sw)).toFixed(1) + "% 0";
    sweep.style.opacity = sw > 0 && sw < 1 ? 1 : 0;
    glints.forEach(function (g) {
      var k = Math.pow(Math.max(0, Math.sin(p * g.speed * Math.PI + g.phase)), 14);    // short, separate flashes as you scroll
      k = Math.round(k * 40) / 40;
      if (k !== g.last) { g.last = k; g.el.style.opacity = k; g.el.style.transform = "scale(" + (0.4 + 0.8 * k).toFixed(2) + ") rotate(" + (p * 40).toFixed(1) + "deg)"; }
    });
    var y = (p * 36).toFixed(1) + "px";                                                  // parallax: the photo drifts a little slower than the page
    if (img) img.style.translate = "0 " + y;
    root.style.translate = "0 " + y;
  }
  function onScroll() {
    var p = FX.clamp(window.pageYOffset / Math.max(1, window.innerHeight), 0, 1);
    if (p !== lastP) { lastP = p; show(p); }
  }
  window.addEventListener("scroll", function () { requestAnimationFrame(onScroll); }, { passive: true });
  onScroll();

  // one slow pass of light as the photo opens, so a visitor who doesn't scroll still sees the metal catch the light
  var t0 = 0;
  setTimeout(function () {
    function step(t) {
      if (!t0) t0 = t;
      intro = Math.min(1, (t - t0) / 1800);
      lastP = -1; onScroll();
      if (intro < 1) requestAnimationFrame(step); else { intro = 0; lastP = -1; onScroll(); }
    }
    requestAnimationFrame(step);
  }, 1500);
};
