import json

from channels.meta_ads import fetch, scrub, strip_token


def test_token_wird_aus_snapshot_url_entfernt():
    u = strip_token("https://www.facebook.com/ads/archive/render_ad/?id=1&access_token=SECRET123")
    assert "SECRET" not in u and "access_token" not in u and "id=1" in u


def test_fehlermeldung_ohne_token():
    assert "SECRET" not in scrub("bad url ...&access_token=SECRET&x=1", "SECRET")


def test_deaktiviert_ohne_netz(monkeypatch):
    monkeypatch.setenv("META_ACCESS_TOKEN", "SECRET")
    werte, st = fetch([], [], {"enabled": False, "hinweis": "ausstehend"}, [], None)
    assert werte is None and st["status"] == "disabled"
    assert "SECRET" not in json.dumps(st)


def test_fehlender_token(monkeypatch):
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    werte, st = fetch([], [], {"enabled": True}, [], None)
    assert st["status"] == "failed" and st["token_gueltig"] is False


class _Resp:
    status_code = 200
    headers = {"content-type": "application/json"}

    def __init__(self, body):
        self._b = body

    def json(self):
        return self._b


class _Session:
    def get(self, url, params=None, timeout=None):
        return _Resp({"data": [{
            "id": "1", "page_id": "p1", "page_name": "SP Kanton Zürich", "ad_delivery_start_time": "2026-11-20",
            "ad_creative_bodies": ["Anna Müller und Beat Keller in den Regierungsrat"],
            "spend": {"lower_bound": "100", "upper_bound": "199"}, "impressions": {"lower_bound": "1000", "upper_bound": "1999"},
            "currency": "CHF", "publisher_platforms": ["FACEBOOK"],
            "ad_snapshot_url": "https://www.facebook.com/ads/archive/render_ad/?id=1&access_token=SECRET",
        }]})


def test_aufteilung_und_kein_token_in_ausgabe(monkeypatch):
    from datetime import date
    monkeypatch.setenv("META_ACCESS_TOKEN", "SECRET")
    persons = [{"id": "a", "suchbegriffe": ["Anna Müller"], "meta_page_ids": []}, {"id": "b", "suchbegriffe": ["Beat Keller"], "meta_page_ids": []}]
    werte, st = fetch(persons, [date(2026, 11, 20)], {"enabled": True, "pause_sekunden": 0}, [], date(2026, 10, 1), session=_Session())
    row = werte["2026-11-20"]["a"]
    assert st["status"] == "ok" and row["anzeigen_aktiv"] == 1 and row["ausgaben_min"] == 50
    assert "SECRET" not in json.dumps(werte)


def test_aeltere_anzeige_wird_am_ersten_tag_aufgelistet(monkeypatch):
    """Anzeige vom 20.11., Abruf ab 22.11.: sie zählt in den Summen und muss mit Link auffindbar sein."""
    from datetime import date
    monkeypatch.setenv("META_ACCESS_TOKEN", "SECRET")
    persons = [{"id": "a", "suchbegriffe": ["Anna Müller"], "meta_page_ids": []}]
    werte, _ = fetch(persons, [date(2026, 11, 22), date(2026, 11, 23)], {"enabled": True, "pause_sekunden": 0}, [], date(2026, 10, 1), session=_Session())
    assert [x["id"] for x in werte["2026-11-22"]["a"]["anzeigen"]] == ["1"]
    assert werte["2026-11-23"]["a"]["anzeigen"] == []
    assert werte["2026-11-22"]["a"]["anzeigen_neu"] == 0


def test_ads_datensatz_ohne_duplikate():
    from datetime import datetime
    from outputs import build_ads
    cfg = {"kandidierende": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]}
    ad = {"id": "1", "page_name": "P", "start": "2026-11-01", "ausgaben": {"min": 0, "max": 99}}
    snaps = {
        "2026-11-01": {"werte": {"a": {"meta_ads": {"anzeigen": [ad]}}}},
        "2026-11-02": {"werte": {"b": {"meta_ads": {"anzeigen": [dict(ad, stopp="2026-11-02", ausgaben={"min": 100, "max": 199})]}}}},
    }
    out = build_ads(cfg, snaps, datetime(2026, 11, 3))
    assert out["anzahl"] == 1
    r = out["anzeigen"][0]
    assert r["personen"] == ["a", "b"] and r["stopp"] == "2026-11-02" and r["ausgaben"]["max"] == 199
    assert r["erstmals_erfasst"] == "2026-11-01" and r["url"].endswith("?id=1")
