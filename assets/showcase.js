/* /styles/: the "Feel" buttons above the tiles show only the styles with that feel. */
(function () {
  "use strict";
  var bar = document.querySelector(".fx-filter"), tiles = [].slice.call(document.querySelectorAll(".fx-tile")), count = document.getElementById("fx-count");
  if (!bar || !tiles.length) return;
  var chips = [].slice.call(bar.querySelectorAll(".fx-chip"));
  bar.hidden = false;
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
