#!/usr/bin/env python3
"""ZH-Wahlradar 2027: täglicher Datenlauf.

    python pipeline/fetch_data.py                    # Nachlauf der letzten Tage
    python pipeline/fetch_data.py --backfill 2026-10-01
    python pipeline/fetch_data.py --dry-run          # schreibt nach ./out/
    python pipeline/fetch_data.py --rebuild          # nur Aggregate aus vorhandenen Snapshots
    python pipeline/fetch_data.py --srf-videos       # nur SRF-Videos über die Untertitel prüfen, dann Aggregate
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jsonschema  # noqa: E402

import checks  # noqa: E402
import outputs  # noqa: E402
from channels import artikel, excerpts, meta_ads, news, srf_video, wikipedia  # noqa: E402

ROOT = HERE.parent
PFLICHT = ("wikipedia", "news")


def load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass


def schema(name: str) -> dict:
    return json.loads((HERE / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def validate(obj: dict, name: str, label: str):
    try:
        jsonschema.validate(obj, schema(name))
    except jsonschema.ValidationError as e:
        sys.exit(f"Schemafehler in {label}: {e.message} (Pfad: {'/'.join(map(str, e.absolute_path))})")
    if "access_token=" in json.dumps(obj):
        sys.exit(f"Abbruch: {label} enthält einen access_token")


def write_json(path: Path, obj: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=1 if "history" in path.parts else None, separators=None if "history" in path.parts else (",", ":"))
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    path.write_text(text, encoding="utf-8")


def load_snapshots(hist: Path) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(hist.glob("*.json"))}


def live_run(cfg, days, snapshots, now, tz):
    persons = [p for p in cfg["kandidierende"] if p.get("aktiv", True)]
    ctx = cfg.get("globale_kontextbegriffe", [])
    kan = cfg["kanaele"]
    results, status = {}, {}
    # RSS liefert nur jüngere Einträge. Beim Backfill werden bis zu 14 Tage gezählt, ältere Tage bleiben ohne News.
    news_tage = cfg.get("nachlauf_tage", 3) if len(days) <= cfg.get("nachlauf_tage", 3) else min(len(days), int(kan["news"].get("backfill_tage", 14)))

    for name, fn in (
        ("wikipedia", lambda: wikipedia.fetch(persons, days, kan["wikipedia"])),
        ("news", lambda: news.fetch(persons, [d for d in days if d >= days[-1] - timedelta(days=news_tage - 1)], kan["news"], ctx, tz)),
        ("meta_ads", lambda: meta_ads.fetch(persons, days, kan["meta_ads"], ctx, date.fromisoformat(cfg["erhebung_start"]),
                                                   bekannt=meta_ads.bekannte_anzeigen(snapshots))),
    ):
        c = kan.get(name, {})
        if not c.get("enabled"):
            status[name] = meta_ads.status_disabled(c) if name == "meta_ads" else {"status": "disabled", "fehler": None}
            continue
        try:
            results[name], status[name] = fn()
        except Exception as e:  # Kanal fällt aus, Lauf geht weiter
            results[name], status[name] = None, {"status": "failed", "fehler": meta_ads.scrub(f"{type(e).__name__}: {e}")}
        print(f"  {name}: {status[name]['status']}" + (f" ({status[name]['fehler']})" if status[name].get("fehler") else ""))
        if name == "meta_ads" and "anzeigen_geliefert" in status[name]:
            print(f"    {status[name]['anzeigen_geliefert']} Anzeigen von Meta geliefert, "
                  f"{status[name]['anzeigen_aus_frueheren_laeufen']} fehlende aus früheren Läufen übernommen")
            for seite in status[name].get("seiten_ohne_hinterlegte_id") or []:
                print(f"    Seite ohne hinterlegte ID: {seite['page_name']} ({seite['page_id']}) → {seite['person']}")

    changed = []
    for d in days:
        k = d.isoformat()
        old = snapshots.get(k)
        snap = old or {"schema_version": 1, "bezugstag": k, "erstellt": now.isoformat(timespec="seconds"), "werte": {}, "kanal_status": {}}
        snap.update(aktualisiert=now.isoformat(timespec="seconds"), config_version=cfg["config_version"])
        for name, st in status.items():
            res = (results.get(name) or {}).get(k)
            if name == "news" and old and (res is None or st["status"] == "failed"):
                # Tag ausserhalb des RSS-Fensters oder Google News in diesem Lauf nicht erreichbar:
                # alten Stand behalten, sonst macht ein einziger gesperrter Lauf drei Tage «ausgefallen»
                continue
            snap["kanal_status"][name] = st if res is not None or st["status"] in ("disabled", "failed") else {"status": "failed", "fehler": "keine Daten für Bezugstag"}
            for p in cfg["kandidierende"]:
                row = snap["werte"].setdefault(p["id"], {"wikipedia": None, "news": None, "meta_ads": None})
                v = (res or {}).get(p["id"])
                if name == "news":
                    row["news"] = news.merge(row.get("news"), v) if v else row.get("news")
                elif v is not None or st["status"] != "ok":
                    row[name] = v
        snapshots[k] = snap
        changed.append(k)
    # Textausschnitte für die Meldungen im News-Fenster (Stelle mit dem Namen, kurz)
    aus_cfg = dict(kan.get("news", {}).get("ausschnitte", {}), _namen=[p["name"] for p in cfg["kandidierende"]])
    if status.get("news", {}).get("status") in ("ok", "partial") and aus_cfg.get("enabled", True):
        byid = {p["id"]: p for p in cfg["kandidierende"]}
        items, ohne = [], []
        for k in sorted(changed, reverse=True)[:news_tage]:
            for pid, row in snapshots[k]["werte"].items():
                for h in ((row or {}).get("news") or {}).get("schlagzeilen", []):
                    if pid in byid:
                        items.append((h, byid[pid], k))
                for h in ((row or {}).get("news") or {}).get("ohne_kontext", []):
                    if pid in byid:  # nicht gezählt, aber mit Ausschnitt zum Nachprüfen
                        ohne.append((h, byid[pid], k))
        try:
            st = excerpts.enrich([(h, p) for h, p, _ in items + ohne], aus_cfg)
            print(f"  ausschnitte: {st['gefunden']} Ausschnitte aus {st['versucht']} abgerufenen Artikeln")
            print(f"  im Artikeltext nachgetragen: {kreuz_zuordnen(items, st['seiten'], cfg, snapshots, st.get('koerper'))}")
            beobachtung_melden(snapshots, changed)
            print(f"  Kontextbegriff im Artikeltext: {kontext_im_artikel(ohne, cfg, snapshots)}")
            for h, _, _ in ohne:  # nicht bei jedem Lauf neu abrufen
                if h.get("ausschnitt_status") in ("ok", "nicht_im_text"):
                    h["kreuz_geprueft"] = excerpts.KREUZ_VERSION
        except Exception as e:  # Ausschnitte sind Zusatz, der Lauf geht weiter
            print(f"  ausschnitte: fehlgeschlagen ({type(e).__name__})")
    changed += srf_pruefen(cfg, snapshots, changed)
    ok = [c for c in PFLICHT if status.get(c, {}).get("status") in ("ok", "partial")]
    return changed, ok


def srf_pruefen(cfg, snapshots, changed) -> list[str]:
    """SRF-Videos zählen nur mit Namen in den Untertiteln (alle Tage, auch ältere). Liefert zusätzlich geänderte Tage."""
    vcfg = cfg["kanaele"].get("news", {}).get("srf_videos", {})
    vorher = {k: json.dumps(s, sort_keys=True) for k, s in snapshots.items()}
    try:
        st = srf_video.pruefen(snapshots, {p["id"]: p for p in cfg["kandidierende"]}, vcfg)
    except Exception as e:  # Zusatzprüfung, der Lauf geht weiter
        print(f"  srf-videos: fehlgeschlagen ({type(e).__name__}: {e})")
        return []
    if st.get("videos"):
        print(f"  srf-videos: {st['videos']} Treffer, {st['abgerufen']} Untertitel abgerufen "
              f"(Name gefunden {st['gefunden']}, nicht gefunden {st['nicht_gefunden']}, keine Untertitel {st['keine']}, "
              f"nicht erreichbar {st['nicht_erreichbar']}), {st['dubletten']} Dubletten")
    return [k for k, s in snapshots.items() if k not in changed and json.dumps(s, sort_keys=True) != vorher.get(k)]


def beobachtung_melden(snapshots, tage) -> None:
    """Beobachtungsmodus Haupttext: auflisten, welche gezählten Treffer bei Umstellung wegfallen würden (zählt nichts um)."""
    n = 0
    for k in sorted(tage):
        for pid, row in (snapshots[k].get("werte") or {}).items():
            for h in (((row or {}).get("news") or {}).get("schlagzeilen", [])):
                if h.get("haupttext") == "nur_nebenbei" and h.get("zaehlt") is not False:
                    n += 1
                    print(f"    Haupttext ohne Namen: {k} {pid} | {h.get('quelle')} | {h['titel'][:70]} | {h.get('artikel_url')}")
    print(f"  Beobachtung Haupttext: {n} gezählte Treffer nennen die Person nur ausserhalb des Haupttexts")


def kreuz_zuordnen(items, seiten, cfg, snapshots, koerper=None) -> int:
    """Ein abgerufener Artikel zählt für alle Kandidierenden, deren vollständiger Name im Artikeltext steht.

    Google News liefert pro Namenssuche nur eine Auswahl. Erwähnt ein Artikel, der über die Suche nach Person A
    gefunden wurde, auch Person B, fehlt er sonst bei B. Das gilt auch bei Namensgleichheit (kontext_pflicht): Der Artikel
    wurde über eine andere Kandidatur gefunden, es geht also um die Regierungsratswahl. Ausschlussbegriffe gelten immer.
    """
    from matching import normalize_title
    n = 0
    kandidat = [p for p in cfg["kandidierende"] if p.get("aktiv", True)]
    gesehen = set()
    for h, _, k in items:
        target, blocks = seiten.get(h.get("url") or "", (None, None))
        if not blocks or (h.get("url"), k) in gesehen:
            continue
        gesehen.add((h.get("url"), k))
        h["kreuz_geprueft"] = excerpts.KREUZ_VERSION
        for p in kandidat:
            row = snapshots[k]["werte"].setdefault(p["id"], {"wikipedia": None, "news": None, "meta_ads": None})
            nw = row.get("news") or {"artikel": 0, "schlagzeilen": []}
            if any(normalize_title(x["titel"]) == normalize_title(h["titel"]) for x in nw["schlagzeilen"]):
                continue
            if any(t.lower() in " ".join(blocks).lower() for t in p.get("ausschlussbegriffe", [])):
                continue
            terms = p.get("suchbegriffe", []) + [p["name"]]
            sn = excerpts.snippet(blocks, terms, int(cfg["kanaele"]["news"].get("ausschnitte", {}).get("zeichen", 240)))
            if not sn:
                continue
            neu = {kk: h[kk] for kk in ("titel", "quelle", "quelle_url", "url", "publiziert", "kanal", "artikel_url") if kk in h}
            neu.update(grund="name_im_artikel", kreuz_geprueft=excerpts.KREUZ_VERSION, ausschnitt=sn["text"], ausschnitt_name=[sn["name_von"], sn["name_bis"]], ausschnitt_status="ok",
                       eigener_text=excerpts.eigener_text(blocks, (koerper or {}).get(h.get("url") or ""), terms))
            if koerper is not None:
                excerpts.beobachten(neu, koerper.get(h.get("url") or ""), terms)
            if len(nw["schlagzeilen"]) < news.MAX_HEADLINES:
                nw["schlagzeilen"].append(neu)
            nw["artikel"] = (nw.get("artikel") or 0) + 1
            if "treffer" in nw:
                nw["treffer"] += 1
            if nw.get("ohne_kontext"):  # zählt jetzt: aus den nicht gezählten Treffern nehmen
                nw["ohne_kontext"] = [x for x in nw["ohne_kontext"] if normalize_title(x["titel"]) != normalize_title(h["titel"])]
                if not nw["ohne_kontext"]:
                    del nw["ohne_kontext"]
            row["news"] = nw
            n += 1
    return n


def kontext_im_artikel(ohne, cfg, snapshots) -> int:
    """Treffer der eigenen Namenssuche ohne Kontextbegriff in Titel/Anriss: zählt, wenn der Ausschnitt um den Namen
    im Artikeltext einen Kontextbegriff enthält (z. B. «Nicole Wyss und Melanie Berner, AL»)."""
    from matching import matches_person, normalize_title
    n = 0
    for h, p, k in ohne:
        if h.get("ausschnitt_status") != "ok" or not matches_person(h.get("ausschnitt") or "", p, cfg.get("globale_kontextbegriffe", [])):
            continue
        nw = snapshots[k]["werte"][p["id"]]["news"]
        nw["ohne_kontext"] = [x for x in nw.get("ohne_kontext", []) if x is not h]
        if not nw["ohne_kontext"]:
            del nw["ohne_kontext"]
        if any(normalize_title(x["titel"]) == normalize_title(h["titel"]) for x in nw.get("schlagzeilen", [])):
            continue
        neu = {kk: v for kk, v in h.items() if kk != "nicht_gezaehlt"}
        neu.update(grund="kontext_im_artikel", kreuz_geprueft=excerpts.KREUZ_VERSION)
        if len(nw.setdefault("schlagzeilen", [])) < news.MAX_HEADLINES:
            nw["schlagzeilen"].append(neu)
        nw["artikel"] = (nw.get("artikel") or 0) + 1
        if "treffer" in nw:
            nw["treffer"] += 1
        n += 1
    return n


def kontext_aufgehoben(cfg, snapshots) -> list[str]:
    """ohne_kontext-Treffer von Personen ohne kontext_pflicht in die gezählten Treffer übernehmen. Liefert geänderte Tage."""
    from matching import normalize_title
    frei = {p["id"] for p in cfg["kandidierende"] if not p.get("kontext_pflicht")}
    changed = []
    for k, snap in snapshots.items():
        for pid, row in (snap.get("werte") or {}).items():
            nw = (row or {}).get("news")
            if pid not in frei or not nw or not nw.get("ohne_kontext"):
                continue
            titel = {normalize_title(x["titel"]) for x in nw.get("schlagzeilen", [])}
            for h in nw.pop("ohne_kontext"):
                if normalize_title(h["titel"]) in titel:
                    continue
                titel.add(normalize_title(h["titel"]))
                if len(nw.setdefault("schlagzeilen", [])) < news.MAX_HEADLINES:
                    nw["schlagzeilen"].append({kk: v for kk, v in h.items() if kk != "nicht_gezaehlt"})
                nw["artikel"] = (nw.get("artikel") or 0) + 1
                if "treffer" in nw:
                    nw["treffer"] += 1
            changed.append(k)
    return sorted(set(changed))


def artikel_pruefen(cfg, snapshots) -> list[str]:
    """Liefert zusätzlich geänderte Tage. Fehlt bei Teaser-Verdacht die Lead-Angabe, wird der Artikel einmal abgerufen."""
    import requests
    s = requests.Session()
    s.headers.update({"User-Agent": excerpts.BROWSER_UA, "Accept-Language": "de-CH,de;q=0.9"})
    try:
        terms = lambda p: p.get("suchbegriffe", []) + [p["name"]]  # noqa: E731
        st = artikel.pruefen(snapshots, {p["id"]: p for p in cfg["kandidierende"]},
                             artikel.lead_laden(s, terms), artikel.ziel_laden(s, terms))
    except Exception as e:  # Zusatzprüfung, der Lauf geht weiter
        print(f"  artikel-pruefung: fehlgeschlagen ({type(e).__name__}: {e})")
        return []
    print(f"  artikel-pruefung: {st['teaser']} Teaser-Treffer, {st['dubletten']} Dubletten, {st['ziele']} Zielbeiträge von Anrissen nachgetragen, {st['abgerufen']} Abrufe")
    for w in st["warnungen"]:
        print(f"::warning::{w}")
    return st["geaendert"]


def beleg_pruefen(cfg, snapshots) -> list[str]:
    """Unbelegte Treffer einmal nachprüfen (seit 21.12.2026). Regel 1 gilt, Regel 2 wird nur beobachtet."""
    import requests
    aus = cfg["kanaele"].get("news", {}).get("ausschnitte", {})
    muster = list(aus.get("bezugsbegriffe", [])) + [re.escape(p["name"]) for p in cfg["kandidierende"]]
    s = requests.Session()
    s.headers.update({"User-Agent": excerpts.BROWSER_UA, "Accept-Language": "de-CH,de;q=0.9"})
    try:
        st = artikel.beleg_nachholen(snapshots, muster, s, int(aus.get("max_pro_lauf", 150)),
                                     {p["id"]: p for p in cfg["kandidierende"]})
    except Exception as e:  # Beobachtung ist Zusatz
        print(f"  beleg-beobachtung: fehlgeschlagen ({type(e).__name__}: {e})")
        return []
    print(f"  Beleg: {st['abgerufen']} Seiten nachgeprüft; {len(st['frei'])} frei lesbar ohne Namen zählen nicht (Regel 1); "
          f"Beobachtung: {len(st['ohne'])} ohne politischen Bezug fielen bei Regel 2 weg")
    for regel, liste in (("Regel 1 (gilt)", st["frei"]), ("Regel 2 (Beobachtung)", st["ohne"])):
        for k, pid, h in liste:
            print(f"    {regel}: {k} {pid} | {h.get('quelle')} | {h['titel'][:70]} | {h.get('artikel_url')}")
    return st["geaendert"]


def fundstellen_pruefen(cfg, snapshots) -> list[str]:
    """Beobachtung (seit 25.12.2026): wo steht der Name, wenn er nicht im Artikeltext steht? Zählt nichts um."""
    import requests
    vorher = {k: json.dumps(v, sort_keys=True) for k, v in snapshots.items()}
    s = requests.Session()
    s.headers.update({"User-Agent": excerpts.BROWSER_UA, "Accept-Language": "de-CH,de;q=0.9"})
    try:
        st = artikel.fundstellen_nachholen(snapshots, s, int(cfg["kanaele"].get("news", {}).get("ausschnitte", {}).get("max_fundstellen_pro_lauf", 120)),
                                           {p["id"]: p for p in cfg["kandidierende"]})
    except Exception as e:  # Beobachtung ist Zusatz
        print(f"  fundstellen-beobachtung: fehlgeschlagen ({type(e).__name__}: {e})")
        return []
    print(f"  Fundstellen: {st['abgerufen']} Seiten abgerufen, Haupttext bei {st['haupttext_nachgeholt']} Treffern nachgeprüft; "
          f"{len(st['faelle'])} Treffer nennen die Person nicht im Artikeltext; {len(st['rand'])} davon nur in Randspalte/Kommentar (zählen nicht)")
    for k, pid, h in st["rand"]:
        print(f"    Nur Randspalte: {k} {pid} | {h.get('quelle')} | {h['titel'][:60]} | {h.get('artikel_url')}")
    for k, pid, h in st["faelle"]:
        orte = ", ".join(sorted({f["ort"] for f in h["fundorte"]})) or "nicht gefunden"
        print(f"    Fundstelle: {k} {pid} | {h.get('quelle')} | {h['titel'][:60]} | {h.get('artikel_url')} | {orte}")
        for f in h["fundorte"]:
            print(f"      [{f['ort']}] {f['text']}")
    return [k for k, v in snapshots.items() if json.dumps(v, sort_keys=True) != vorher.get(k)]


def kontext_andere_kandidierende(cfg) -> None:
    """Bei kontext_pflicht gilt auch die Nennung einer anderen Kandidatur als Kontext (z. B. «Martin Huber und Andri Silberschmidt»)."""
    for p in cfg["kandidierende"]:
        if p.get("kontext_pflicht"):
            andere = [q["name"] for q in cfg["kandidierende"] if q["id"] != p["id"] and q.get("aktiv", True)]
            p["kontextbegriffe"] = list(dict.fromkeys(list(p.get("kontextbegriffe", [])) + andere))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backfill", metavar="YYYY-MM-DD")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--srf-videos", action="store_true", help="nur SRF-Video-Treffer prüfen (alle Snapshots)")
    ap.add_argument("--today", metavar="YYYY-MM-DD", help="Stichtag überschreiben (Tests)")
    a = ap.parse_args()
    load_env()

    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    validate(cfg, "config", "config.json")
    kontext_andere_kandidierende(cfg)
    tz = ZoneInfo(cfg.get("zeitzone", "Europe/Zurich"))
    now = datetime.now(tz)
    today = date.fromisoformat(a.today) if a.today else now.date()
    yesterday = today - timedelta(days=1)

    data = ROOT / ("out" if a.dry_run else "public") / "data"
    hist_src = ROOT / "public" / "data" / "history"
    snapshots = load_snapshots(hist_src)
    if a.rebuild or a.srf_videos:
        changed = srf_pruefen(cfg, snapshots, []) if a.srf_videos else []
    else:
        start = date.fromisoformat(a.backfill) if a.backfill else yesterday - timedelta(days=cfg.get("nachlauf_tage", 3) - 1)
        days = [start + timedelta(days=i) for i in range((yesterday - start).days + 1)]
        print(f"Lauf für Bezugstage {days[0]} bis {days[-1]}")
        changed, ok = live_run(cfg, days, snapshots, now, tz)
        if not ok:
            sys.exit("Alle Pflichtkanäle ausgefallen, kein Schreiben.")

    # Kontext-Pflicht aufgehoben (z. B. Ernst, Wyss, Berner seit 06.12.2026): früher zurückgehaltene Treffer zählen
    changed += [k for k in kontext_aufgehoben(cfg, snapshots) if k not in changed]
    # Treffer aus ausgeschlossenen Quellen (z. B. polizei.news) zählen nicht, bleiben aber sichtbar
    changed += [k for k in news.quellen_pruefen(snapshots, cfg["kanaele"].get("news", {}).get("quellen_ausschluss", {})) if k not in changed]
    # Medienmitteilungen von Kanton, Städten, Parteien und Kandidierenden (Eigenkommunikation) zählen nicht
    changed += [k for k in news.quellen_pruefen(snapshots, cfg["kanaele"].get("news", {}).get("quellen_eigenkommunikation", {}), "eigenkommunikation") if k not in changed]
    # Einzelne Treffer, die nach Prüfung von Hand nicht zählen
    changed += [k for k in news.treffer_pruefen(snapshots, cfg["kanaele"].get("news", {}).get("treffer_ausschluss", {})) if k not in changed]

    # Teaser-Treffer (Name nur im Anriss eines anderen Beitrags) und derselbe Artikel unter mehreren Adressen zählen nicht
    changed += [k for k in artikel_pruefen(cfg, snapshots) if k not in changed]
    changed += [k for k in beleg_pruefen(cfg, snapshots) if k not in changed]
    changed += [k for k in fundstellen_pruefen(cfg, snapshots) if k not in changed]

    cand, ts, medien = outputs.build(cfg, snapshots, now)
    cand["meta"]["pruefungen"] = checks.pruefen(cfg, snapshots)
    for w in cand["meta"]["warnungen"] + cand["meta"]["pruefungen"]:
        print(f"::warning::{w['text']}")  # erscheint im Lauf-Log und in der Actions-Übersicht
    if os.environ.get("PRUEFBERICHT"):
        Path(os.environ["PRUEFBERICHT"]).write_text(checks.bericht(cand["meta"]["warnungen"], cand["meta"]["pruefungen"]), encoding="utf-8")
    ads = outputs.build_ads(cfg, snapshots, now)
    for k in changed:
        validate(snapshots[k], "snapshot", f"history/{k}.json")
    validate(cand, "candidates", "candidates.json")
    validate(ts, "timeseries", "timeseries.json")
    validate(medien, "news", "news.json")
    validate(ads, "ads", "ads.json")
    polls_path = ROOT / "public" / "data" / "polls.json"
    if polls_path.exists():
        polls = json.loads(polls_path.read_text(encoding="utf-8"))
        validate(polls, "polls", "polls.json")
        known = {p["id"] for p in cfg["kandidierende"]}
        for w in polls["wellen"]:
            unknown = set(w["werte"]) - known
            if unknown:
                sys.exit(f"polls.json: unbekannte IDs in {w['id']}: {sorted(unknown)}")

    for k in changed:
        write_json(data / "history" / f"{k}.json", snapshots[k])
    write_json(data / "candidates.json", cand)
    write_json(data / "timeseries.json", ts)
    write_json(data / "news.json", medien)
    write_json(data / "ads.json", ads)
    write_json(data / "badge-wahl.json", outputs.build_badge(cfg, today))

    # Pflichtkanal 3 Tage in Folge ausgefallen → Lauf rot
    # Erst rot, wenn der Kanal in drei verschiedenen Läufen ausgefallen ist (nicht beim ersten Lauf oder Backfill).
    oldest = snapshots.get((yesterday - timedelta(days=2)).isoformat()) or {}
    seit_laengerem = oldest.get("erstellt", now.isoformat())[:10] <= (now.date() - timedelta(days=2)).isoformat()
    for c in PFLICHT:
        if seit_laengerem and outputs._consecutive_bad([snapshots.get((yesterday - timedelta(days=i)).isoformat()) for i in (2, 1, 0)], c) >= 3 and not (a.rebuild or a.srf_videos):
            sys.exit(f"Pflichtkanal {c} seit 3 Tagen ausgefallen")
    print(f"Fertig: {len(changed)} Snapshot(s), letzter Bezugstag {cand['meta']['letzter_bezugstag']}")


if __name__ == "__main__":
    main()
