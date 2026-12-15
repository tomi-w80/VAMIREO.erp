# Werkzeuge

## Handbuchbilder

Neue oder geänderte Masken kommen im selben Pull Request als Bildschirmfoto ins Handbuch
(`docs/bilder/`, Bildunterschrift mit „(Demodaten)“). Nur synthetische Daten;
jedes Bild vor dem Einchecken ansehen.

Die Bildschirmfotos der ERP-Kapitel stammen in Version 0.1.0 aus VAMIREO 0.37.5. Die Werkzeuge für
neue Aufnahmen (`handbuch_demodaten.py` für zusätzliche Demodaten, `handbuch-bilder.cjs` für die
Aufnahme mit Playwright) folgen mit Version 0.2.0, zusammen mit neuen Bildern aller Masken.

`image-rechte.sh` prüft in der CI, ob der Benutzer in den Containern die Programmdateien lesen darf;
`handbuch-hinweis.sh` weist in Pull Requests auf Oberflächenänderungen ohne Handbuchänderung hin.

`test_handbuch.py` prüft, dass jedes eingebundene Bild vorhanden ist und kein Bild ungenutzt im
Ordner liegt.
