/* /styles/: the "Feel" buttons above the tiles show only the styles with that feel. */
(function () {
  "use strict";
  var bar = document.querySelector(".fx-filter"), tiles = [].slice.call(document.querySelectorAll(".fx-tile")), count = document.getElementById("fx-count");
  if (!bar || !tiles.length) return;
  var chips = [].slice.call(bar.querySelectorAll(".fx-chip"));
  bar.addEventListener("click", function (e) {
    var chip = e.target.closest ? e.target.closest(".fx-chip") : null;
    if (!chip) return;
    var vibe = chip.getAttribute("data-vibe"), shown = 0;
    chips.forEach(function (c) { c.setAttribute("aria-pressed", c === chip ? "true" : "false"); });
    tiles.forEach(function (t) {
      var on = vibe === "all" || (" " + t.getAttribute("data-vibes") + " ").indexOf(" " + vibe + " ") >= 0;
      t.hidden = !on;
      if (on) shown++;
    });
    if (count) count.textContent = shown + (shown === 1 ? " style shown" : " styles shown");
  });
})();

/* Tap ahead: the moment a finger or mouse lands on a tile, fetch the full demo's page and its opening picture(s),
   so the demo is already there when it opens. Tiles list those pictures in data-warm (and data-warm-wide). */
(function () {
  "use strict";
  var FX = window.FX, done = {};
  function warm(tile) {
    var link = tile.querySelector(".fx-tile-link"), href = link && link.getAttribute("href");
    if (!href || done[href]) return;
    done[href] = true;
    var l = document.createElement("link");
    l.rel = "prefetch"; l.href = href;
    document.head.appendChild(l);
    var wide = window.innerWidth > 700 && tile.getAttribute("data-warm-wide");
    (wide || tile.getAttribute("data-warm") || "").split(" ").forEach(function (u) {
      if (u) new Image().src = FX && FX.pic ? FX.pic(u) : u;
    });
  }
  ["pointerenter", "touchstart", "focusin"].forEach(function (ev) {
    document.addEventListener(ev, function (e) {
      var t = e.target && e.target.closest ? e.target.closest(".fx-tile, .fx-site") : null;
      if (t) warm(t);
    }, { capture: true, passive: true });
  });
})();

/* "Which style fits your business?": three answers pick two or three tiles.
   Each tile says who it suits (data-for), how it feels (data-vibes) and how much work it is (data-weight, 1 to 3). */
(function () {
  "use strict";
  var form = document.getElementById("fx-pick"), out = document.getElementById("fx-pick-out");
  if (!form || !out) return;
  var KIND = { food: "food and drink", trades: "home services and building", health: "health and beauty", shops: "shops and makers", events: "photo, events and venues" };
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; }
  function has(list, word) { return (" " + (list || "") + " ").indexOf(" " + word + " ") >= 0; }
  function val(name) { var r = form.querySelector('input[name="' + name + '"]:checked'); return r ? r.value : ""; }

  function pick() {
    var kind = val("kind"), feel = val("feel"), budget = +val("budget");
    if (!kind || !feel || !budget) return;
    var rows = [].slice.call(document.querySelectorAll(".fx-tile")).map(function (t, i) {
      var w = +t.getAttribute("data-weight") || 1, k = has(t.getAttribute("data-for"), kind), f = has(t.getAttribute("data-vibes"), feel);
      return { t: t, i: i, w: w, k: k, f: f, score: (k ? 3 : 0) + (f ? 2 : 0) + (budget === 3 && w === 3 ? 1 : 0) };
    }).filter(function (r) { return r.w <= budget; });
    rows.sort(function (a, b) { return b.score - a.score || a.i - b.i; });
    rows = rows.slice(0, 3).filter(function (r, n) { return n < 2 || r.score > 0; });

    out.textContent = "";
    out.appendChild(el("h3", "fx-pick-h", "We'd start with these"));
    var list = el("ul", "fx-pick-list");
    rows.forEach(function (r) {
      var a = r.t.querySelector(".fx-tile-link"), li = el("li", "fx-pick-card");
      li.appendChild(el("h4", "", a.textContent));
      li.appendChild(el("p", "", r.t.querySelector(".fx-tile-body > p").textContent));
      var why = r.k && r.f ? "Suits " + KIND[kind] + ", and it has the " + feel + " feel you picked."
        : r.k ? "Suits " + KIND[kind] + "."
        : r.f ? "It has the " + feel + " feel you picked."
        : "A safe choice for almost any business.";
      li.appendChild(el("p", "fx-pick-why", why));
      var row = el("p", "fx-pick-links"), demo = el("a", "btn btn-ghost btn-small", "See the demo"), call = el("a", "btn btn-small", "Book a free call");
      demo.href = a.getAttribute("href"); call.href = "/#contact";
      demo.setAttribute("aria-label", "See the " + a.textContent + " demo");
      row.appendChild(demo); row.appendChild(call); li.appendChild(row);
      list.appendChild(li);
    });
    out.appendChild(list);
    var site = document.querySelector('.fx-site[data-for~="' + kind + '"] .fx-tile-link');
    if (site) {
      var p = el("p", "fx-pick-site", "See styles like these in a whole sample site: "), s = el("a", "text-link", site.textContent);
      s.href = site.getAttribute("href"); p.appendChild(s); out.appendChild(p);
    }
  }
  form.addEventListener("change", pick);
  form.addEventListener("submit", function (e) { e.preventDefault(); });
  pick();   // a browser may have kept earlier answers
})();
