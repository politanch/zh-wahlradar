"""News-Kanal: Google News RSS plus Medien-RSS, zu einem Kanal zusammengeführt (Spec 5.2)."""
from __future__ import annotations

import time
from datetime import date, datetime
from urllib.parse import quote_plus, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
import requests

from matching import assign, normalize_title

GN = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"
MAX_HEADLINES = 20


def _terms(p: dict) -> list[str]:
    """Suchbegriffe ohne solche, die einen kürzeren Begriff schon enthalten (die Phrasensuche findet sie mit)."""
    ts = p["suchbegriffe"]
    return [t for t in ts if not any(o != t and o.lower() in t.lower() for o in ts)]


def _query(p: dict, tage: int, term: str | None = None) -> str:
    # Eine Abfrage pro Begriff: Google News liefert mit ("A" OR "B") deutlich weniger Treffer als mit "A" allein.
    return f'"{term or _terms(p)[0]}" when:{tage}d'


def search_urls(p: dict, cfg: dict, tage: int = 7) -> dict:
    """Abfrage einer Person: Suchtext, RSS-URL (wie die Pipeline) und Web-URL zum Nachprüfen im Browser."""
    gn = cfg.get("google_news", {})
    q = " / ".join(_query(p, tage, t) for t in _terms(p))
    params = f"hl={gn.get('hl', 'de-CH')}&gl={gn.get('gl', 'CH')}&ceid={quote_plus(gn.get('ceid', 'CH:de'))}"
    return {"suche": q, "rss": GN.format(q=quote_plus(_query(p, tage)), hl=gn.get("hl", "de-CH"), gl=gn.get("gl", "CH"), ceid=quote_plus(gn.get("ceid", "CH:de"))),
            "web": f"https://news.google.com/search?q={quote_plus(_query(p, tage))}&{params}"}


def _grund(e, person: dict, global_ctx: list[str], via_phrase: bool) -> str:
    if via_phrase:
        return "phrasensuche"
    if assign(e.get("title", ""), [person], global_ctx):
        return "name_im_titel"
    return "name_im_anriss"


def _quelle(e, name: str) -> str:
    src = (e.get("source") or {}).get("title") if isinstance(e.get("source"), dict) else None
    return src or name


def _quelle_url(e) -> str | None:
    return (e.get("source") or {}).get("href") if isinstance(e.get("source"), dict) else None


def _publiziert(e) -> str:
    return datetime(*(e.get("published_parsed") or e.get("updated_parsed"))[:6], tzinfo=ZoneInfo("UTC")).isoformat()


def _entry_day(e, tz) -> date | None:
    st = e.get("published_parsed") or e.get("updated_parsed")
    if not st:
        return None
    return datetime(*st[:6], tzinfo=ZoneInfo("UTC")).astimezone(tz).date()


def _norm_url(u: str) -> str | None:
    if not u or "news.google.com" in u:
        return None
    parts = urlsplit(u)
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def _key(e) -> str:
    return _norm_url(e.get("link", "")) or "t:" + normalize_title(e.get("title", ""))


UA = "Mozilla/5.0 (compatible; ZH-Wahlradar/1.0; +https://github.com/politanch/zh-wahlradar)"


def _download(url: str, wartezeiten=(0, 30, 90)):
    """Feed mit eigenem User-Agent laden; liefert (geparster Feed, Fehlertext)."""
    for warte in wartezeiten:  # HTTP 429/503: Google drosselt oder sperrt kurz, mit Pause erneut versuchen
        time.sleep(warte)
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.5"}, timeout=30)
        except requests.RequestException as e:
            return None, type(e).__name__
        if r.status_code not in (429, 503):
            break
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    return feedparser.parse(r.content), None


