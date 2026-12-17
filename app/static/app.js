// QualityTrack: two small helpers. Loaded as a file because the Content Security
// Policy allows no inline scripts.
(function () {
  "use strict";

  // A form marked data-once sends only once: the button is disabled after the
  // first submit, so a double click cannot save the same test run twice.
  document.querySelectorAll("form[data-once]").forEach(function (form) {
    form.addEventListener("submit", function () {
      form.querySelectorAll("button[type=submit]").forEach(function (button) {
        button.disabled = true;
        button.textContent = "Saving…";
      });
    });
  });

  // FR-23: the board fetches its columns again every few seconds. It pauses
  // while the tab is hidden and says when the last update arrived.
  var live = document.querySelector("[data-live-url]");
  if (!live) return;
  var url = live.getAttribute("data-live-url");
  var seconds = parseInt(live.getAttribute("data-live-seconds"), 10) || 5;
  var label = document.querySelector("[data-live-status]");

  function show(text) { if (label) label.textContent = text; }

  function refresh() {
    if (document.hidden) return;
    fetch(url, { credentials: "same-origin", cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error(response.status);
        return response.text();
      })
      .then(function (html) {
        live.innerHTML = html; // server-rendered and escaped by Jinja
        show("Live: updated " + new Date().toLocaleTimeString());
      })
      .catch(function () { show("Live: could not update, trying again…"); });
  }

  setInterval(refresh, seconds * 1000);
  document.addEventListener("visibilitychange", refresh);
})();
