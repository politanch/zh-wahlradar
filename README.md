# ZH-Wahlradar 2027

[![Datenlauf](https://github.com/politanch/zh-wahlradar/actions/workflows/update-data.yml/badge.svg)](https://github.com/politanch/zh-wahlradar/actions/workflows/update-data.yml)
[![Dashboard](https://img.shields.io/badge/Dashboard-live-293c55)](https://politanch.github.io/zh-wahlradar/)
[![Wahl-Countdown](https://img.shields.io/endpoint?url=https%3A%2F%2Fpolitanch.github.io%2Fzh-wahlradar%2Fdata%2Fbadge-wahl.json)](https://politanch.github.io/zh-wahlradar/)
[![Code: MIT](https://img.shields.io/badge/Code-MIT-blue)](LICENSE)
[![Daten: CC0](https://img.shields.io/badge/Daten-CC0-lightgrey)](LICENSE-DATA.md)

**Wer erhält wie viel Aufmerksamkeit vor den Zürcher Regierungsratswahlen vom 4. April 2027?**

👉 Zum Dashboard: **https://politanch.github.io/zh-wahlradar/**

Das Wahlradar misst jeden Tag, wie oft die Kandidierenden auf Wikipedia aufgerufen werden, wie oft die Medien über sie berichten und wer auf Facebook und Instagram bezahlt für sich wirbt. Es zeigt nicht, wer gewinnt: Wer oft genannt wird, ist noch nicht gewählt, denn auch Kritik sorgt für Klicks und Schlagzeilen.

> **Experimentell.** Die Werte zeigen Tendenzen, keine exakten Messungen.

## Was gemessen wird

Jede Quelle ergibt eine eigene Rangliste. Die Werte werden nicht zusammengezählt oder gewichtet.

| | Was gezählt wird | Quelle |
|---|---|---|
| **Wikipedia** | Aufrufe der Wikipedia-Seite einer Person, nur von Menschen (ohne Bots) | Wikimedia |
| **Medien** | Online-Artikel, in denen eine Person genannt wird. Radio- und TV-Beiträge zählen, wenn sie eine eigene Webseite haben, etwa auf srf.ch. | Google News |
| **Werbung** | Bezahlte Anzeigen auf Facebook und Instagram im Kanton Zürich: Anzahl, Ausgaben und Reichweite, so wie Meta sie angibt (als Spannen) | Meta Ad Library |

Jede gezählte Meldung bleibt nachprüfbar: Das Dashboard zeigt Titel, Medium, einen kurzen Ausschnitt und den Link zum Originalartikel.

**Was fehlt:** Was nur in einer Sendung gesagt wird, Podcasts, gedruckte Zeitungen ohne Online-Ausgabe, gewöhnliche Social-Media-Beiträge (ohne bezahlte Werbung), Google-Suchanfragen und Fragen zu den Kandidierenden an KI-Chatbots wie ChatGPT.

Mehr dazu im Dashboard unter «Methode».

## Die Daten

Alle Daten liegen offen in diesem Repository und werden jeden Morgen automatisch aktualisiert:

- `public/data/history/`: ein Schnappschuss pro Tag mit den Rohwerten, Schlagzeilen und Anzeigen
- `public/data/ads.json`: alle erfassten Meta-Anzeigen, eine Zeile pro Anzeige, mit Person(en), Seite, Auftraggeber, Laufzeit, Ausgaben- und Impressionsspannen und Link zur Meta Ad Library
- `public/data/*.json`: die daraus berechneten Werte, die das Dashboard anzeigt

## Für Entwicklerinnen und Entwickler

Die Daten holt ein Python-Skript (`pipeline/`), das Dashboard ist eine React-App (`src/`). Ein GitHub-Workflow führt das Skript täglich aus und veröffentlicht die Seite auf GitHub Pages.

```bash
pip install -r pipeline/requirements.txt
cp .env.example .env              # WIKIMEDIA_USER_AGENT setzen, META_ACCESS_TOKEN optional
npm install
npm run dev                       # Dashboard lokal unter http://localhost:5173
npm run test:pipeline             # Tests
```

Kandidierende, Suchbegriffe und markierte Ereignisse stehen in `pipeline/config.json`.

## Lizenz

- Code: MIT, siehe [LICENSE](LICENSE)
- Eigene Daten (Zählungen und berechnete Werte): CC0, frei nutzbar ohne Bedingungen. Schlagzeilen, Ausschnitte, Meta-Daten und das Logo gehören Dritten, siehe [LICENSE-DATA.md](LICENSE-DATA.md).
