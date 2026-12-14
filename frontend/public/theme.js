/*
 * Darstellung (hell/dunkel/automatisch) anwenden, bevor die Seite gezeichnet wird –
 * verhindert ein kurzes Aufblitzen in der falschen Farbe. Die Wahl liegt im Browser dieses
 * Geräts (localStorage "vamireo.theme"); ohne Eintrag gilt die Einstellung des Geräts.
 */
(function () {
  try {
    var mode = window.localStorage.getItem("vamireo.theme");
    if (mode === "light" || mode === "dark") document.documentElement.setAttribute("data-theme", mode);
  } catch (e) {
    /* kein Speicher verfügbar: automatisch */
  }
})();
