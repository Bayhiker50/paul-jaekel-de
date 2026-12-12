# paul-jaekel-de

Statische Seite paul-jaekel.de (Cloudflare Worker, Auto-Deploy aus `main`).

## Blickweite: neue Ausgabe veröffentlichen

1. Ausgabe als `issues/<Wochenbeginn>.json` ablegen (Felder siehe Kopf von `tools/blickweite.py`; Beispiel: `issues/2026-12-05.json`).
2. Diagramm und Karte aus der Mail als `img/blickweite-<Wochenbeginn>-diagramm.webp` und `-karte.webp` ablegen (1320 px breit).
3. `python3 tools/blickweite.py issues/<Wochenbeginn>.json`
   Das legt `newsletter/<Wochenbeginn>.html` an, setzt die Ausgabe als „Aktuelle Ausgabe“ auf `newsletter/index.html`,
   schiebt die bisherige in „Frühere Ausgaben“ und aktualisiert Feed, Sitemap und den Link auf der Startseite.
4. Committen und nach `main` pushen. Cloudflare veröffentlicht von selbst.
