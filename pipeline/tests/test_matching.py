import json
from pathlib import Path

from matching import assign, normalize_title

P = json.loads((Path(__file__).parent / "fixtures" / "persons.json").read_text(encoding="utf-8"))
CTX = ["Regierungsrat", "Kanton Zürich"]


def test_wortgrenzen():
    assert assign("Beat Kellerhals gewinnt", P, CTX) == []
    assert assign("Beat Keller gewinnt", P, CTX) == ["b"]


def test_umlaut_variante():
    assert assign("Anna Mueller (SP) kandidiert", P, CTX) == ["a"]
    assert assign("ANNA MÜLLER, SP, kandidiert", P, CTX) == ["a"]


def test_kontextpflicht_und_global():
    assert assign("Anna Müller eröffnet Bäckerei", P, CTX) == []
    assert assign("Anna Müller will in den Regierungsrat", P, CTX) == ["a"]


def test_ausschluss():
    assert assign("Anna Müller (SP) gewinnt Skirennen", P, CTX) == []


def test_mehrfachzuordnung():
    assert sorted(assign("Podium: Anna Müller (SP) und Beat Keller", P, CTX)) == ["a", "b"]


def test_titel_dedupe():
    assert normalize_title("Wahlkampf startet - NZZ") == normalize_title("Wahlkampf startet!")


def test_news_personenfeed_ohne_namen_im_titel():
    from datetime import date
    from zoneinfo import ZoneInfo
    from channels import news
    persons = [dict(P[1], ausschlussbegriffe=["Fussball"]), P[0]]
    feed = {"entries": [
        {"title": "Podium zur Regierungsratswahl", "summary": "", "link": "https://x.ch/a", "published_parsed": (2026, 11, 27, 10, 0, 0)},
        {"title": "Fussball: Cup-Spiel", "summary": "", "link": "https://x.ch/b", "published_parsed": (2026, 11, 27, 11, 0, 0)},
    ]}

    class F(dict):
        bozo = False
    werte, st = news.fetch(persons, [date(2026, 11, 27)], {"google_news": {"enabled": True}, "pause_sekunden": 0}, [], ZoneInfo("Europe/Zurich"), parse=lambda u: F(feed))
    assert werte["2026-11-27"]["b"]["artikel"] == 1   # Phrasensuche, kein Ausschluss
    assert werte["2026-11-27"]["b"]["schlagzeilen"][0]["grund"] == "phrasensuche"
    assert werte["2026-11-27"]["a"]["artikel"] == 0   # kontext_pflicht: Name muss im Text stehen


def test_news_ohne_kontextbegriff_sichtbar_aber_nicht_gezaehlt():
    from datetime import date
    from zoneinfo import ZoneInfo
    from channels import news
    huber = {"id": "h", "name": "Martin Huber", "suchbegriffe": ["Martin Huber"], "kontextbegriffe": ["FDP"],
             "kontext_pflicht": True, "ausschlussbegriffe": ["Skirennläufer"]}
    feed = {"entries": [
        {"title": "Martin Huber eröffnet Bäckerei", "summary": "", "link": "https://x.ch/a", "published_parsed": (2026, 11, 27, 10, 0, 0)},
        {"title": "Skirennläufer Martin Huber gewinnt", "summary": "", "link": "https://x.ch/b", "published_parsed": (2026, 11, 27, 11, 0, 0)},
        {"title": "FDP: Martin Huber kandidiert", "summary": "", "link": "https://x.ch/c", "published_parsed": (2026, 11, 27, 12, 0, 0)},
        {"title": "Podium im Volkshaus", "summary": "", "link": "https://x.ch/d", "published_parsed": (2026, 11, 27, 13, 0, 0)},
    ]}

    class F(dict):
        bozo = False
    werte, _ = news.fetch([huber], [date(2026, 11, 27)], {"google_news": {"enabled": True}, "pause_sekunden": 0}, [], ZoneInfo("Europe/Zurich"), parse=lambda u: F(feed))
    v = werte["2026-11-27"]["h"]
    assert v["artikel"] == 1 and v["schlagzeilen"][0]["titel"] == "FDP: Martin Huber kandidiert"
    titel = {x["titel"]: x for x in v["ohne_kontext"]}
    assert set(titel) == {"Martin Huber eröffnet Bäckerei", "Podium im Volkshaus"}   # Ausschluss (Skirennläufer) fehlt
    assert titel["Martin Huber eröffnet Bäckerei"]["grund"] == "name_im_titel"
    assert titel["Podium im Volkshaus"]["grund"] == "phrasensuche"
    assert all(x["nicht_gezaehlt"] == "kein_kontextbegriff" for x in titel.values())
    # Zusammenführen: bleibt erhalten, fällt weg sobald der Artikel gezählt ist
    m = news.merge({"artikel": 0, "schlagzeilen": [], "ohne_kontext": [titel["Podium im Volkshaus"]]}, v)
    assert m["artikel"] == 1 and len(m["ohne_kontext"]) == 2
    m2 = news.merge(m, {"artikel": 1, "schlagzeilen": [dict(titel["Podium im Volkshaus"], grund="name_im_artikel")]})
    assert [x["titel"] for x in m2["ohne_kontext"]] == ["Martin Huber eröffnet Bäckerei"]


