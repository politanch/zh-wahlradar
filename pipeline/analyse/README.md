# Zweiwochen-Analyse (Prototyp)

1. `fakten.py` rechnet aus `public/data` alle Zahlen für den Zeitraum (letzte 14 Bezugstage, Vorperiode,
   Medien erst ab vollständiger Erfassung). Jede Zahl ist ein Fakt mit ID, Anzeigeform und Quellenlink.
2. `entwurf.py` gibt die Fakten an Claude. Das Modell schreibt Text mit Platzhaltern `[[fakt-id]]`, nie Ziffern.
3. Die Prüfung lehnt den Text ab bei Ziffern ausserhalb von Platzhaltern, unbekannten IDs oder Begriffen wie
   Rang, Index, Umfrage. Das Modell bekommt die Fehler und darf zweimal korrigieren.
4. Die Platzhalter werden durch Wert und Link ersetzt; der Hinweis zu Methode und Grenzen ist fester Text.
5. `.github/workflows/analyse.yml` legt das Ergebnis alle zwei Wochen als Pull Request vor. Publiziert wird erst
   durch Mergen.

Lokal ohne Modell testen: `python pipeline/analyse/entwurf.py --text platzhalter.md --aus /tmp/analyse`
