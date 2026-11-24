(function () {
  "use strict";

  var year = document.getElementById("y");
  if (year) year.textContent = String(new Date().getFullYear());

  document.querySelectorAll(".copy").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var text = btn.getAttribute("data-copy") || "";
      if (!text) {
        var pre = btn.parentElement;
        text = pre ? pre.innerText.replace(/^copy\s*/, "") : "";
      }
      navigator.clipboard.writeText(text).then(function () {
        var prev = btn.textContent;
        btn.textContent = "copied";
        setTimeout(function () { btn.textContent = prev; }, 1200);
      });
    });
  });

  var scenes = {
    page: {
      title: "Named files have to land.",
      lead: "Ask for a page. The turn cannot pass on css/js only. index.html must exist, parse, and match the delivery hash.",
      bar: "session · delivery",
      term:
        "<span class=\"prompt\">></span> <span class=\"cmd\">Create index.html, css/site.css. Tight, grainy, professional.</span>\n\n" +
        "write_file    index.html      <span class=\"ok\">created</span>\n" +
        "write_file    css/site.css    <span class=\"ok\">created</span>\n" +
        "syntax_check  index.html      <span class=\"ok\">ok</span>\n" +
        "delivery      index.html      required — present\n" +
        "html_smoke    index.html      <span class=\"ok\">pass</span>\n\n" +
        "<span class=\"ok\">Gate: passed</span>\n" +
        "<span class=\"dim\">A css-only turn would have been blocked.</span>"
    },
    patch: {
      title: "Surgical edits. Fuzzy locate.",
      lead: "apply_patch takes unified-diff hunks. Wrong @@ lines, blank context, and tab/space drift still find the site. If context fails, the gate sends the model back to read_file.",
      bar: "session · apply_patch",
      term:
        "<span class=\"prompt\">></span> <span class=\"cmd\">Tighten the hero. Do not rewrite the file.</span>\n\n" +
        "outline_file  index.html      h1, .stage, .gate-card\n" +
        "read_file     index.html      40–88\n" +
        "apply_patch   index.html      <span class=\"ok\">@@ fuzzy  +6  −4</span>\n" +
        "syntax_check  index.html      <span class=\"ok\">ok</span>\n\n" +
        "<span class=\"ok\">Gate: passed</span>\n" +
        "<span class=\"dim\">Whole-file rewrite was not required.</span>"
    },
    vision: {
      title: "A still in. A patch out.",
      lead: "VLM on :8081 describes the screenshot once. Qwen Coder gets text. Describe stays Q&A. “Fix this” opens edit tools — intent from your words, not from the caption.",
      bar: "session · vision :8081",
      term:
        "<span class=\"dim\">Loaded 1 image from your message</span>\n" +
        "<span class=\"dim\">Describing image(s) with vision model…</span>\n\n" +
        "<span class=\"prompt\">></span> <span class=\"cmd\">\"C:\\shots\\nav.png\" fix the overlapping header.</span>\n\n" +
        "vision        overlap at 48px  sticky nav vs hero\n" +
        "read_file     css/site.css     :root, .nav\n" +
        "apply_patch   css/site.css     <span class=\"ok\">+8  −3</span>\n" +
        "html_smoke    /               <span class=\"ok\">pass</span>\n\n" +
        "<span class=\"ok\">Gate: passed</span>\n" +
        "<span class=\"dim\">Image Q&A would have used no tools.</span>"
    },
    modes: {
      title: "An autonomy slider, not a takeover.",
      lead: "PLAN writes the approach with tools stripped. ASK may read. ACT may patch, and FULL may run a shell command after you confirm it.",
      bar: "session · modes",
      term:
        "<span class=\"prompt\">/plan</span>  How should we split the CSS without a rewrite?\n" +
        "<span class=\"dim\">tools: none</span>\n\n" +
        "<span class=\"prompt\">/ask</span>   Where is --nav defined, and who reads it?\n" +
        "read_file     css/site.css     1–80\n" +
        "<span class=\"dim\">tools: read only</span>\n\n" +
        "<span class=\"prompt\">/act</span>   Extract tokens. Confirm npm if needed.\n" +
        "apply_patch   css/site.css     <span class=\"ok\">+18  −9</span>\n" +
        "<span class=\"ok\">Gate: passed</span>"
    }
  };

  var term = document.getElementById("scene-term");
  var title = document.getElementById("scene-title");
  var lead = document.getElementById("scene-lead");
  var bar = document.getElementById("scene-bar");
  var tabs = document.querySelectorAll(".scene-nav [data-scene]");

  function show(id) {
    var s = scenes[id];
    if (!s || !term) return;
    title.textContent = s.title;
    lead.textContent = s.lead;
    bar.textContent = s.bar;
    term.innerHTML = s.term;
    tabs.forEach(function (t) {
      t.setAttribute("aria-selected", t.getAttribute("data-scene") === id ? "true" : "false");
    });
  }

  if (term) {
    show("page");
    tabs.forEach(function (t) {
      t.addEventListener("click", function () {
        show(t.getAttribute("data-scene"));
      });
    });
  }
})();
