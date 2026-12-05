"""Plausibilitäts-Checks nach jedem Datenlauf.

Findet Lücken (fehlender Tag, fehlender Wert trotz Status ok), Kanäle, die plötzlich null liefern, und starke
Ausreisser einzelner Personen. Ergebnis geht ins Lauf-Log, nach candidates.json (meta.pruefungen) und in den
Prüfbericht, aus dem der Workflow ein GitHub-Issue macht. Ausreisser sind oft echte Ereignisse: Hinweis, kein Fehler.
"""
from __future__ import annotations

from datetime import date, timedelta
from statistics import median

BASIS_TAGE = 28           # Vergleichsfenster für Ausreisser und Nullwerte
AUSREISSER_FAKTOR = 5     # Wert > Faktor × Median ...
AUSREISSER_MIN = {"wikipedia": 200, "news": 15}  # ... und mindestens so gross
NULL_MEDIAN_MIN = 10      # Person fällt auf 0, obwohl sonst mindestens so viele Aufrufe
NEWS_NULL_TAGE = 3        # Medien: alle Personen null an so vielen Tagen in Folge
META_ABFALL_MIN = 5       # Meta: von mindestens so vielen aktiven Anzeigen auf 0
FELD = {"wikipedia": "aufrufe", "news": "artikel", "meta_ads": "anzeigen_aktiv"}


def _ok(snap, kanal):
    return (snap or {}).get("kanal_status", {}).get(kanal, {}).get("status") in ("ok", "partial")


def _wert(snap, pid, kanal):
    v = ((snap or {}).get("werte", {}).get(pid) or {}).get(kanal)
    return None if v is None else v.get(FELD[kanal])


def pruefen(cfg: dict, snapshots: dict[str, dict]) -> list[dict]:
    """Liefert eine Liste {kanal, art, tag, text}. art: luecke, null, ausreisser."""
    if not snapshots:
        return []
    kan = cfg["kanaele"]
    kanaele = [c for c in ("wikipedia", "news", "meta_ads") if kan.get(c, {}).get("enabled")]
    personen = [p for p in cfg["kandidierende"] if p.get("aktiv", True)]
    start = date.fromisoformat(cfg["erhebung_start"])
    letzter = max(date.fromisoformat(k) for k in snapshots)
    tage = [(start + timedelta(days=i)).isoformat() for i in range((letzter - start).days + 1)]
    out = []

    def add(kanal, art, tag, text):
        out.append({"kanal": kanal, "art": art, "tag": tag, "text": text})

    # 1. Lücken über die ganze Erhebung
    for t in tage:
        s = snapshots.get(t)
        if s is None:
            add(None, "luecke", t, f"{t}: Tag fehlt (kein Snapshot)")
            continue
        for c in kanaele:
            if not _ok(s, c):
                continue  # Ausfall wird schon als Kanalstatus gemeldet
            fehlt = [p["name"] for p in personen if _wert(s, p["id"], c) is None]
            if fehlt:
                add(c, "luecke", t, f"{t}: {c} ohne Wert für {', '.join(fehlt)}, obwohl der Kanal ok meldet")

    # 2. Letzter Bezugstag: Kanal liefert plötzlich null, Personen fallen aus oder reissen aus
    t = tage[-1]
    s = snapshots.get(t)
    vorher = [snapshots.get(x) for x in tage[-1 - BASIS_TAGE:-1]]
    for c in kanaele:
        if not _ok(s, c):
            continue
        werte = {p["id"]: _wert(s, p["id"], c) for p in personen}
        if c == "wikipedia":
            mit_artikel = [p for p in personen if p.get("wikipedia_artikel")]
            if mit_artikel and all(not werte[p["id"]] for p in mit_artikel):
                add(c, "null", t, f"{t}: Wikipedia liefert für alle Personen 0 Aufrufe")
                continue
        if c == "news":
            fenster = [snapshots.get(x) for x in tage[-NEWS_NULL_TAGE:]]
            if len(fenster) == NEWS_NULL_TAGE and all(_ok(x, c) for x in fenster) and \
                    all(not _wert(x, p["id"], c) for x in fenster for p in personen):
                add(c, "null", t, f"{t}: Medien seit {NEWS_NULL_TAGE} Tagen ohne einen einzigen Treffer")
        if c == "meta_ads":
            v = snapshots.get(tage[-2]) if len(tage) > 1 else None
            alt = sum(_wert(v, p["id"], c) or 0 for p in personen) if _ok(v, c) else 0
            if alt >= META_ABFALL_MIN and sum(x or 0 for x in werte.values()) == 0:
                add(c, "null", t, f"{t}: Meta-Werbung fällt von {alt} aktiven Anzeigen auf 0")
            continue  # Anzeigen enden regulär, keine Ausreisser pro Person
        for p in personen:
            basis = [_wert(x, p["id"], c) for x in vorher if _ok(x, c)]
            basis = [b for b in basis if b is not None]
            if len(basis) < 7 or werte[p["id"]] is None:
                continue
            m, w = median(basis), werte[p["id"]]
            if c == "wikipedia" and w == 0 and m >= NULL_MEDIAN_MIN:
                add(c, "null", t, f"{t}: Wikipedia {p['name']} fällt auf 0 (Median {m:g})")
            elif w >= max(AUSREISSER_FAKTOR * m, AUSREISSER_MIN[c]):
                add(c, "ausreisser", t, f"{t}: {c} {p['name']} {w} statt üblich {m:g} (Ausreisser, prüfen ob echt)")
    return out


def bericht(warnungen: list[dict], pruefungen: list[dict]) -> str:
    """Markdown für das GitHub-Issue. Leer, wenn alles in Ordnung ist."""
    if not warnungen and not pruefungen:
        return ""
    zeilen = [f"- {w['text']}" for w in warnungen] + [f"- {p['text']}" for p in pruefungen]
    return "\n".join(zeilen) + "\n"
