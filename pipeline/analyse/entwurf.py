"""Entwurf der Zweiwochen-Analyse: Fakten -> Text vom Sprachmodell -> Prüfung -> Markdown.

Das Modell schreibt nie eigene Zahlen. Es setzt Platzhalter [[fakt-id]], die hier durch den
berechneten Wert samt Quellenlink ersetzt werden. Die Prüfung weist jeden Entwurf zurück, der
Ziffern ausserhalb von Platzhaltern, unbekannte Platzhalter oder verbotene Begriffe enthält.
Der Entwurf geht danach als Pull Request zur Freigabe an einen Menschen, nie direkt online.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakten import REPO, SEITE, rechne  # noqa: E402

MODELL = os.environ.get("ANALYSE_MODELL", "claude-opus-5-5")
PLATZHALTER = re.compile(r"\[\[([a-z0-9._\-]+)\]\]")
# Begriffe, die Ränge oder Gesamtwerte über Kanäle nahelegen, oder Quellen, die nicht vorkommen sollen
VERBOTEN = [r"\bindex", r"\brang", r"\brangliste", r"\bgesamtwert", r"\bgesamtaufmerksamkeit", r"\bsieger",
            r"\bfavorit", r"\bspitzenreiter", r"\bumfrage", r"\bsotomo", r"\bgoogle[- ]?trends", r"\bgoogle-suche",
            r"\bwahlchancen", r"\bprognose"]

SYSTEM = """Du schreibst für politan den Zweiwochen-Rückblick des ZH-Wahlradars, eines experimentellen
Monitors der öffentlichen Aufmerksamkeit für die Kandidierenden der Zürcher Regierungsratswahl.

Harte Regeln:
1. Schreibe KEINE Ziffern und keine Zahlwörter für Messwerte. Jede Zahl, jedes Datum und jeden Betrag
   setzt du als Platzhalter [[fakt-id]] aus der Faktenliste ein. Der Platzhalter wird später durch den
   Wert mit Quellenlink ersetzt (Feld «anzeige»). Zahlen-Fakten haben keine Einheit: schreibe sie selbst
   dahinter, grammatisch passend («mit [[medien.x.summe]] Beiträgen»). Erfinde keine IDs.
2. Vergleiche nur innerhalb eines Kanals (Wikipedia, Medien, Werbung). Kein Gesamturteil, kein Rang über
   Kanäle, keine Aussagen über Wahlchancen. Aufmerksamkeit ist nicht Zustimmung.
3. Erkläre nichts, was die Daten nicht zeigen. Wenn du einen Grund für einen Ausschlag nennst, dann nur
   mit einem Medienbeitrag als Beleg ([[beitrag.N]]), und formuliere vorsichtig («fällt zusammen mit»).
4. Bei Personen mit kontext_pflicht=true sind Medienzählungen unsicherer (häufiger Name); erwähne das,
   wenn du ihre Medienwerte nennst. Kleine Werte (unter etwa zwanzig Aufrufen am Tag) nicht dramatisieren.
5. Werbeausgaben sind Spannen von Meta; nenne sie immer als Spanne. Keine Warnungen oder Vorwürfe.

Stil:
- Schreib wie eine gute Zürcher Lokalredaktion: konkret, lebendig, mit Gespür für den Ort. Beginne mit
  einer Szene oder Beobachtung aus den Belegen, nicht mit «Im Zeitraum vom …».
- Verankere die Zahlen in Zürich: Kantonsrat, Direktionen, Gemeinden, Regionen (Oberland, Glattal,
  Unterland, Stadt), Sendungen und Zeitungen, die in den Belegen vorkommen. Erfinde keine Orte oder
  Ereignisse, die nicht in den Belegen stehen.
- Kurze Sätze, aktive Verben, ab und zu ein trockener Zwischenton. Keine Fachsprache wie «Bezugstag».
- Zwischentitel dürfen originell sein, solange klar bleibt, um welchen Kanal es geht.
- Trotzdem nüchtern: keine Häme, keine Wertung von Personen, kein Clickbait. Schweizer Rechtschreibung (ss).

