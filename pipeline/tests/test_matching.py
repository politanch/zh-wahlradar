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
