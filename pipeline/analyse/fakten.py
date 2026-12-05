"""Fakten für die Zweiwochen-Analyse, deterministisch aus public/data gerechnet.

Jede Zahl, die im Blogpost erscheinen darf, ist hier ein Fakt mit ID, Wert, Anzeigeform
und einem Link auf die Quelle, die man nachprüfen kann. Das Sprachmodell bekommt nur diese
Liste und schreibt Platzhalter wie [[wiki.mario-fehr.summe]], nie Zahlen selbst.

Regeln (Entscheide Tommaso): Werte nur pro Kanal, keine Gesamtindizes oder Ränge über Kanäle,
keine Google-Trends-Daten, Umfrage nicht verwenden.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

SEITE = "https://politanch.github.io/zh-wahlradar/"
REPO = "https://github.com/politanch/zh-wahlradar"
# Ab diesem Bezugstag sind die Medientreffer vollständig erfasst (wie VOLL_AB in src/lib/data.js)
MEDIEN_VOLL_AB = "2026-11-28"
FENSTER_TAGE = 14


def _tag(s: str) -> date:
    return date.fromisoformat(s)


def _zahl(x: float) -> str:
    """Schweizer Schreibweise: 12’345"""
    return f"{round(x):,}".replace(",", "’")


def _chf(x: float) -> str:
    return f"CHF {_zahl(x)}"


def _prozent(x: float) -> str:
    v = round(x)
    return f"{'+' if v > 0 else ''}{v} %"


def _datum(d: str) -> str:
    t = _tag(d)
    return f"{t.day}.{t.month}.{t.year}"


def wiki_link(artikel_url: str, start: str, ende: str) -> str:
    titel = artikel_url.rsplit("/wiki/", 1)[-1]
    return (f"https://pageviews.wmcloud.org/?project=de.wikipedia.org&platform=all-access"
            f"&agent=user&redirects=0&start={start}&end={ende}&pages={quote(titel, safe='%')}")


def lade(daten: Path) -> dict:
    return {n: json.loads((daten / f"{n}.json").read_text(encoding="utf-8"))
            for n in ("candidates", "timeseries", "news", "ads")}


def rechne(daten_dir: Path, bis: str | None = None, tage: int = FENSTER_TAGE) -> dict:
    d = lade(daten_dir)
    ts, cand, news, ads = d["timeseries"], d["candidates"], d["news"], d["ads"]
    tage_liste = ts["daten"]
    ende = bis or cand["meta"]["letzter_bezugstag"]
    i_ende = tage_liste.index(ende)
    i_start = i_ende - tage + 1
    start = tage_liste[i_start]
    vor_start, vor_ende = tage_liste[i_start - tage], tage_liste[i_start - 1]

    fakten: dict[str, dict] = {}

    def fakt(fid, wert, anzeige, quelle, beschreibung):
        fakten[fid] = {"wert": wert, "anzeige": anzeige, "quelle": quelle, "beschreibung": beschreibung}

    fakt("zeitraum.start", start, _datum(start), SEITE + "#zeitverlauf", "Erster Tag des Zeitraums")
    fakt("zeitraum.ende", ende, _datum(ende), SEITE + "#zeitverlauf", "Letzter Tag des Zeitraums")
    fakt("wahl.datum", cand["wahl"]["datum"], _datum(cand["wahl"]["datum"]), SEITE, "Wahltag")
    fakt("wahl.tage_bis", (_tag(cand["wahl"]["datum"]) - _tag(ende)).days,
         _zahl((_tag(cand["wahl"]["datum"]) - _tag(ende)).days), SEITE, "Tage vom Zeitraumende bis zur Wahl")

    fakt("wahl.sitze", cand["wahl"]["sitze"], _zahl(cand["wahl"]["sitze"]), SEITE, "Sitze im Regierungsrat")
    personen = [p for p in cand["kandidierende"] if p["aktiv"]]
    fakt("personen.anzahl", len(personen), _zahl(len(personen)), SEITE, "Anzahl erfasster Kandidierender")

    # --- Wikipedia: Aufrufe von Menschen (ohne Bots), Summe 14 Tage und Vorperiode ---
    wiki = ts["rohwerte"]["wikipedia"]
    liste, ohne_artikel = [], []
    for p in personen:
        reihe = wiki.get(p["id"]) or []
        jetzt = reihe[i_start:i_ende + 1]
        vor = reihe[i_start - tage:i_start]
        if not p.get("wikipedia_url") or all(v is None for v in jetzt):
            ohne_artikel.append(p["name"])
            continue
        s, sv = sum(v or 0 for v in jetzt), sum(v or 0 for v in vor)
        link = wiki_link(p["wikipedia_url"], start, ende)
        fakt(f"wiki.{p['id']}.summe", s, _zahl(s), link,
             f"Wikipedia-Aufrufe {p['name']} im Zeitraum (Menschen, ohne Bots)")
        fakt(f"wiki.{p['id']}.vorperiode", sv, _zahl(sv),
             wiki_link(p["wikipedia_url"], vor_start, vor_ende),
             f"Wikipedia-Aufrufe {p['name']} in den {tage} Tagen davor")
        if sv >= 100:  # Veränderung nur bei genügend Aufrufen, sonst wirken kleine Zahlen dramatisch
            fakt(f"wiki.{p['id']}.veraenderung", (s - sv) / sv * 100, _prozent((s - sv) / sv * 100), link,
                 f"Veränderung Wikipedia-Aufrufe {p['name']} gegenüber Vorperiode")
        spitze_i = max(range(len(jetzt)), key=lambda k: jetzt[k] or 0)
        spitze_tag = tage_liste[i_start + spitze_i]
        fakt(f"wiki.{p['id']}.spitze", jetzt[spitze_i], _zahl(jetzt[spitze_i] or 0),
             wiki_link(p["wikipedia_url"], spitze_tag, spitze_tag),
             f"Höchster Tageswert Wikipedia-Aufrufe {p['name']} im Zeitraum")
        fakt(f"wiki.{p['id']}.spitze_tag", spitze_tag, _datum(spitze_tag),
             wiki_link(p["wikipedia_url"], spitze_tag, spitze_tag),
             f"Datum des höchsten Tageswerts Wikipedia {p['name']}")
        liste.append((s, p["id"]))
    fakt("wiki.ohne_artikel", ohne_artikel, ", ".join(ohne_artikel), SEITE + "#methodik",
         "Kandidierende ohne deutschsprachigen Wikipedia-Artikel, daher ohne Wikipedia-Wert")
    fakt("wiki.ohne_artikel.anzahl", len(ohne_artikel), _zahl(len(ohne_artikel)), SEITE + "#methodik",
         "Anzahl Kandidierende ohne Wikipedia-Artikel")
    fakt("wiki.reihenfolge", [pid for _, pid in sorted(liste, reverse=True)], "", SEITE,
         "Reihenfolge NUR innerhalb Wikipedia (meiste Aufrufe zuerst), kein Gesamtrang")

    # --- Medien: gezählte Beiträge pro Person, nur ab vollständiger Erfassung ---
    m_start = max(start, MEDIEN_VOLL_AB)
    i_m = tage_liste.index(m_start)
    fakt("medien.start", m_start, _datum(m_start), SEITE + "#methodik",
         "Ab diesem Tag sind Medienbeiträge vollständig erfasst; Medienwerte gelten ab hier")
    med = ts["rohwerte"]["news"]
    liste = []
    for p in personen:
        reihe = med.get(p["id"]) or []
        s = sum(v or 0 for v in reihe[i_m:i_ende + 1])
        fakt(f"medien.{p['id']}.summe", s, _zahl(s),
             SEITE + "#medien", f"Gezählte Medienbeiträge mit {p['name']} ab Medienstart bis Zeitraumende")
        liste.append((s, p["id"]))
    fakt("medien.reihenfolge", [pid for _, pid in sorted(liste, reverse=True)], "", SEITE + "#medien",
         "Reihenfolge NUR innerhalb Medien, kein Gesamtrang")

    # Beiträge als verlinkbare Belege (Titel, Quelle, Datum); das Modell darf nur diese zitieren
    belege = [a for a in news["artikel"] if m_start <= a["bezugstag"] <= ende]
    belege.sort(key=lambda a: (a["bezugstag"], a["quelle"], a["titel"]))
    namen = {p["id"]: p["name"] for p in cand["kandidierende"]}
    gesehen = set()
    n = 0
    for a in belege:
        key = a.get("artikel_url") or a["url"]
        if key in gesehen:
            continue
        gesehen.add(key)
        n += 1
        titel = a["titel"].rsplit(" - ", 1)[0]
        fakt(f"beitrag.{n}", key, f"«{titel}» ({a['quelle']}, {_datum(a['bezugstag'])})", key,
             f"Medienbeitrag zu {namen.get(a['person'], a['person'])}; Ausschnitt: {a.get('ausschnitt') or '–'}")

    # --- Werbung (Meta): neu gestartete Anzeigen im Zeitraum, Stand der Ausgaben-Spannen ---
    neu = [x for x in ads["anzeigen"] if start <= (x.get("start") or "") <= ende]
    fakt("werbung.neu.anzahl", len(neu), _zahl(len(neu)),
         SEITE + "#werbung", "Auf Meta neu gestartete Anzeigen im Zeitraum (Zürich)")
    for p in personen:
        eigene = [x for x in neu if p["id"] in x["personen"]]
        if eigene:
            fakt(f"werbung.{p['id']}.neu", len(eigene), _zahl(len(eigene)),
                 eigene[0]["url"] if len(eigene) == 1 else SEITE + f"#p-{p['id']}",
                 f"Neu gestartete Meta-Anzeigen {p['name']} im Zeitraum")
        lo = ts["werbung"]["ausgaben_min"].get(p["id"], [None])[i_ende]
        hi = ts["werbung"]["ausgaben_max"].get(p["id"], [None])[i_ende]
        if hi:
            fakt(f"werbung.{p['id']}.ausgaben", [lo, hi], f"{_chf(lo or 0)} bis {_chf(hi)}", SEITE + f"#p-{p['id']}",
                 f"Meta-Ausgaben {p['name']} seit Erfassung, Spanne laut Meta, Stand Zeitraumende")
    for k, x in enumerate(sorted(neu, key=lambda x: x["start"]), 1):
        fakt(f"anzeige.{k}", x["id"], f"Anzeige von «{x['page_name']}» ab {_datum(x['start'])}", x["url"],
             f"Meta-Anzeige für {', '.join(namen.get(i, i) for i in x['personen'])}: {x.get('text_kurz') or '–'}")

    return {
        "schema_version": "1",
        "zeitraum": {"start": start, "ende": ende, "vorperiode": [vor_start, vor_ende], "medien_ab": m_start},
        "daten_stand": cand["meta"]["aktualisiert"],
        "kandidierende": [{"id": p["id"], "name": p["name"], "partei": p["partei"], "bisher": p["bisher"],
                           "kontext_pflicht": p["begriffe"]["kontext_pflicht"], "seite": SEITE + f"#p-{p['id']}"}
                          for p in personen],
        "fakten": fakten,
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--daten", default="public/data")
    ap.add_argument("--bis", default=None)
    ap.add_argument("--aus", default="-")
    a = ap.parse_args()
    out = json.dumps(rechne(Path(a.daten), a.bis), ensure_ascii=False, indent=1)
    print(out) if a.aus == "-" else Path(a.aus).write_text(out, encoding="utf-8")