Format (Markdown, höchstens etwa 500 Wörter):
- Erste Zeile: ein Titel als «# …» (ohne Platzhalter).
- Ein Lead-Absatz, dann je ein Abschnitt zu Wikipedia, Medien und Werbung auf Meta.
- Zum Schluss «## Was auffällt» mit zwei bis vier Stichpunkten, jeder mit einem Beleg.
Den Hinweis zu Methode und Grenzen fügt das System selbst an, schreibe ihn nicht."""


def pruefe(text: str, fakten: dict) -> list[str]:
    fehler = []
    for fid in PLATZHALTER.findall(text):
        if fid not in fakten:
            fehler.append(f"Unbekannter Platzhalter [[{fid}]]")
    ohne = PLATZHALTER.sub("", text)
    if "[[" in ohne or "]]" in ohne:
        fehler.append("Fehlerhafter Platzhalter (eckige Klammern ohne gültige ID)")
    for m in re.finditer(r"\d+", ohne):
        kontext = ohne[max(0, m.start() - 30): m.end() + 30].replace("\n", " ")
        fehler.append(f"Ziffer ausserhalb eines Platzhalters: «…{kontext}…»")
    low = ohne.lower()
    for muster in VERBOTEN:
        if re.search(muster, low):
            fehler.append(f"Verbotener Begriff: {muster.strip(chr(92) + 'b')}")
    return fehler


def setze_ein(text: str, fakten: dict) -> str:
    def ersetze(m):
        f = fakten[m.group(1)]
        return f"[{f['anzeige']}]({f['quelle']})" if f["anzeige"] else ""
    return PLATZHALTER.sub(ersetze, text)


def nutzer_nachricht(daten: dict) -> str:
    kurz = {k: {"anzeige": v["anzeige"], "beschreibung": v["beschreibung"]} | (
        {"wert": v["wert"]} if k.endswith("reihenfolge") else {}) for k, v in daten["fakten"].items()}
    return ("Kandidierende:\n" + json.dumps(daten["kandidierende"], ensure_ascii=False) +
            "\n\nFaktenliste (nur diese IDs verwenden):\n" + json.dumps(kurz, ensure_ascii=False, indent=0) +
            "\n\nSchreibe jetzt den Rückblick.")


def frage_modell(daten: dict, fehler_vorher: list[str] | None = None, entwurf_vorher: str | None = None) -> str:
    import anthropic  # nur nötig, wenn wirklich das Modell gefragt wird

    client = anthropic.Anthropic()  # liest ANTHROPIC_API_KEY
    nachrichten = [{"role": "user", "content": nutzer_nachricht(daten)}]
    if fehler_vorher:
        nachrichten += [{"role": "assistant", "content": entwurf_vorher},
                        {"role": "user", "content": "Die automatische Prüfung hat den Entwurf abgelehnt:\n- " +
                         "\n- ".join(fehler_vorher) + "\nSchreibe den ganzen Text korrigiert neu."}]
    antwort = client.beta.messages.create(
        model=MODELL,
        max_tokens=16000,
        output_config={"effort": "high"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        messages=nachrichten,
    )
    if antwort.stop_reason == "refusal":
        raise RuntimeError("Das Modell hat die Anfrage abgelehnt.")
    return "".join(b.text for b in antwort.content if b.type == "text").strip()


def hinweis(daten: dict) -> str:
    f = daten["fakten"]
    return f"""---

**Zu diesem Text.** Der ZH-Wahlradar ist ein Experiment. Er misst Aufmerksamkeit, nicht Zustimmung, und
sagt nichts über Wahlchancen. Die Kanäle stehen nebeneinander und werden nicht verrechnet. Wikipedia zählt
Aufrufe von Menschen (ohne erkannte Bots); ohne Artikel und daher ohne Wert: {f['wiki.ohne_artikel']['anzeige'] or 'niemand'}.
Medien zählt Beiträge, die Google News findet, vollständig erst ab {f['medien.start']['anzeige']}; bei häufigen Namen sind Fehlzuordnungen
möglich. Werbung zeigt, was die Meta-Werbebibliothek für Zürich ausweist, Beträge als Spannen.

Alle Zahlen wurden aus den offenen Daten gerechnet ([Fakten zu diesem Text]({SEITE}rueckblick/{daten['zeitraum']['ende']}/fakten.json), [Daten und Code]({REPO})),
jede ist mit ihrer Quelle verlinkt. Den Text hat ein Sprachmodell (Claude) aus diesen Fakten entworfen;
eine Person von politan hat ihn geprüft und freigegeben. Fehler bitte an [politan]({REPO}/issues).
"""


def baue(daten: dict, text: str) -> str:
    z = daten["zeitraum"]
    titel = f"Wahlradar-Rückblick {z['start']} bis {z['ende']}"
    zeilen = text.strip().splitlines()
    if zeilen and zeilen[0].startswith("# "):
        titel, text = zeilen[0][2:].strip(), "\n".join(zeilen[1:])
    kopf = (f"---\ntitel: \"{titel}\"\nzeitraum: [{z['start']}, {z['ende']}]\n"
            f"daten_stand: \"{daten['daten_stand']}\"\nmodell: \"{MODELL}\"\nstatus: entwurf\n---\n\n")
    return kopf + f"# {titel}\n\n" + setze_ein(text, daten["fakten"]).strip() + "\n\n" + hinweis(daten)


def trage_ein(pfad: Path, daten: dict, md: str):
    """Ausgabe ins Archiv der Seite aufnehmen (sichtbar erst, wenn der PR gemergt ist)."""
    idx = json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {"ausgaben": []}
    titel = re.search(r'^titel: "(.*)"$', md, re.M).group(1)
    z = daten["zeitraum"]
    eintrag = {"datum": z["ende"], "titel": titel, "zeitraum": [z["start"], z["ende"]]}
    idx["ausgaben"] = sorted([e for e in idx["ausgaben"] if e["datum"] != z["ende"]] + [eintrag],
                             key=lambda e: e["datum"], reverse=True)
    pfad.write_text(json.dumps(idx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--daten", default="public/data")
    ap.add_argument("--bis", default=None)
    ap.add_argument("--text", help="Platzhaltertext aus Datei statt vom Modell (zum Testen)")
    ap.add_argument("--aus", default="public/rueckblick")
    a = ap.parse_args()

    daten = rechne(Path(a.daten), a.bis)
    if a.text:
        text = Path(a.text).read_text(encoding="utf-8")
        fehler = pruefe(text, daten["fakten"])
    else:
        text, fehler = None, None
        for _ in range(3):  # höchstens zwei Korrekturrunden
            text = frage_modell(daten, fehler, text)
            fehler = pruefe(text, daten["fakten"])
            if not fehler:
                break
    if fehler:
        print("Entwurf abgelehnt:\n- " + "\n- ".join(fehler), file=sys.stderr)
        sys.exit(1)

    ziel = Path(a.aus) / daten["zeitraum"]["ende"]
    ziel.mkdir(parents=True, exist_ok=True)
    (ziel / "fakten.json").write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    (ziel / "platzhalter.md").write_text(text, encoding="utf-8")
    md = baue(daten, text)
    (ziel / "index.md").write_text(md, encoding="utf-8")
    trage_ein(Path(a.aus) / "index.json", daten, md)
    print(ziel)


if __name__ == "__main__":
    main()
