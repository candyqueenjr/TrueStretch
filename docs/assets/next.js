/* TrueStretch site: what happens after Download, and "is my file the real one?". No libraries, nothing is uploaded. */
(function () {
  "use strict";
  var doc = document, me = doc.currentScript, root = me.src.replace(/assets\/next\.js.*$/, "");
  var API = "https://api.github.com/repos/candyqueenjr/TrueStretch/releases?per_page=100";

  /* ---------- the window after a click on Download: the pictures of /download/, so there is one text to keep true ---------- */
  function open(steps) {
    var d = doc.createElement("dialog");
    d.className = "nxd";
    d.setAttribute("aria-labelledby", "nxd-h");
    d.innerHTML = '<button class="nxd-x" type="button" aria-label="Close">×</button><h2 id="nxd-h">It\'s downloading. Next:</h2>';
    d.appendChild(steps);
    var f = doc.createElement("p");
    f.className = "nxd-f";
    f.innerHTML = '<button class="btn btn-red" type="button"><span class="face">Got it</span></button><a href="' + root + 'download/#check">Check your file</a>';
    d.appendChild(f);
    doc.body.appendChild(d);
    var close = function () { d.close(); };
    d.querySelector(".nxd-x").addEventListener("click", close);
    f.querySelector("button").addEventListener("click", close);
    d.addEventListener("click", function (e) { if (e.target === d) close(); });
    d.addEventListener("close", function () { d.remove(); });
    d.showModal();
  }
  var here = doc.getElementById("next");
  if (!here && window.fetch && window.DOMParser && window.HTMLDialogElement) {
    var page = null;
    var load = function () {
      page = page || fetch(root + "download/").then(function (r) { return r.ok ? r.text() : Promise.reject(); }).then(function (t) {
        var n = new DOMParser().parseFromString(t, "text/html").getElementById("next");
        Array.prototype.forEach.call(n.querySelectorAll("img"), function (i) { i.src = root + i.getAttribute("src").replace("../", ""); });
        return n;
      });
      return page;
    };
    Array.prototype.forEach.call(doc.querySelectorAll('a[href$="/TrueStretch.exe"]'), function (a) {
      a.addEventListener("pointerenter", function () { load().catch(function () { page = null; }); }, { once: true });
      a.addEventListener("click", function () {            /* the download itself is the link's own job */
        load().then(function (n) { if (!doc.querySelector(".nxd")) open(doc.importNode(n, true)); }).catch(function () { page = null; });
      });
    });
  }

  /* ---------- the file check ---------- */
  var box = doc.getElementById("chk");
  if (!box || !window.fetch) return;
  var head = box.querySelector("strong"), text = box.querySelector("span"), input = box.querySelector("input"), list = null;
  function releases() {
    list = list || fetch(API).then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("GitHub")); })
      .catch(function (e) { list = null; throw e; });
    return list;
  }
  function say(kind, h, t) { box.className = "chk " + kind; head.textContent = h; text.textContent = t; }
  releases().then(function (all) {
    var now = all.filter(function (r) { return !r.prerelease && !r.draft; })[0];
    var exe = now && now.assets.filter(function (a) { return a.name === "TrueStretch.exe"; })[0];
    if (!exe || !exe.digest) return;
    var sha = exe.digest.replace("sha256:", "");
    doc.getElementById("chk-v").textContent = now.tag_name.replace(/^v/, "");
    doc.getElementById("chk-sha").textContent = sha;
    var vt = doc.getElementById("chk-vt");
    vt.href = "https://www.virustotal.com/gui/file/" + sha;
    doc.getElementById("chk-now").hidden = false;
  }).catch(function () {});
  function check(file) {
    if (!file) return;
    if (!window.crypto || !crypto.subtle) return say("bad", "This browser can't check files", "Try another browser, or compare the SHA-256 by hand.");
    if (file.size > 300e6) return say("bad", "Not a TrueStretch file", file.name + " is far too big. Don't run it as TrueStretch.");
    say("", "Checking…", file.name);
    Promise.all([file.arrayBuffer().then(function (b) { return crypto.subtle.digest("SHA-256", b); }), releases()]).then(function (got) {
      var sha = Array.prototype.map.call(new Uint8Array(got[0]), function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
      var hit = null, latest = got[1].filter(function (r) { return !r.prerelease && !r.draft; })[0];
      got[1].forEach(function (r) {
        r.assets.forEach(function (a) { if (/\.exe$/.test(a.name) && a.digest === "sha256:" + sha && !hit) hit = r; });
      });
      if (hit) {
        var v = hit.tag_name.replace(/^v/, "");
        say("good", "This is the real TrueStretch " + v, hit === latest ? "Exactly the file GitHub built and published, bit for bit." :
          "Exactly the file GitHub published. A newer version is out: it updates itself when you open it.");
      } else {
        say("bad", "This isn't a file we published", "Don't run it. Delete it and download TrueStretch again from this page.");
      }
    }).catch(function () { say("bad", "Couldn't check it", "GitHub's list didn't load. Check your connection and drop the file again."); });
  }
  input.addEventListener("change", function () { check(input.files[0]); input.value = ""; });
  ["dragover", "dragleave", "drop"].forEach(function (n) {
    box.addEventListener(n, function (e) {
      e.preventDefault();
      box.classList.toggle("over", n === "dragover");
      if (n === "drop") check(e.dataTransfer.files[0]);
    });
  });
})();