def fetch(persons: list[dict], days: list[date], cfg: dict, global_ctx: list[str], tz: ZoneInfo, parse=None):
    wanted = {d.isoformat() for d in days}
    hits: dict[str, dict[str, dict]] = {d: {p["id"]: {} for p in persons} for d in wanted}
    # Treffer der eigenen Namenssuche, die nur wegen fehlendem Kontextbegriff nicht zählen (kontext_pflicht)
    ohne_kontext: dict[str, dict[str, dict]] = {d: {p["id"]: {} for p in persons} for d in wanted}
    ok = err = 0
    feeds: list[tuple[str, str, list[dict] | None]] = []
    gn = cfg.get("google_news", {})
    if gn.get("enabled", True):
        for p in persons:
            for t in _terms(p):
                url = GN.format(q=quote_plus(_query(p, max(2, len(days) + 1), t)), hl=gn.get("hl", "de-CH"), gl=gn.get("gl", "CH"), ceid=quote_plus(gn.get("ceid", "CH:de")))
                feeds.append(("Google News", url, [p]))
    for f in cfg.get("rss_feeds", []):
        if f.get("url", "").startswith("http"):
            feeds.append((f["name"], f["url"], None))
    fehler = []
    gesperrt = False  # Google sperrt die Runner-IP meist für alle Abfragen: dann nicht bei jedem Feed erneut warten
    for name, url, only in feeds:
        if parse:
            d, e_txt = parse(url), None
        else:
            d, e_txt = _download(url, (0,) if gesperrt else (0, 30, 90))
            gesperrt = gesperrt or e_txt in ("HTTP 429", "HTTP 503")
        if d is None or (getattr(d, "bozo", False) and not d.get("entries")):
            err += 1
            fehler.append(f"{name}: {e_txt or 'kein gültiger Feed'}")
            continue
        ok += 1
        for e in d.get("entries", []):
            day = _entry_day(e, tz)
            if not day or day.isoformat() not in wanted:
                continue
            text = f"{e.get('title', '')} {e.get('summary', '')}"
            targets = only or persons
            ids = assign(text, targets, global_ctx)
            if only and not ids:
                # Personen-Feed mit exakter Phrasensuche: Google hat den Namen im Artikel gefunden, auch wenn er
                # nicht in Titel oder Anriss steht. Gilt nicht bei Namensgleichheit (kontext_pflicht), dort
                # muss der Treffer die Regeln aus Abschnitt 6 im Titel erfüllen. Ausschlussbegriffe gelten immer.
                p0 = only[0]
                ausgeschlossen = bool(assign(text, [dict(p0, suchbegriffe=p0.get("ausschlussbegriffe") or ["\x00"], ausschlussbegriffe=[], kontext_pflicht=False)], []))
                if not p0.get("kontext_pflicht") and not ausgeschlossen:
                    ids = [p0["id"]]
                elif not ausgeschlossen:
                    # Bleibt mit Link sichtbar, zählt aber nicht: kein Kontextbegriff in Titel oder Anriss
                    ohne_kontext[day.isoformat()][p0["id"]].setdefault(_key(e), {
                        "titel": e.get("title", "")[:300], "quelle": _quelle(e, name), "url": e.get("link", ""),
                        "publiziert": _publiziert(e), "kanal": "google_news", "nicht_gezaehlt": "kein_kontextbegriff",
                        "grund": "name_im_titel" if assign(text, [dict(p0, kontext_pflicht=False)], []) else "phrasensuche",
                    })
            via_phrase = bool(only) and not assign(text, targets, global_ctx)
            byid = {p["id"]: p for p in targets}
            for pid in ids:
                hits[day.isoformat()][pid].setdefault(_key(e), {
                    "titel": e.get("title", "")[:300], "quelle": _quelle(e, name), "quelle_url": _quelle_url(e),
                    "url": e.get("link", ""), "publiziert": _publiziert(e),
                    "grund": _grund(e, byid[pid], global_ctx, via_phrase),
                    "kanal": "google_news" if only else "medien_rss",
                })
        time.sleep(cfg.get("pause_sekunden", 2))
    werte = {d: {pid: {"artikel": len(h), "schlagzeilen": list(h.values())[:MAX_HEADLINES], "_keys": list(h.keys())} for pid, h in per.items()} for d, per in hits.items()}
    for d, per in ohne_kontext.items():
        for pid, h in per.items():
            neu = [x for k, x in h.items() if k not in hits[d][pid]]
            if neu:
                werte[d][pid]["ohne_kontext"] = neu[:MAX_HEADLINES]
    total = ok + err
    status = "failed" if total and ok == 0 else ("partial" if err else "ok")
    return werte, {"status": status, "fehler": (f"{err} Quelle(n) nicht erreichbar: " + "; ".join(sorted(set(fehler)))[:240]) if err else None, "quellen_ok": ok, "quellen_fehler": err}