def test_quellen_ausschluss():
    from channels import news
    pol = {"titel": "Dachstuhlbrand - Polizei.news", "quelle": "Polizei.news", "url": "https://news.google.com/rss/articles/x",
           "artikel_url": "https://polizei.news/2026/12/02/dachstuhlbrand/", "publiziert": "2026-12-02T08:00:00+00:00"}
    nzz = {"titel": "Fehr im Kantonsrat - NZZ", "quelle": "NZZ", "url": "https://news.google.com/rss/articles/y",
           "quelle_url": "https://www.nzz.ch", "publiziert": "2026-12-02T09:00:00+00:00"}
    snaps = {"2026-12-02": {"werte": {"f": {"news": {"artikel": 2, "schlagzeilen": [pol, nzz]}}}}}
    assert news.quellen_pruefen(snaps, {"_hinweis": "x", "polizei.news": "Grund"}) == ["2026-12-02"]
    nw = snaps["2026-12-02"]["werte"]["f"]["news"]
    assert nw["artikel"] == 1 and nw["treffer"] == 2
    assert pol["zaehlt"] is False and pol["nicht_gezaehlt"] == "quelle_ausgeschlossen" and "zaehlt" not in nzz
    assert news.quellen_pruefen(snaps, ["polizei.news"]) == []   # zweiter Lauf ändert nichts


def test_andere_kandidatur_als_kontext():
    import fetch_data
    cfg = {"kandidierende": [
        {"id": "h", "name": "Martin Huber", "suchbegriffe": ["Martin Huber"], "kontextbegriffe": ["FDP"], "kontext_pflicht": True},
        {"id": "s", "name": "Andri Silberschmidt", "suchbegriffe": ["Andri Silberschmidt"], "kontext_pflicht": False},
        {"id": "x", "name": "Alt Kandidat", "suchbegriffe": ["Alt Kandidat"], "aktiv": False},
    ]}
    fetch_data.kontext_andere_kandidierende(cfg)
    h = cfg["kandidierende"][0]
    assert h["kontextbegriffe"] == ["FDP", "Andri Silberschmidt"]
    assert assign("Podium mit Martin Huber und Andri Silberschmidt", [h], []) == ["h"]
    assert assign("Martin Huber (CSU) im Interview", [dict(h, ausschlussbegriffe=["CSU"])], []) == []


def test_eigenkommunikation():
    from channels import news
    mm = {"titel": "Medienmitteilung - FDP Zürich", "quelle": "FDP", "url": "https://news.google.com/rss/articles/z",
          "artikel_url": "https://www.fdp-zh.ch/medien/x", "publiziert": "2026-12-20T08:00:00+00:00"}
    kt = {"titel": "Regierungsrat beschliesst - Kanton Zürich", "quelle": "Kanton Zürich", "url": "https://news.google.com/rss/articles/k",
          "artikel_url": "https://www.zh.ch/de/news-uebersicht/x.html", "publiziert": "2026-12-20T09:00:00+00:00"}
    zueri = {"titel": "NZZ", "quelle": "NZZ", "url": "u", "artikel_url": "https://www.nzz.ch/zuerich/x", "publiziert": "2026-12-20T10:00:00+00:00"}
    snaps = {"2026-12-20": {"werte": {"f": {"news": {"artikel": 3, "schlagzeilen": [mm, kt, zueri]}}}}}
    assert news.quellen_pruefen(snaps, {"_hinweis": "x", "fdp-zh.ch": "FDP", "zh.ch": "Kanton"}, "eigenkommunikation") == ["2026-12-20"]
    assert mm["nicht_gezaehlt"] == kt["nicht_gezaehlt"] == "eigenkommunikation" and "zaehlt" not in zueri
    assert snaps["2026-12-20"]["werte"]["f"]["news"]["artikel"] == 1


def test_treffer_ausschluss():
    from channels import news
    a = {"titel": "Nebel", "quelle": "TA", "url": "g", "artikel_url": "https://ta.ch/nebel-1", "publiziert": "2026-12-17T11:00:00+00:00"}
    b = dict(a)
    snaps = {"2026-12-17": {"werte": {"mh": {"news": {"artikel": 1, "schlagzeilen": [a]}},
                                      "x": {"news": {"artikel": 1, "schlagzeilen": [b]}}}}}
    eintr = {"_hinweis": "x", "https://ta.ch/nebel-1": {"person": "mh", "grund": "weg"}}
    assert news.treffer_pruefen(snaps, eintr) == ["2026-12-17"]
    assert a["nicht_gezaehlt"] == "von_hand_entfernt" and a["entfernt_grund"] == "weg" and "zaehlt" not in b
    assert snaps["2026-12-17"]["werte"]["mh"]["news"]["artikel"] == 0
    assert news.treffer_pruefen(snaps, eintr) == []
