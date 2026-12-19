// Light / dark theme. Loaded in <head> without defer, so the theme is set before the page
// is drawn and nothing flashes. The colours are in style.css under [data-theme="dark"].
(function () {
  "use strict";
  var KEY = "theme";
  var system = window.matchMedia("(prefers-color-scheme: dark)");

  // The visitor's choice, or null. Reading can fail when the browser blocks storage.
  function saved() {
    try {
      var value = localStorage.getItem(KEY);
      return value === "dark" || value === "light" ? value : null;
    } catch (error) {
      return null;
    }
  }

  function show(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    var button = document.querySelector("[data-theme-toggle]");
    if (!button) return; // still in <head>
    var label = "Switch to " + (theme === "dark" ? "light" : "dark") + " theme";
    button.setAttribute("aria-label", label);
    button.title = label;
  }

  function update() { show(saved() || (system.matches ? "dark" : "light")); }

  update();
  document.addEventListener("DOMContentLoaded", update);
  window.addEventListener("pageshow", update); // "Back" can bring an old copy of a page
  window.addEventListener("storage", update); // changed in another tab
  system.addEventListener("change", update);

  document.addEventListener("click", function (event) {
    if (!event.target.closest("[data-theme-toggle]")) return;
    var theme = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    try { localStorage.setItem(KEY, theme); } catch (error) { /* then only for this page */ }
    show(theme);
  });
})();
