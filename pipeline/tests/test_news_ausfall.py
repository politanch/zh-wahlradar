"""Ein einzelner Lauf, in dem Google News nicht erreichbar ist, darf ältere Tage nicht als ausgefallen markieren."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import fetch_data
from channels import news
from outputs import _consecutive_bad

TZ = ZoneInfo("Europe/Zurich")


def _cfg():
    return {"config_version": 1, "erhebung_start": "2026-10-01", "nachlauf_tage": 3,
            "kandidierende": [{"id": "a", "name": "Anna Muster", "aktiv": True}],
            "kanaele": {"wikipedia": {"enabled": False}, "news": {"enabled": True, "ausschnitte": {"enabled": False}},
                        "meta_ads": {"enabled": False}}}


def _snap(k):
    return {"schema_version": 1, "bezugstag": k, "erstellt": f"{k}T13:00:00+01:00", "werte": {},
            "kanal_status": {"news": {"status": "ok", "fehler": None, "quellen_ok": 1, "quellen_fehler": 0}}}


def test_gesperrter_lauf_behaelt_alten_status(monkeypatch):
    days = [date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 20)]
    failed = {"status": "failed", "fehler": "1 Quelle(n) nicht erreichbar: Google News: HTTP 503", "quellen_ok": 0, "quellen_fehler": 1}
    monkeypatch.setattr(news, "fetch", lambda *a, **k: ({d.isoformat(): {"a": None} for d in days}, failed))
    monkeypatch.setattr(fetch_data.meta_ads, "status_disabled", lambda c: {"status": "disabled", "fehler": None})
    snaps = {k: _snap(k) for k in ("2026-12-18", "2026-12-19")}
    fetch_data.live_run(_cfg(), days, snaps, datetime(2026, 12, 21, 10, tzinfo=TZ), TZ)
    assert snaps["2026-12-18"]["kanal_status"]["news"]["status"] == "ok"
    assert snaps["2026-12-19"]["kanal_status"]["news"]["status"] == "ok"
    assert snaps["2026-12-20"]["kanal_status"]["news"]["status"] == "failed"
    assert _consecutive_bad([snaps[d.isoformat()] for d in days], "news") == 1


def test_503_wird_wiederholt_und_bremst_folgende_feeds_nicht(monkeypatch):
    aufrufe, pausen = [], []

    class R:
        status_code = 503

    monkeypatch.setattr(news.requests, "get", lambda url, **k: aufrufe.append(url) or R())
    monkeypatch.setattr(news.time, "sleep", pausen.append)
    persons = [{"id": "a", "name": "Anna Muster", "suchbegriffe": ["Anna Muster"]},
               {"id": "b", "name": "Beat Beispiel", "suchbegriffe": ["Beat Beispiel"]}]
    _, st = news.fetch(persons, [date(2026, 12, 20)], {"enabled": True}, [], TZ)
    assert st["status"] == "failed"
    assert len(aufrufe) == 4          # erster Feed 3 Versuche, zweiter nur einer
    assert pausen == [0, 30, 90, 0]
