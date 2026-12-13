"""Gezählte Medientreffer bereinigen: Teaser-Treffer und derselbe Artikel unter mehreren Adressen.

Teaser: Manche Seiten zeigen neben dem Artikel Anrisse anderer Beiträge (z. B. «neueste Beiträge» unter dem
Newsletter-Formular). Google findet den Namen dann auch auf Seiten, die die Person gar nicht behandeln. Erkennbar ist
das daran, dass derselbe Ausschnitt bei mehreren Artikeln derselben Quelle vorkommt. Gezählt wird dann nur der Artikel,
dessen eigener Text den Namen enthält (sonst den Nachnamen); nennt ihn keiner, zählt keiner (der Anriss gehört
dann zu einem Beitrag, den Google nicht geliefert hat). Eigener Text heisst: Lead, Meta-Beschreibung, articleBody oder der per trafilatura
ermittelte Haupttext (ohne Seitenleisten und Linklisten).

Dublette: Derselbe Artikel (gleiche Domain und Artikelnummer, sonst gleicher Pfad) zählt pro Person nur einmal,
auch wenn Google ihn unter zwei Adressen oder zwei Titeln liefert.

Beide Fälle bleiben unter «Gefunden, aber nicht gezählt» mit Link sichtbar.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from urllib.parse import urlsplit

EIGENE = ("nur_teaser", "artikel_dublette")


def schluessel(h: dict) -> tuple[str, str] | None:
    """Domain plus Artikelnummer (letzte Ziffernfolge ab 6 Stellen im Pfad), sonst Domain plus Pfad."""
    u = h.get("artikel_url")
    if not u:
        return None
    s = urlsplit(u)
    d = s.netloc.lower()
    d = d[4:] if d.startswith("www.") else d
    nr = re.findall(r"\d{6,}", s.path)
    return (d, nr[-1]) if nr else (d, s.path.rstrip("/").lower())


def _ausschnitt(h: dict) -> str:
    t = (h.get("ausschnitt") or "").strip()
    t = t[2:] if t.startswith("… ") else t
    t = t[:-2] if t.endswith(" …") else t
    return " ".join(t.split())


def _zaehlt(h: dict) -> bool:
    return h.get("zaehlt") is not False and not h.get("video_urn")


def pruefen(snapshots: dict, persons: dict, lead_fn=None) -> dict:
    """Markiert Teaser-Treffer und Dubletten in allen Snapshots und setzt die Zahlen neu.

    persons: id → Person. lead_fn(h, person) → True/False/None (None = Seite nicht lesbar); nur für Treffer ohne
    gespeichertes eigener_text ("voll", "nachname" oder False). Liefert geänderte Tage, Zähler und Warnungen.
    """
    from channels.srf_video import zaehle
    vorher = {k: json.dumps(s, sort_keys=True) for k, s in snapshots.items()}
    alle: dict[str, list[tuple[str, dict, dict]]] = defaultdict(list)  # Person → (Tag, Treffer, news)
    for k in sorted(snapshots):
        for pid, row in (snapshots[k].get("werte") or {}).items():
            nw = (row or {}).get("news")
            for h in (nw or {}).get("schlagzeilen", []):
                if h.get("nicht_gezaehlt") in EIGENE:  # bei jedem Lauf neu entscheiden
                    h.pop("zaehlt", None)
                    h.pop("nicht_gezaehlt", None)
                alle[pid].append((k, h, nw))

    st = {"teaser": 0, "dubletten": 0, "abgerufen": 0, "warnungen": []}
    for pid, treffer in alle.items():
        p = persons.get(pid) or {"id": pid, "name": pid}
        # 1) Teaser: gleicher Ausschnitt bei verschiedenen Artikeln derselben Quelle
        gruppen: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for _, h, _ in treffer:
            key = schluessel(h)
            if _zaehlt(h) and h.get("ausschnitt_status") == "ok" and key and _ausschnitt(h):
                gruppen[(key[0], _ausschnitt(h))].append(h)
        for (dom, _), hs in gruppen.items():
            if len({schluessel(h) for h in hs}) < 2:
                continue
            for h in hs:
                if "eigener_text" not in h and lead_fn:
                    res = lead_fn(h, p)
                    st["abgerufen"] += 1
                    if res is not None:
                        h["eigener_text"] = res
            # voller Name im eigenen Text, sonst Nachname; die anderen Seiten zeigen nur den Anriss
            behalten = {schluessel(h) for h in hs if h.get("eigener_text") == "voll"} or \
                {schluessel(h) for h in hs if h.get("eigener_text") == "nachname"}
            # Nennt keine Seite die Person im eigenen Text, ist der Anriss zu einem Beitrag, den Google nicht geliefert
            # hat (z. B. ein Video): dann zählt keine. Nur wenn alle Seiten lesbar waren, sonst lieber nichts streichen.
            if not behalten and any("eigener_text" not in h for h in hs):
                st["warnungen"].append(f"{p.get('name', pid)}: gleicher Ausschnitt in {len(hs)} Artikeln von {dom}, "
                                       "nicht alle Seiten lesbar; nichts gestrichen")
                continue
            for h in hs:
                if schluessel(h) not in behalten:
                    h["zaehlt"], h["nicht_gezaehlt"] = False, "nur_teaser"
                    st["teaser"] += 1
        # 2) Dubletten: derselbe Artikel zählt pro Person einmal (frühester Tag gewinnt)
        gesehen = set()
        for _, h, _ in sorted(treffer, key=lambda x: (x[0], x[1].get("publiziert") or "")):
            key = schluessel(h)
            if not _zaehlt(h) or not key:
                continue
            if key in gesehen:
                h["zaehlt"], h["nicht_gezaehlt"] = False, "artikel_dublette"
                st["dubletten"] += 1
            gesehen.add(key)
        for nw in {id(nw): nw for _, _, nw in treffer}.values():
            zaehle(nw)
    st["geaendert"] = [k for k, s in snapshots.items() if json.dumps(s, sort_keys=True) != vorher.get(k)]
    return st


def lead_laden(session, terms_fn):
    """lead_fn für pruefen(): Artikel abrufen und prüfen, ob sein eigener Text (Lead oder Haupttext) den Namen enthält."""
    from channels import excerpts
    cache: dict[str, tuple[list[str], str | None] | None] = {}

    def fn(h, p):
        u = h.get("artikel_url")
        if u not in cache:
            try:
                r = session.get(u, timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
                cache[u] = (excerpts.texts(r.text), excerpts.haupttext(r.text)) if r.status_code == 200 else None
            except Exception:
                cache[u] = None
        if cache[u] is None:
            return None
        blocks, body = cache[u]
        return excerpts.eigener_text(blocks, body, terms_fn(p))
    return fn
