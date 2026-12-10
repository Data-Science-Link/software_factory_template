/* Theme cycle, copy buttons, and show-more. Pages stay readable with this file blocked. */
(function () {
  var KEY = "factory-site-theme";
  var ORDER = ["auto", "light", "dark"];
  var root = document.documentElement;
  var button = document.getElementById("theme-toggle");

  function systemDark() {
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  function current() {
    var theme = root.getAttribute("data-theme");
    return theme === "light" || theme === "dark" ? theme : "auto";
  }
  function apply(theme) {
    if (theme === "light" || theme === "dark") root.setAttribute("data-theme", theme);
    else root.removeAttribute("data-theme");
    if (!button) return;
    var label = "Theme: " + theme;
    button.textContent = label;
    button.setAttribute("aria-label", label);
    var dark = theme === "dark" || (theme === "auto" && systemDark());
    button.setAttribute("aria-pressed", dark ? "true" : "false");
  }
  var saved = "auto";
  try { saved = localStorage.getItem(KEY) || "auto"; } catch (e) {}
  apply(saved === "light" || saved === "dark" ? saved : "auto");
  if (button) {
    button.addEventListener("click", function () {
      var next = ORDER[(ORDER.indexOf(current()) + 1) % ORDER.length];
      try {
        if (next === "auto") localStorage.removeItem(KEY);
        else localStorage.setItem(KEY, next);
      } catch (e) {}
      apply(next);
    });
  }

  function fallbackCopy(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "absolute";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(area);
    return ok;
  }
  document.querySelectorAll(".copy-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var source = document.getElementById(btn.getAttribute("data-copy-source") || "");
      if (!source) return;
      var text = source.textContent || "";
      function done(ok) {
        if (!ok) return;
        var previous = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(function () { btn.textContent = previous; }, 1400);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { done(true); }).catch(function () {
          done(fallbackCopy(text));
        });
      } else {
        done(fallbackCopy(text));
      }
    });
  });

  document.querySelectorAll("[data-show-more]").forEach(function (btn) {
    var panel = document.getElementById(btn.getAttribute("aria-controls") || "");
    if (!panel) return;
    btn.setAttribute("aria-expanded", "true");
    btn.addEventListener("click", function () {
      var open = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", open ? "false" : "true");
      panel.hidden = open;
    });
  });
})();