def merge(old: dict | None, new: dict) -> dict:
    """RSS ist nicht nachträglich füllbar: alte und neue Treffer vereinigen (eindeutige Artikel)."""
    if not old:
        return {k: v for k, v in new.items() if k != "_keys"}
    ohne = _merge_ohne_kontext(old.get("ohne_kontext"), new.get("ohne_kontext"))
    merged = [dict(h) for h in old.get("schlagzeilen", [])]
    by_title = {normalize_title(h["titel"]): h for h in merged}
    seen = set(by_title)
    for h in new.get("schlagzeilen", []):
        if normalize_title(h["titel"]) in by_title:
            for k in ("grund", "kanal"):  # ältere Einträge um den Zuordnungsgrund ergänzen
                by_title[normalize_title(h["titel"])].setdefault(k, h.get(k))
        if normalize_title(h["titel"]) not in seen:
            merged.append(h)
            seen.add(normalize_title(h["titel"]))
    out = {"artikel": max(old.get("treffer", old.get("artikel") or 0), new.get("artikel") or 0, len(merged)), "schlagzeilen": merged[:MAX_HEADLINES]}
    if ohne:  # nur behalten, was nicht inzwischen gezählt ist
        gezaehlt = {normalize_title(h["titel"]) for h in merged}
        ohne = [h for h in ohne if normalize_title(h["titel"]) not in gezaehlt]
        if ohne:
            out["ohne_kontext"] = ohne
    if "treffer" in old:  # nicht gezählte Treffer (z. B. SRF-Video ohne Namen in den Untertiteln) wieder abziehen
        from channels.srf_video import zaehle
        out["treffer"] = out["artikel"]
        zaehle(out)
    return out


def _merge_ohne_kontext(alt: list | None, neu: list | None) -> list:
    out, seen = [], set()
    for h in (alt or []) + (neu or []):
        t = normalize_title(h["titel"])
        if t not in seen:
            seen.add(t)
            out.append(dict(h))
    return out[:MAX_HEADLINES]


def _domain(u: str | None) -> str:
    host = urlsplit(u or "").netloc.lower()
    return host[4:] if host.startswith("www.") else host


def treffer_pruefen(snapshots: dict, eintraege: dict) -> list[str]:
    """Einzelne Treffer, die nach Prüfung von Hand nicht zählen (Artikel-URL -> {person, grund}).

    Sie bleiben sichtbar (nicht_gezaehlt von_hand_entfernt, Begründung in entfernt_grund). Liefert geänderte Tage.
    """
    from channels.srf_video import zaehle
    eintraege = {u: e for u, e in eintraege.items() if not u.startswith("_")}
    changed = []
    for k, snap in snapshots.items():
        for pid, row in (snap.get("werte") or {}).items():
            nw = (row or {}).get("news")
            if not nw:
                continue
            neu = False
            for h in nw.get("schlagzeilen", []):
                e = eintraege.get(h.get("artikel_url") or "")
                if e and e.get("person") in (None, pid) and h.get("nicht_gezaehlt") != "von_hand_entfernt":
                    h["zaehlt"] = False
                    h["nicht_gezaehlt"] = "von_hand_entfernt"
                    h["entfernt_grund"] = e.get("grund", "")
                    neu = True
            if neu:
                zaehle(nw)
                changed.append(k)
    return sorted(set(changed))


def ausgeschlossene_quelle(h: dict, domains) -> str | None:
    """Domain aus der Ausschlussliste, wenn der Artikel (Original-URL oder Quellen-URL) von dort stammt."""
    for u in (h.get("artikel_url"), h.get("quelle_url"), h.get("url")):
        d = _domain(u)
        for x in domains:
            if d == x or d.endswith("." + x):
                return x
    return None


def quellen_pruefen(snapshots: dict, domains, code: str = "quelle_ausgeschlossen") -> list[str]:
    """Treffer aus ausgeschlossenen Quellen: bleiben sichtbar, zählen aber nicht. Liefert geänderte Tage.

    code: Begründung in nicht_gezaehlt (quelle_ausgeschlossen, eigenkommunikation).
    """
    from channels.srf_video import zaehle
    domains = [d for d in domains if not d.startswith("_")]
    changed = []
    for k, snap in snapshots.items():
        for row in (snap.get("werte") or {}).values():
            nw = (row or {}).get("news")
            if not nw:
                continue
            neu = False
            for h in nw.get("schlagzeilen", []):
                if h.get("zaehlt") is not False and ausgeschlossene_quelle(h, domains):
                    h["zaehlt"] = False
                    h["nicht_gezaehlt"] = code
                    neu = True
            if neu:
                zaehle(nw)
                changed.append(k)
    return sorted(set(changed))
