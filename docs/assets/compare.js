/* See your stretch: drag the line, pick a size (home page and guides). No libraries, nothing is sent anywhere. */
(function () {
  "use strict";
  function all(s, r) { return Array.prototype.slice.call(r.querySelectorAll(s)); }

  function setup(root) {
    var box = root.querySelector(".cmp"), at = 42, down = false;
    var wider = root.getAttribute("data-wide") || "wider", times = root.getAttribute("data-times") || "times wider";
    var words = root.querySelector(".cmp-k"), normal = root.querySelector(".cmp-own");
    var buttons = all(".cmp-b button", root), screens = all(".cmp-scr button", root);

    function show(v) {
      at = Math.max(0, Math.min(100, v));
      var w = box.clientWidth, tag = function (s) { return box.querySelector(s).offsetWidth + 44; };
      box.style.setProperty("--s", at + "%");
      box.setAttribute("aria-valuenow", Math.round(at));
      box.classList.toggle("no-n", w * at / 100 < tag(".cmp-tn"));
      box.classList.toggle("no-s", w * (100 - at) / 100 < tag(".cmp-ts"));
    }
    function to(e) {
      var r = box.getBoundingClientRect();
      box.classList.add("used");
      show((e.clientX - r.left) / r.width * 100);
    }
    box.addEventListener("pointerdown", function (e) {
      if (e.button) return;
      down = true;
      try { box.setPointerCapture(e.pointerId); } catch (err) { /* the drag still works inside the picture */ }
      to(e);
    });
    box.addEventListener("pointermove", function (e) { if (down) to(e); });
    ["pointerup", "pointercancel"].forEach(function (n) { box.addEventListener(n, function () { down = false; }); });
    box.addEventListener("keydown", function (e) {
      var step = { ArrowLeft: -4, ArrowRight: 4 }[e.key];
      if (!step) return;
      e.preventDefault();
      box.classList.add("used");
      show(at + step);
    });

    function pick(b) {
      var k = parseFloat(b.getAttribute("data-k"));
      buttons.forEach(function (o) { o.setAttribute("aria-pressed", String(o === b)); });
      box.style.setProperty("--k", k);
      words.textContent = k.toFixed(2) + "× " + wider;
      box.setAttribute("aria-valuetext", k.toFixed(2) + " " + times);
      show(at);
    }
    buttons.forEach(function (b) { b.addEventListener("click", function () { pick(b); }); });

    /* a guide with several screens: data-l = "size|how wide|level" for each of the four buttons */
    function screenOf(s) {
      screens.forEach(function (o) { o.setAttribute("aria-pressed", String(o === s)); });
      normal.textContent = s.getAttribute("data-n");
      s.getAttribute("data-l").split(";").forEach(function (line, i) {
        var part = line.split("|"), b = buttons[i];
        b.setAttribute("data-k", part[1]);
        b.firstChild.nodeValue = part[0];
        b.querySelector("small").textContent = parseFloat(part[1]).toFixed(2) + "× " + wider + ", " + part[2];
      });
      pick(buttons.filter(function (b) { return b.getAttribute("aria-pressed") === "true"; })[0] || buttons[1]);
    }
    screens.forEach(function (s) { s.addEventListener("click", function () { screenOf(s); }); });
    if (screens.length) {                    /* start with the visitor's own screen when it is one of these */
      var r = window.devicePixelRatio || 1, own = [Math.round(screen.width * r), Math.round(screen.height * r)];
      var mine = screens.filter(function (s) {
        var n = s.getAttribute("data-n").split(" × ");
        return Math.abs(n[0] - own[0]) < 3 && Math.abs(n[1] - own[1]) < 3;
      })[0];
      if (mine) screenOf(mine);
    }
    window.addEventListener("resize", function () { show(at); });
    show(at);
  }
  all(".see", document).forEach(function (r) { if (r.querySelector(".cmp")) setup(r); });
})();
