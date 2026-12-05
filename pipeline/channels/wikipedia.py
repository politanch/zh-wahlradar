"""Wikipedia-Seitenaufrufe über die Wikimedia REST API (Spec 5.1)."""
from __future__ import annotations

import os
import time
from datetime import date
from urllib.parse import quote

import requests

API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/{projekt}/all-access/{agent}/{artikel}/daily/{start}/{ende}"
# Zusätzlich zu Menschen (user): Crawler, die sich als Bot ausweisen (spider), und erkannte getarnte Bots (automated).
BOT_AGENTS = ("spider", "automated")


def _ua() -> str:
    ua = os.environ.get("WIKIMEDIA_USER_AGENT", "").strip()
    if not ua:
        repo = os.environ.get("GITHUB_REPOSITORY")
        if not repo:
            raise RuntimeError("WIKIMEDIA_USER_AGENT fehlt (Repository-Variable bzw. .env)")
        ua = f"ZH-Wahlradar/1.0 (https://github.com/{repo})"
    return ua


def fetch(persons: list[dict], days: list[date], cfg: dict, session: requests.Session | None = None):
    """Liefert (werte, status). werte[tag_iso][person_id] = {"aufrufe": int|None, "bots": int|None, "kein_artikel": bool}.

    aufrufe = Menschen (agent user), bots = spider + automated. Bots fliessen in keine Liste ein, nur Transparenz.
    """
    s = session or requests.Session()
    s.headers["User-Agent"] = _ua()
    start, ende = min(days).strftime("%Y%m%d"), max(days).strftime("%Y%m%d")
    werte = {d.isoformat(): {} for d in days}
    fehler = []
    gefunden = {}  # person_id -> {tag: aufrufe}, None bei Fehler
    for p in persons:
        art = p.get("wikipedia_artikel")
        if not art:
            for d in days:
                werte[d.isoformat()][p["id"]] = {"aufrufe": 0, "bots": 0, "kein_artikel": True}
            continue
        def abruf(agent):
            url = API.format(projekt=cfg.get("projekt", "de.wikipedia"), agent=agent, artikel=quote(art.replace(" ", "_"), safe=""), start=start, ende=ende)
            r = s.get(url, timeout=30)
            time.sleep(0.2)
            if r.status_code == 404:
                return {}  # noch keine Daten für den Zeitraum
            r.raise_for_status()
            out = {}
            for item in r.json().get("items", []):
                ts = item["timestamp"][:8]
                out[f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"] = int(item["views"])
            return out
        try:
            found = abruf("user")
        except requests.RequestException as e:
            fehler.append(f"{p['id']}: {type(e).__name__}")
            found = None
        bots = None
        if found is not None and cfg.get("bots", True):
            try:
                teile = [abruf(a) for a in BOT_AGENTS]
                # Tage ohne Eintrag = 0 Aufrufe (die API lässt leere Tage weg)
                bots = {d.isoformat(): sum(t.get(d.isoformat(), 0) for t in teile) for d in days}
            except requests.RequestException:
                bots = None  # Zusatzwert: Fehler blockiert die Menschen-Aufrufe nicht
        gefunden[p["id"]] = found
        for d in days:
            k = d.isoformat()
            werte[k][p["id"]] = {"aufrufe": None, "bots": None if bots is None else bots.get(k), "kein_artikel": False}
    # Die API lässt Tage mit 0 Aufrufen weg. Bis zum letzten Tag, für den die API überhaupt schon Daten hat,
    # heisst ein fehlender Tag deshalb 0, nicht «fehlt». Danach (noch nicht publiziert) bleibt er leer.
    bis = max((t for f in gefunden.values() if f for t in f), default=None)
    for pid, found in gefunden.items():
        if found is None:
            continue
        for d in days:
            k = d.isoformat()
            werte[k][pid]["aufrufe"] = found.get(k, 0 if bis and k <= bis else None)
    status = "ok" if not fehler else ("failed" if len(fehler) == sum(1 for p in persons if p.get("wikipedia_artikel")) else "partial")
    return werte, {"status": status, "fehler": "; ".join(fehler)[:300] or None}
