/* Theme toggle and shared page helpers. Strings come from window.__I18N.ui. */
(function () {
  "use strict";
  var i18n = (window.__I18N && window.__I18N.ui) || {};
  var root = document.documentElement;
  var toggle = document.querySelector("[data-theme-toggle]");

  if (toggle) {
    var labelFor = function (theme) {
      return theme === "dark"
        ? (i18n.themeToLight || "Switch to light theme")
        : (i18n.themeToDark || "Switch to dark theme");
    };
    var sync = function () {
      toggle.setAttribute("aria-label", labelFor(root.dataset.theme));
      toggle.setAttribute("title", labelFor(root.dataset.theme));
    };
    sync();
    toggle.addEventListener("click", function () {
      var next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try { localStorage.setItem("as-theme", next); } catch (e) { /* storage unavailable */ }
      sync();
    });
  }

  var year = document.querySelector("[data-year]");
  if (year) year.textContent = String(new Date().getFullYear());
})();
