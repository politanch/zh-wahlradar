"""Meta Ad Library (Facebook, Instagram): bezahlte Aufmerksamkeit, getrennt vom Index (Spec 5.5, 7.5).

Läuft nur, wenn `kanaele.meta_ads.enabled` true ist UND `META_ACCESS_TOKEN` gesetzt ist.
Der Token wird nie geloggt und nie gespeichert: `ad_snapshot_url` wird bereinigt.
"""
from __future__ import annotations

import os
import re
import time
from datetime import date, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

from matching import assign

GRAPH = "https://graph.facebook.com/{version}/ads_archive"
FIELDS = ",".join([
    "id", "page_id", "page_name", "bylines", "ad_creation_time", "ad_delivery_start_time",
    "ad_delivery_stop_time", "ad_creative_bodies", "publisher_platforms", "spend", "impressions",
    "currency", "delivery_by_region", "ad_snapshot_url",
])
_TOKEN_RE = re.compile(r"(access_token=)[^&\s\"']+", re.I)


class TokenError(RuntimeError):
    pass


def strip_token(url: str | None) -> str | None:
    """Entfernt den Parameter access_token aus einer URL."""
    if not url:
        return url
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() != "access_token"]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))


def scrub(text: str | None, token: str | None = None) -> str | None:
    """Kürzt Fehlermeldungen und entfernt Token-Spuren."""
    if text is None:
        return None
    t = _TOKEN_RE.sub(r"\1***", str(text))
    if token:
        t = t.replace(token, "***")
    return t[:300]


def status_disabled(cfg: dict) -> dict:
    return {"status": "disabled", "fehler": None, "token_gueltig": None, "hinweis": cfg.get("hinweis")}


def _bound(x: dict | None, key: str) -> int | None:
    if not x:
        return None
    v = x.get(key)
    return int(v) if v not in (None, "") else None


def _zh_share(ad: dict, region: str) -> float | None:
    regions = ad.get("delivery_by_region") or []
    if not regions:
        return None
    return sum(float(r.get("percentage", 0)) for r in regions if r.get("region") == region)


def _get_all(session, url, params, token, pause):
    out, nxt, p = [], url, dict(params, access_token=token)
    while nxt:
        for attempt in range(3):
            r = session.get(nxt, params=p, timeout=60)
            if r.status_code == 200:
                break
            err = (r.json() if r.headers.get("content-type", "").startswith("application/json") else {}).get("error", {})
            if err.get("code") == 190:
                raise TokenError("Token ungültig oder abgelaufen (Code 190)")
            if err.get("code") == 613:
                time.sleep(30 * 2 ** attempt)
                continue
            raise RuntimeError(scrub(f"HTTP {r.status_code}: {err.get('message', '')}", token))
        else:
            raise RuntimeError("Rate Limit (Code 613), Rest beim nächsten Lauf")
        body = r.json()
        out.extend(body.get("data", []))
        nxt, p = body.get("paging", {}).get("next"), None  # next enthält alle Parameter
        time.sleep(pause)
    return out


