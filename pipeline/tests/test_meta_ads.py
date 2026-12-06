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


def test_frueher_gelieferte_anzeige_zaehlt_weiter(monkeypatch):
    """Meta liefert eine Anzeige nicht mehr, die ein früherer Lauf hatte: sie bleibt in Summen und Liste."""
    from datetime import date
    from channels.meta_ads import bekannte_anzeigen
    monkeypatch.setenv("META_ACCESS_TOKEN", "SECRET")
    alt = {"id": "9", "page_id": "p1", "page_name": "P", "start": "2026-11-21", "stopp": None, "plattformen": ["facebook"],
           "text_kurz": "Anna Müller", "ausgaben": {"min": 300, "max": 399}, "impressionen": {"min": 1000, "max": 1999}, "aufgeteilt_auf": 1}
    snaps = {"2026-11-21": {"kanal_status": {"meta_ads": {"status": "ok"}}, "werte": {"a": {"meta_ads": {"anzeigen": [alt]}}}}}
    persons = [{"id": "a", "suchbegriffe": ["Anna Müller"], "meta_page_ids": []}]
    werte, st = fetch(persons, [date(2026, 11, 22)], {"enabled": True, "pause_sekunden": 0}, [], date(2026, 10, 1),
                      session=_Session(), bekannt=bekannte_anzeigen(snaps))
    row = werte["2026-11-22"]["a"]
    assert row["anzeigen_aktiv"] == 2 and row["ausgaben_max"] == 199 + 399
    assert sorted(x["id"] for x in row["anzeigen"]) == ["1", "9"]
    assert st["anzeigen_geliefert"] == 1 and st["anzeigen_aus_frueheren_laeufen"] == 1


def test_abgelaufene_bekannte_anzeige_faellt_aus_dem_fenster(monkeypatch):
    from datetime import date
    from channels.meta_ads import bekannte_anzeigen
    monkeypatch.setenv("META_ACCESS_TOKEN", "SECRET")
    alt = {"id": "9", "start": "2026-09-01", "stopp": "2026-10-05", "ausgaben": {"min": 0, "max": 99}}
    snaps = {"2026-10-01": {"kanal_status": {"meta_ads": {"status": "ok"}}, "werte": {"a": {"meta_ads": {"anzeigen": [alt]}}}}}
    persons = [{"id": "a", "suchbegriffe": ["Anna Müller"], "meta_page_ids": []}]
    werte, st = fetch(persons, [date(2026, 11, 22)], {"enabled": True, "pause_sekunden": 0}, [], date(2026, 10, 1),
                      session=_Session(), bekannt=bekannte_anzeigen(snaps))
    assert werte["2026-11-22"]["a"]["ausgaben_max"] == 199 and st["anzeigen_aus_frueheren_laeufen"] == 0


def test_archiv_volltext_in_ads_datensatz():
    from datetime import datetime
    from outputs import build_ads
    cfg = {"kandidierende": [{"id": "a", "name": "A"}]}
    alt = {"id": "1", "start": "2026-11-01", "text_kurz": "kurz"}
    neu = dict(alt, texte=["Langer Text " * 40], link_titel=["Jetzt wählen"], anteil_zh=0.9)
    snaps = {"2026-11-01": {"werte": {"a": {"meta_ads": {"anzeigen": [neu]}}}},
             "2026-11-02": {"werte": {"a": {"meta_ads": {"anzeigen": [alt]}}}}}
    r = build_ads(cfg, snaps, datetime(2026, 11, 3))["anzeigen"][0]
    assert r["texte"] == neu["texte"] and r["link_titel"] == ["Jetzt wählen"] and r["anteil_zh"] == 0.9


class _SessionNeueSeite:
    """Neue eigene Seite: Anzeigentext ohne Namen, Name nur im Seitennamen."""
    def get(self, url, params=None, timeout=None):
        return _Resp({"data": [{
            "id": "7", "page_id": "p9", "page_name": "Anna Müller", "bylines": "Anna Müller",
            "ad_delivery_start_time": "2026-11-20", "ad_creative_bodies": ["Am 8. März in den Regierungsrat!"],
            "spend": {"lower_bound": "0", "upper_bound": "99"}, "impressions": {"lower_bound": "0", "upper_bound": "999"},
            "currency": "CHF", "publisher_platforms": ["FACEBOOK"],
        }]})


def test_neue_seite_ohne_namen_im_text_wird_erkannt(monkeypatch):
    from datetime import date
    monkeypatch.setenv("META_ACCESS_TOKEN", "SECRET")
    persons = [{"id": "a", "suchbegriffe": ["Anna Müller"], "meta_page_ids": []}]
    werte, st = fetch(persons, [date(2026, 11, 20)], {"enabled": True, "pause_sekunden": 0}, [], date(2026, 10, 1),
                      session=_SessionNeueSeite())
    assert werte["2026-11-20"]["a"]["anzeigen_aktiv"] == 1
    assert st["seiten_ohne_hinterlegte_id"] == [{"page_id": "p9", "page_name": "Anna Müller", "person": "a"}]
