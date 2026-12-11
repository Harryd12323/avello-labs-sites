// Avello Labs site script, shared by every page. No cookies.
(function () {
  // Button counts: tells our own Worker "this button was used" and nothing else. No cookie, no ID, nothing about the
  // visitor or the page. The Worker keeps one total per button per day. Sent as plain text so the browser needs no
  // extra permission request, and with sendBeacon so it still goes out when the click leaves the page.
  var eventsUrl = document.currentScript && document.currentScript.getAttribute("data-events");
  function tally(name) {
    try { if (eventsUrl && navigator.sendBeacon) navigator.sendBeacon(eventsUrl, JSON.stringify({ e: name })); } catch (e) {}
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a) return;
    var href = a.getAttribute("href");
    if (href.indexOf("tel:") === 0) tally("call");
    else if (href.indexOf("sms:") === 0) tally("text");
    else if (/#contact$/.test(href)) tally("book");          // every link to the contact section, whatever its wording
    else if (href === "/styles/") tally("examples");
  });

  document.querySelectorAll("[data-year]").forEach(function (el) { el.textContent = new Date().getFullYear(); });

  // Mobile menu
  var header = document.querySelector("header.site"), menuBtn = document.getElementById("menu-btn");
  if (header && menuBtn) {
    menuBtn.addEventListener("click", function () {
      var open = header.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    header.querySelectorAll(".site-nav a").forEach(function (a) {
      a.addEventListener("click", function () { header.classList.remove("open"); menuBtn.setAttribute("aria-expanded", "false"); });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && header.classList.contains("open")) {
        header.classList.remove("open"); menuBtn.setAttribute("aria-expanded", "false"); menuBtn.focus();
      }
    });
  }

  // Contact form: a short quiz, one question at a time (what they need, business, phone or email, optional note),
  // sent through Web3Forms, which emails it to harris@avellolabs.com. Without this script the page shows every
  // question at once as a plain form.
  // Visitors from the web apps page (/?offer=tool#contact) see the custom tool call instead of the site review: the
  // first question is skipped (they need a custom tool), the business is optional and the last question, about the
  // task, is required.
  // Visitors from the Fleet Insights page (/?offer=fleet#contact) see the free trial request: the first question is
  // skipped, an email is required (the license code is emailed) and the line about their trucks is optional.
  var form = document.getElementById("contact-form");
  var offer = form ? new URLSearchParams(location.search).get("offer") : null;
  var toolOffer = offer === "tool", fleetOffer = offer === "fleet";
  var thanks = fleetOffer ? "Thanks! We'll email you your license code within 1 business day."
                          : "Thanks! We'll get back to you within 1 business day to pick a time for your call.";
  if (toolOffer || fleetOffer) {
    document.querySelectorAll("[data-offer]").forEach(function (el) { el.hidden = el.getAttribute("data-offer").split(" ").indexOf(offer) < 0; });
  }
  if (fleetOffer) {
    form.subject.value = "Free trial request: Avello Fleet Insights";
    form.reach.placeholder = "you@company.com";
    form.message.placeholder = "For example, 8 trucks on Verizon Connect Reveal";
    document.getElementById("send-btn").firstChild.nodeValue = "Start my free trial\n";
  }
  if (toolOffer) {
    form.subject.value = "Free custom tool call request from the Avello Labs website";
    form.message.placeholder = "For example, booking jobs or tracking orders";
    document.getElementById("send-btn").firstChild.nodeValue = "Request my free call\n";
  }
  if (form) {
    var btn = document.getElementById("send-btn"), status = document.getElementById("form-status"), btnLabel = btn.innerHTML;
    var backBtn = document.getElementById("qz-back"), nextBtn = document.getElementById("qz-next"),
        meter = document.getElementById("qz-bar"), counter = document.getElementById("qz-count");
    var steps = [].slice.call(form.querySelectorAll(".qz-step")), at = 0, counted = {}, byPointer = false;
    // Tool and trial visitors have already said what they need, so their quiz starts at the business question.
    var knownNeed = toolOffer ? "A custom tool" : fleetOffer ? "Avello Fleet Insights free trial" : "";
    if (knownNeed) { var skipped = steps.shift(); skipped.hidden = true; skipped.disabled = true; }
    function show(kind, html) { status.className = "form-status " + kind; status.innerHTML = html; }
    function fieldOf(step) { return step.querySelector("input:checked") || step.querySelector("input"); }

    // What's wrong with one question's answer, or "" when it's fine.
    function problem(step) {
      var key = step.getAttribute("data-step"), v = key === "need" ? "" : form[key].value.trim();
      if (key === "need") return form.querySelector("input[name=need]:checked") ? "" : "Please pick one.";
      if (key === "business") return toolOffer || fleetOffer || v ? "" : "Please enter your business's name or website.";
      if (key === "reach") {
        var isEmail = /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(v);
        var isPhone = !isEmail && /^[\d\s().+-]+$/.test(v) && v.replace(/\D/g, "").length >= 10;
        if (fleetOffer) return isEmail ? "" : "Please enter a valid email address.";
        return isEmail || isPhone ? "" : "Please enter a phone number or an email address.";
      }
      return !toolOffer || v ? "" : "Please tell us about the task in a line.";
    }
    function check(step) {
      var msg = problem(step), key = step.getAttribute("data-step"), el = fieldOf(step);
      document.getElementById("err-" + key).textContent = msg;
      if (key !== "need") { if (msg) el.setAttribute("aria-invalid", "true"); else el.removeAttribute("aria-invalid"); }
      if (msg) el.focus();
      return !msg;
    }
    function showStep(i, focus) {
      at = i;
      steps.forEach(function (s, j) { s.hidden = j !== i; });
      backBtn.hidden = i === 0; nextBtn.hidden = i === steps.length - 1; btn.hidden = !nextBtn.hidden;
      meter.max = steps.length; meter.value = i + 1;
      counter.textContent = "Question " + (i + 1) + " of " + steps.length;
      if (focus) fieldOf(steps[i]).focus();
    }
    function advance() {
      if (!check(steps[at])) return;
      // Each answered question is counted once per visit, so the totals show where people stop.
      var key = steps[at].getAttribute("data-step");
      if (!counted[key]) { counted[key] = true; tally("q_" + key); }
      showStep(at + 1, true);
    }
    document.getElementById("qz-top").hidden = false;
    form.classList.add("is-quiz");
    showStep(0, false);
    nextBtn.addEventListener("click", advance);
    backBtn.addEventListener("click", function () { showStep(at - 1, true); });
    // A tapped or clicked choice moves straight on. Choosing with the keyboard doesn't (arrow keys pass through every
    // choice on the way), so keyboard users press Next or Enter.
    form.addEventListener("pointerdown", function () { byPointer = true; });
    form.addEventListener("keydown", function (e) {
      byPointer = false;
      if (e.key === "Enter" && at < steps.length - 1 && e.target.matches("input")) { e.preventDefault(); advance(); }
    });
    form.addEventListener("click", function (e) {
      if (byPointer && e.target.name === "need" && e.target.checked) setTimeout(function () { if (steps[at].getAttribute("data-step") === "need") advance(); }, 180);
    });

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (at < steps.length - 1) { advance(); return; }
      for (var i = 0; i < steps.length; i++) {
        if (problem(steps[i])) { showStep(i, false); check(steps[i]); return; }
      }
      document.getElementById("err-message").textContent = "";
      var reach = form.reach.value.trim(), email = reach.indexOf("@") > 0 ? reach : "";

      // Honeypot: real visitors never see or tick this box, so a ticked box means a bot. Pretend it worked.
      if (form.botcheck.checked) { form.reset(); showStep(0, false); show("ok", thanks); return; }

      var key = form.access_key.value.trim();
      if (!key || key.indexOf("YOUR_") === 0) {
        show("bad", 'This form isn\'t switched on yet. Please email <a href="mailto:harris@avellolabs.com">harris@avellolabs.com</a> instead.');
        return;
      }

      btn.disabled = true; btn.textContent = "Sending…"; status.className = "form-status"; status.textContent = "";
      var data = {};
      new FormData(form).forEach(function (v, k) { data[k] = v; });
      if (knownNeed) data.need = knownNeed;
      // Web3Forms uses "email" as the reply-to address, so the box is sent on under the name that fits what was typed.
      delete data.reach;
      if (email) data.email = reach; else data.phone = reach;
      if (!data.message) delete data.message;
      fetch(form.action, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(data)
      })
        .then(function (r) { return r.json().then(function (d) { return r.ok && d.success; }); })
        .then(function (ok) {
          if (!ok) throw new Error("not sent");
          // They've asked for a call, so stop the quiz tip emails if they're getting them.
          if (email && form.dataset.tipsStop) fetch(form.dataset.tipsStop, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: email }) }).catch(function () {});
          tally("form");
          form.reset();
          showStep(0, false);
          show("ok", thanks);
        })
        .catch(function () {
          show("bad", 'Sorry, your message didn\'t send. Please try again, or email <a href="mailto:harris@avellolabs.com">harris@avellolabs.com</a>.');
        })
        .then(function () { btn.disabled = false; btn.innerHTML = btnLabel; });
    });
  }

  // Phone bar (call, text, main button): out of the way while someone is typing in a field, and while the home page's
  // hero button or the contact form is on screen, so the main button shows once at a time.
  var bar = document.getElementById("quick-bar");
  if (bar) {
    var typing = false, seen = [];
    var place = function () { bar.classList.toggle("is-away", typing || seen.length > 0); };
    var isField = function (el) { return el && el.matches && el.matches("input:not([type=checkbox]):not([type=radio]), textarea, select"); };
    document.addEventListener("focusin", function (e) { typing = isField(e.target); place(); });
    document.addEventListener("focusout", function () { typing = false; place(); });
    if ("IntersectionObserver" in window) {
      var watch = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          var i = seen.indexOf(en.target);
          if (en.isIntersecting && i < 0) seen.push(en.target); else if (!en.isIntersecting && i >= 0) seen.splice(i, 1);
        });
        place();
      });
      [document.querySelector(".hero-ctas .btn"), form].forEach(function (el) { if (el) watch.observe(el); });
    }
  }

  // Concept carousel: native scroll-snap handles touch swipe; arrows and keys step one card at a time.
  var track = document.getElementById("car-track");
  if (track) {
    var prev = document.getElementById("car-prev"), next = document.getElementById("car-next"),
        count = document.getElementById("car-count"), slides = track.querySelectorAll(".slide");
    var step = function () { return slides[0].getBoundingClientRect().width + parseFloat(getComputedStyle(track).columnGap || 0); };
    var update = function () {
      var max = track.scrollWidth - track.clientWidth - 2;
      prev.disabled = track.scrollLeft <= 2;
      next.disabled = track.scrollLeft >= max;
      count.textContent = Math.min(Math.round(track.scrollLeft / step()) + 1, slides.length) + " of " + slides.length;
    };
    var go = function (dir) { track.scrollBy({ left: dir * step() }); };
    prev.addEventListener("click", function () { go(-1); });
    next.addEventListener("click", function () { go(1); });
    track.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { e.preventDefault(); go(1); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); go(-1); }
      else if (e.key === "Home") { e.preventDefault(); track.scrollTo({ left: 0 }); }
      else if (e.key === "End") { e.preventDefault(); track.scrollTo({ left: track.scrollWidth }); }
    });
    track.addEventListener("scroll", function () { requestAnimationFrame(update); }, { passive: true });
    window.addEventListener("resize", update);
    update();

    // Lightbox: loads the full-length shot only when opened, phone or desktop to match the screen.
    var lb = document.getElementById("lightbox"), lbImg = document.getElementById("lb-img"),
        lbTitle = document.querySelector("#lb-title b"), lbScroll = document.getElementById("lb-scroll"),
        phone = window.matchMedia("(max-width: 39.99rem)");
    track.addEventListener("click", function (e) {
      var shot = e.target.closest(".shot");
      if (!shot) return;
      var kind = phone.matches ? "phone" : "desktop";
      lbImg.src = "/work/" + shot.dataset.key + "-" + kind + "-full.webp";
      lbImg.alt = "Full-length " + kind + " screenshot of the " + shot.dataset.kind.toLowerCase() + " concept design";
      lbTitle.textContent = shot.dataset.kind;
      lb.classList.toggle("phone", phone.matches);
      lbScroll.scrollTop = 0;
      lb.showModal();
    });
    document.getElementById("lb-close").addEventListener("click", function () { lb.close(); });
    lb.addEventListener("click", function (e) { if (e.target === lb) lb.close(); });
    lb.addEventListener("close", function () { lbImg.removeAttribute("src"); });
  }
})();
