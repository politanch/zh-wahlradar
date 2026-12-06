"""Aggregate aus den Snapshots berechnen: timeseries.json und candidates.json (Spec 9.2, 9.3)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import metrics

LIST_CHANNELS = ("wikipedia", "news")  # je eine eigene Liste, kein Gesamtwert
AD_LIB_AD = "https://www.facebook.com/ads/library/?id={}"
AD_LIB_PAGE = "https://www.facebook.com/ads/library/?active_status=all&ad_type=political_and_issue_ads&country=CH&view_all_page_id={}"


def _raw(snap: dict | None, channel: str, pid: str):
    if not snap:
        return None
    st = snap.get("kanal_status", {}).get(channel, {}).get("status")
    if st in ("failed", "disabled", None):
        return None
    v = snap.get("werte", {}).get(pid, {}).get(channel)
    if v is None:
        return None
    if channel == "wikipedia":
        return v.get("aufrufe")
    if channel == "news":
        return v.get("artikel")
    return v if isinstance(v, (int, float)) else None


def _consecutive_bad(snaps: list[dict | None], channel: str) -> int:
    n = 0
    for s in reversed(snaps):
        st = (s or {}).get("kanal_status", {}).get(channel, {}).get("status")
        if st in ("failed", None):
            n += 1
        else:
            break
    return n


def build(config: dict, snapshots: dict[str, dict], now: datetime):
    persons = config["kandidierende"]
    ids = [p["id"] for p in persons]
    active = [p["id"] for p in persons if p.get("aktiv", True)]
    start = date.fromisoformat(config["erhebung_start"])
    last = max(date.fromisoformat(d) for d in snapshots) if snapshots else None
    days = [start + timedelta(days=i) for i in range((last - start).days + 1)] if last else []  # noch kein Lauf
    daten = [d.isoformat() for d in days]
    snaps = [snapshots.get(d) for d in daten]
    win, maxmiss = config.get("glaettung_tage", 7), config.get("glaettung_max_fehlend", 3)
    kan = config["kanaele"]
    kanaele = [c for c in LIST_CHANNELS if c in kan and kan[c].get("enabled")]

    rohwerte, volumen, summen = {}, {}, {}
    for c in kanaele:
        rohwerte[c] = {pid: [_raw(s, c, pid) for s in snaps] for pid in ids}
        x = {pid: metrics.rolling_sum(rohwerte[c][pid], win, maxmiss) for pid in ids}
        summen[c] = x
        volumen[c] = [None if any(x[p][t] is None for p in active) else sum(x[p][t] for p in active) for t in range(len(daten))]

    # Werbung (Meta): eigene Ansicht
    meta_on = kan.get("meta_ads", {}).get("enabled", False)
    def meta_val(s, pid, key):
        if not s or s.get("kanal_status", {}).get("meta_ads", {}).get("status") != "ok":
            return None
        v = (s.get("werte", {}).get(pid) or {}).get("meta_ads")
        return None if v is None else v.get(key)
    werbung = {k: {pid: [meta_val(s, pid, k) for s in snaps] for pid in ids} for k in ("anzeigen_aktiv", "ausgaben_min", "ausgaben_max", "impressionen_min", "impressionen_max")}
    xa = {pid: metrics.rolling_sum(werbung["anzeigen_aktiv"][pid], win, maxmiss) for pid in ids}
    werbung["anteil_anzeigen"] = metrics.shares(xa, active)

    ts = {
        "schema_version": 1,
        "daten": daten,
        "rohwerte": rohwerte,
        "volumen": {c: metrics.round_series(v, 1) for c, v in volumen.items()},
        "werbung": {k: {pid: metrics.round_series(v) for pid, v in d.items()} for k, d in werbung.items()},
    }

    # Warnungen
    warnungen = []
    for c in kanaele + (["meta_ads"] if meta_on else []):
        bad = _consecutive_bad(snaps, c)
        pflicht = kan[c].get("pflicht", False)
        if (pflicht and bad >= 1) or bad > 7:
            warnungen.append({"kanal": c, "text": f"Kanal {c} seit {bad} Tag(en) ausgefallen"})
    token_ablauf = kan.get("meta_ads", {}).get("token_ablauf")
    if meta_on and token_ablauf and (date.fromisoformat(token_ablauf) - now.date()).days <= 14:
        warnungen.append({"kanal": "meta_ads", "text": f"Meta-Token läuft am {token_ablauf} ab, bitte erneuern"})

    # Status je Kanal (letzter Snapshot) und letzter erfolgreicher Abruf
    kanal_status = {}
    for c in ("wikipedia", "news", "meta_ads"):
        if c not in kan:
            continue
        last_s = next((s for s in reversed(snaps) if s), None)
        default = "noch_kein_lauf" if kan[c].get("enabled") and c != "meta_ads" else "disabled"
        st = (last_s or {}).get("kanal_status", {}).get(c, {"status": default})
        last_ok = next((daten[i] for i in range(len(daten) - 1, -1, -1) if snaps[i] and snaps[i].get("kanal_status", {}).get(c, {}).get("status") in ("ok", "partial")), None)
        kanal_status[c] = {"status": st.get("status"), "letzter_erfolg": last_ok, "hinweis": st.get("hinweis") or kan[c].get("hinweis") if c == "meta_ads" else None}

    def headlines(pid, n=12):
        out = []
        for s in reversed(snaps):
            if not s:
                continue
            for h in ((s.get("werte", {}).get(pid) or {}).get("news") or {}).get("schlagzeilen", []):
                if h.get("zaehlt") is not False:
                    out.append(dict(h, bezugstag=s["bezugstag"]))
            if len(out) >= n:
                break
        return out[:n]

    def recent_ads(pid, tage=30):
        """Alle Anzeigen der letzten Tage, mit öffentlichem Link zur Werbebibliothek (ohne Login). Ohne Obergrenze:
        jede Anzeige, die in die Summen eingeht, muss auffindbar sein."""
        seen, out = set(), []
        for sn in reversed([x for x in snaps if x][-tage:]):
            for a in ((sn.get("werte", {}).get(pid) or {}).get("meta_ads") or {}).get("anzeigen", []):
                if a.get("id") in seen:
                    continue
                seen.add(a.get("id"))
                out.append({k: a.get(k) for k in ("id", "page_id", "page_name", "start", "stopp", "ausgaben", "impressionen", "text_kurz", "aufgeteilt_auf")}
                           | {"url": AD_LIB_AD.format(a.get("id"))})
        return sorted(out, key=lambda a: a.get("start") or "", reverse=True)

    def bots_7t(pid):
        """Bot- und Crawler-Aufrufe der letzten 7 Tage (spider + automated); None, wenn ein Tag fehlt."""
        vals = []
        for sn in snaps[-7:]:
            st = ((sn or {}).get("kanal_status", {}).get("wikipedia") or {}).get("status")
            w = ((sn or {}).get("werte", {}).get(pid) or {}).get("wikipedia") or {}
            if st in ("failed", "disabled", None) or w.get("bots") is None:
                return None
            vals.append(w["bots"])
        return sum(vals) if len(vals) == 7 else None

    def last_val(series):
        for v in reversed(series):
            if v is not None:
                return v
        return None

    kandidierende = []
    for p in persons:
        pid = p["id"]
        kandidierende.append({
            "id": pid, "name": p["name"], "partei": p["partei"], "bisher": p["bisher"], "aktiv": p.get("aktiv", True),
            "farbe": p.get("farbe") or "#5c6b7a",
            "wikipedia_url": (f"https://{kan['wikipedia'].get('projekt', 'de.wikipedia')}.org/wiki/" + p["wikipedia_artikel"].replace(" ", "_")) if p.get("wikipedia_artikel") else None,
            "wikipedia_bots_7t": bots_7t(pid),
            "kein_wikipedia_artikel": next((((sn.get("werte", {}).get(pid) or {}).get("wikipedia") or {}).get("kein_artikel")
                                            for sn in reversed(snaps) if sn and ((sn.get("werte", {}).get(pid) or {}).get("wikipedia"))), not p.get("wikipedia_artikel")),
            "begriffe": {"such": p.get("suchbegriffe", []), "kontext": p.get("kontextbegriffe", []),
                          "ausschluss": p.get("ausschlussbegriffe", []), "kontext_pflicht": p.get("kontext_pflicht", False)},
            "schlagzeilen": headlines(pid),
            "werbung": {
                "status": kanal_status.get("meta_ads", {}).get("status", "disabled"),
                "anteil_anzeigen": None if not meta_on else last_val(ts["werbung"]["anteil_anzeigen"][pid]),
                "anzeigen_aktiv": None if not meta_on else last_val(werbung["anzeigen_aktiv"][pid]),
                "seiten": [{"id": i, "url": AD_LIB_PAGE.format(i)} for i in p.get("meta_page_ids") or []],
                "anzeigen": recent_ads(pid) if meta_on else [],
                "ausgaben_kumuliert": {"min": last_val(werbung["ausgaben_min"][pid]) if meta_on else None,
                                        "max": last_val(werbung["ausgaben_max"][pid]) if meta_on else None, "waehrung": "CHF"},
                "impressionen_kumuliert": {"min": last_val(werbung["impressionen_min"][pid]) if meta_on else None,
                                           "max": last_val(werbung["impressionen_max"][pid]) if meta_on else None},
            },
        })

    # Kontrolle: Summe der aufgelisteten Anzeigen = ausgewiesene Ausgaben. Sonst fehlt eine Quelle.
    # Die Summen umfassen nur Anzeigen, die im Abruffenster (nachlauf_tage) noch liefen, wie im Meta-Abruf.
    if meta_on and daten:
        fenster = (date.fromisoformat(daten[-1]) - timedelta(days=int(kan["meta_ads"].get("nachlauf_tage", 30)))).isoformat()
        for k in kandidierende:
            w = k["werbung"]
            gelistet = sum(((a.get("ausgaben") or {}).get("max") or (a.get("ausgaben") or {}).get("min") or 0) / (a.get("aufgeteilt_auf") or 1)
                           for a in w["anzeigen"] if not a.get("stopp") or a["stopp"][:10] >= fenster)
            summe = w["ausgaben_kumuliert"]["max"] or 0
            if abs(summe - gelistet) > 1:
                warnungen.append({"kanal": "meta_ads", "text": f"Anzeigenliste unvollständig: {k['name']} (Summe CHF {summe:.0f}, aufgelistet CHF {gelistet:.0f})"})

    cand = {
        "schema_version": 1,
        "meta": {
            "aktualisiert": now.isoformat(timespec="seconds"),
            "letzter_bezugstag": daten[-1] if daten else None,
            "platzhalter": bool(config.get("platzhalter")),
            "archiviert": bool(config.get("archiviert")),
            "repository_url": config.get("repository_url"),
            "kanaele_aktiv": kanaele,
            "glaettung_tage": win,
            "kanal_status": kanal_status,
            "warnungen": warnungen,
            "ereignisse": config.get("ereignisse", []),
        },
        "wahl": {k: config["wahl"][k] for k in ("name", "datum", "datum_zweiter_wahlgang", "sitze", "absolutes_mehr")},
        "kandidierende": kandidierende,
    }
    # Medienliste: jede gezählte Meldung mit Grund, dazu die exakten Abfragen (Transparenz)
    from channels.news import search_urls
    news_cfg = kan.get("news", {})
    artikel, nicht_gezaehlt = [], []
    for snap in snaps:
        if not snap:
            continue
        for pid in ids:
            for h in ((snap.get("werte", {}).get(pid) or {}).get("news") or {}).get("schlagzeilen", []):
                eintrag = {"bezugstag": snap["bezugstag"], "person": pid, "titel": h["titel"], "quelle": h["quelle"],
                           "url": h["url"], "publiziert": h["publiziert"], "grund": h.get("grund"), "kanal": h.get("kanal", "google_news"),
                           "artikel_url": h.get("artikel_url"), "ausschnitt": h.get("ausschnitt"), "ausschnitt_name": h.get("ausschnitt_name"),
                           "ausschnitt_status": h.get("ausschnitt_status")}
                if h.get("video_urn"):  # SRF-Video: Beleg aus den Untertiteln mit Zeitstelle
                    eintrag.update(video_urn=h["video_urn"], untertitel=h.get("untertitel"), zeitstelle=h.get("zeitstelle"),
                                   ausschnitt_quelle=h.get("ausschnitt_quelle"))
                if h.get("zaehlt") is False:
                    nicht_gezaehlt.append(dict(eintrag, nicht_gezaehlt=h.get("nicht_gezaehlt")))
                else:
                    artikel.append(eintrag)
            # Treffer der eigenen Namenssuche ohne Kontextbegriff (Namensgleichheit): sichtbar, aber nicht gezählt
            for h in ((snap.get("werte", {}).get(pid) or {}).get("news") or {}).get("ohne_kontext", []):
                nicht_gezaehlt.append({"bezugstag": snap["bezugstag"], "person": pid, "titel": h["titel"], "quelle": h["quelle"],
                                       "url": h["url"], "publiziert": h["publiziert"], "grund": h.get("grund"), "kanal": h.get("kanal", "google_news"),
                                       "artikel_url": h.get("artikel_url"), "ausschnitt": h.get("ausschnitt"), "ausschnitt_name": h.get("ausschnitt_name"),
                                       "ausschnitt_status": h.get("ausschnitt_status"), "nicht_gezaehlt": "kein_kontextbegriff"})
    artikel.sort(key=lambda a: (a["publiziert"], a["person"]), reverse=True)
    nicht_gezaehlt.sort(key=lambda a: (a["publiziert"], a["person"]), reverse=True)
    medien = {
        "schema_version": 1,
        "aktualisiert": now.isoformat(timespec="seconds"),
        "abfragen": {p["id"]: dict(search_urls(p, news_cfg, 7), kontext_pflicht=p.get("kontext_pflicht", False),
                                   kontextbegriffe=list(dict.fromkeys(p.get("kontextbegriffe", []) + (config.get("globale_kontextbegriffe", []) if p.get("kontext_pflicht") else []))),
                                   ausschlussbegriffe=p.get("ausschlussbegriffe", []))
                     for p in persons},
        "rss_feeds": [{"name": f["name"], "url": f["url"]} for f in news_cfg.get("rss_feeds", []) if f.get("url", "").startswith("http")],
        "max_schlagzeilen_pro_tag": 20,
        "artikel": artikel,
        # Gefundene, aber nicht gezählte Treffer bleiben sichtbar (z. B. SRF-Video ohne Namen in den Untertiteln)
        "nicht_gezaehlt": nicht_gezaehlt,
    }
    return cand, ts, medien


def build_ads(config: dict, snapshots: dict[str, dict], now: datetime) -> dict:
    """Inserate-Datensatz: eine Zeile pro Meta-Anzeige über den ganzen Zeitraum, ohne Duplikate.
    Pro Anzeige gilt der jüngste erfasste Stand (Ausgaben, Impressionen, Stopp); `personen` sammelt alle
    Kandidierenden, denen die Anzeige zugeordnet wurde."""
    names = {p["id"]: p["name"] for p in config["kandidierende"]}
    ads: dict[str, dict] = {}
    for k in sorted(snapshots):
        for pid, v in (snapshots[k].get("werte") or {}).items():
            for a in ((v or {}).get("meta_ads") or {}).get("anzeigen") or []:
                aid = a.get("id")
                if not aid:
                    continue
                row = ads.get(aid)
                if row is None:
                    row = ads[aid] = {"id": aid, "personen": [], "erstmals_erfasst": k}
                row.update({f: a.get(f) for f in ("page_id", "page_name", "bylines", "start", "stopp", "plattformen",
                                                   "ausgaben", "impressionen", "aufgeteilt_auf", "text_kurz")})
                for f in ("texte", "link_titel", "link_beschreibungen", "link_ziele", "sprachen", "anteil_zh"):
                    if a.get(f) not in (None, []):  # ältere Snapshots haben nur text_kurz: neuesten vollen Stand behalten
                        row[f] = a[f]
                row["zuletzt_erfasst"] = k
                if pid not in row["personen"]:
                    row["personen"].append(pid)
    rows = []
    for row in ads.values():
        row["personen"] = sorted(row["personen"])
        row["personen_namen"] = [names.get(p, p) for p in row["personen"]]
        row["waehrung"] = "CHF"
        row["url"] = AD_LIB_AD.format(row["id"])
        rows.append(row)
    rows.sort(key=lambda r: (r.get("start") or "", r["id"]), reverse=True)
    return {
        "schema_version": 1,
        "aktualisiert": now.isoformat(timespec="seconds"),
        "quelle": "Meta Ad Library API, politische und gesellschaftliche Anzeigen, Region Zürich",
        "hinweis": "Ausgaben und Impressionen sind Spannen, wie Meta sie ausweist. Ist eine Anzeige mehreren Personen zugeordnet, steht aufgeteilt_auf für die Anzahl Personen. texte enthält den vollständigen Anzeigentext (ab 04.12.2026 erfasst, ältere Anzeigen nur text_kurz). Bilder und Videos liegen bei Meta (url).",
        "anzahl": len(rows),
        "anzeigen": rows,
    }


def build_badge(config: dict, today: date) -> dict:
    """Shields.io-Endpoint für den Countdown-Badge im README (wird mit jedem Datenlauf neu geschrieben)."""
    wahl = date.fromisoformat(config["wahl"]["datum"])
    tage = (wahl - today).days
    if tage > 1:
        msg = f"noch {tage} Tage"
    elif tage == 1:
        msg = "morgen"
    elif tage == 0:
        msg = "heute"
    else:
        msg = f"vorbei ({wahl.strftime('%d.%m.%Y')})"
    return {"schemaVersion": 1, "label": f"Wahl {wahl.strftime('%d.%m.%Y')}", "message": msg, "color": "FF6B00"}