def fetch(persons: list[dict], days: list[date], cfg: dict, global_ctx: list[str], erhebung_start: date, session=None):
    """Liefert (werte, status). werte[tag_iso][person_id] = Werbekennzahlen gemäss Spec 9.1."""
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    if not cfg.get("enabled"):
        return None, status_disabled(cfg)
    if not token or token.startswith("<"):
        return None, {"status": "failed", "fehler": "META_ACCESS_TOKEN fehlt", "token_gueltig": False}
    version = os.environ.get("META_GRAPH_API_VERSION") or cfg.get("api_version", "v26.0")
    s = session or requests.Session()
    region = cfg.get("region_filter")
    nachlauf = int(cfg.get("nachlauf_tage", 30))
    since = max(erhebung_start, max(days) - timedelta(days=nachlauf))
    base = {
        "ad_type": cfg.get("ad_type", "POLITICAL_AND_ISSUE_ADS"),
        "ad_reached_countries": str(cfg.get("ad_reached_countries", ["CH"])).replace("'", '"'),
        "ad_active_status": "ALL",
        "ad_delivery_date_min": since.isoformat(),
        "publisher_platforms": str(cfg.get("publisher_platforms", ["FACEBOOK", "INSTAGRAM"])).replace("'", '"'),
        "fields": FIELDS,
        "limit": 200,
    }
    url = GRAPH.format(version=version)
    ads: dict[str, dict] = {}
    owners: dict[str, set[str]] = {}
    eigene = {i for p in persons for i in (p.get("meta_page_ids") or [])}
    try:
        for p in persons:
            ids = list(p.get("meta_page_ids") or [])
            for i in range(0, len(ids), 10):
                for ad in _get_all(s, url, dict(base, search_page_ids=",".join(ids[i:i + 10])), token, cfg.get("pause_sekunden", 2)):
                    ads[ad["id"]] = ad
                    owners.setdefault(ad["id"], set()).add(p["id"])
            for term in p.get("suchbegriffe", [])[:1]:
                for ad in _get_all(s, url, dict(base, search_terms=term[:100], search_type="KEYWORD_EXACT_PHRASE"), token, cfg.get("pause_sekunden", 2)):
                    if ad.get("page_id") in eigene:
                        continue  # Anzeige einer eigenen Kandidierendenseite gehört nur dieser Person
                    text = " ".join(ad.get("ad_creative_bodies") or [])
                    for pid in assign(text, persons, global_ctx):
                        ads[ad["id"]] = ad
                        owners.setdefault(ad["id"], set()).add(pid)
    except TokenError as e:
        return None, {"status": "failed", "fehler": str(e), "token_gueltig": False}
    except Exception as e:
        return None, {"status": "failed", "fehler": scrub(f"{type(e).__name__}: {e}", token), "token_gueltig": True}

    def parse_ts(x):
        return datetime.fromisoformat(x.replace("Z", "+00:00")).date() if x else None

    werte = {}
    erster = min(days)
    for d in days:
        k = d.isoformat()
        werte[k] = {}
        for p in persons:
            row = {"anzeigen_aktiv": 0, "anzeigen_neu": 0, "ausgaben_min": 0, "ausgaben_max": 0,
                   "impressionen_min": 0, "impressionen_max": 0, "waehrung": "CHF", "anteil_zh": None, "anzeigen": []}
            zh = []
            for aid, ad in ads.items():
                if p["id"] not in owners.get(aid, set()):
                    continue
                share = _zh_share(ad, region) if region and not region.startswith("<") else None
                if share == 0:
                    continue  # nicht im Kanton Zürich ausgespielt
                start, stop = parse_ts(ad.get("ad_delivery_start_time")), parse_ts(ad.get("ad_delivery_stop_time"))
                if not start or start > d:
                    continue
                n = len(owners[aid])
                if stop is None or stop >= d:
                    row["anzeigen_aktiv"] += 1
                for key, src in (("ausgaben", "spend"), ("impressionen", "impressions")):
                    row[f"{key}_min"] += (_bound(ad.get(src), "lower_bound") or 0) / n
                    row[f"{key}_max"] += (_bound(ad.get(src), "upper_bound") or _bound(ad.get(src), "lower_bound") or 0) / n
                row["waehrung"] = ad.get("currency") or row["waehrung"]
                if share is not None:
                    zh.append(share)
                if start == d:
                    row["anzeigen_neu"] += 1
                # Auflisten am Starttag. Hat die Anzeige vor diesem Abruf begonnen, am ersten abgerufenen Tag,
                # damit jede Anzeige, die in die Summen eingeht, auch mit Link auffindbar ist.
                if start == d or (start < erster and d == erster):
                    row["anzeigen"].append({
                        "id": aid, "page_id": ad.get("page_id"), "page_name": ad.get("page_name"),
                        "bylines": ad.get("bylines"), "start": ad.get("ad_delivery_start_time"),
                        "stopp": ad.get("ad_delivery_stop_time"),
                        "plattformen": [x.lower() for x in ad.get("publisher_platforms") or []],
                        "text_kurz": (" ".join(ad.get("ad_creative_bodies") or []))[:280],
                        "ausgaben": {"min": _bound(ad.get("spend"), "lower_bound"), "max": _bound(ad.get("spend"), "upper_bound")},
                        "impressionen": {"min": _bound(ad.get("impressions"), "lower_bound"), "max": _bound(ad.get("impressions"), "upper_bound")},
                        "aufgeteilt_auf": n, "snapshot_url": strip_token(ad.get("ad_snapshot_url")),
                    })
            for key in ("ausgaben_min", "ausgaben_max", "impressionen_min", "impressionen_max"):
                row[key] = round(row[key], 2)
            row["anteil_zh"] = round(sum(zh) / len(zh), 4) if zh else None
            werte[k][p["id"]] = row
    return werte, {"status": "ok", "fehler": None, "token_gueltig": True}
