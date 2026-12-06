import json

from channels import excerpts

HTML = """<html><head><meta name="description" content="Kurz">
<script type="application/ld+json">{"@type":"NewsArticle","articleBody":"Im Paywall-Teil steht Mario Fehr ganz am Ende."}</script>
<script>var x = "Natalie Rickli im Script zählt nicht";</script></head>
<body><p>Die Zürcher Regierungsratswahlen rücken näher. Gemäss der neuen Umfrage liegt
<a href="#">Natalie&nbsp;Rickli</a> knapp hinter dem Spitzenreiter, während die SP aufholt und die Mitte
noch einmal nachlegen will.</p><p>Weitere Absätze folgen hier.</p></body></html>"""


def test_snippet_finds_name_in_paragraph():
    sn = excerpts.snippet(excerpts.texts(HTML), ["Natalie Rickli"], 80)
    assert sn and "Natalie" in sn["text"]
    assert sn["text"][sn["name_von"]:sn["name_bis"]].replace(" ", " ") == "Natalie Rickli"
    assert len(sn["text"]) <= 80 + 4
    assert "Script" not in sn["text"]


def test_snippet_falls_back_to_json_ld():
    sn = excerpts.snippet(excerpts.texts(HTML), ["Mario Fehr"], 240)
    assert sn and sn["text"].startswith("Im Paywall-Teil")


def test_snippet_none_when_absent():
    assert excerpts.snippet(excerpts.texts(HTML), ["Andri Silberschmidt"]) is None


def test_snippet_word_boundary():
    assert excerpts.snippet(["Herr Fehrmann sagt"], ["Fehr"]) is None


class FakeResp:
    def __init__(self, text, status=200, ctype="text/html"):
        self.text, self.status_code, self.headers = text, status, {"Content-Type": ctype}
        self.encoding, self.apparent_encoding = "utf-8", "utf-8"


class FakeSession:
    def __init__(self):
        import requests
        self.headers, self.cookies = {}, requests.cookies.RequestsCookieJar()

    def get(self, url, **kw):
        if "news.google.com/rss/articles/" in url:
            return FakeResp('<div data-n-a-sg="SIG" data-n-a-ts="123"></div>')
        return FakeResp(HTML)

    def post(self, url, data=None, **kw):
        assert "SIG" in data and "123" in data
        inner = json.dumps(["garturlres", "https://www.example.ch/artikel-1", 1])
        return FakeResp(")]}'\n\n" + json.dumps([["wrb.fr", "Fbv4je", inner, None]]))


def test_enrich_resolves_and_stores():
    h = {"titel": "T", "url": "https://news.google.com/rss/articles/CBMiABC?oc=5"}
    st = excerpts.enrich([(h, {"name": "Natalie Rickli", "suchbegriffe": ["Natalie Rickli"]})], {"pause_sekunden": 0}, FakeSession())
    assert (st["versucht"], st["gefunden"]) == (1, 1)
    assert h["artikel_url"] == "https://www.example.ch/artikel-1"
    assert h["ausschnitt_status"] == "ok" and "Rickli" in h["ausschnitt"]


def test_kreuz_zuordnen_adds_other_named_person():
    import fetch_data
    cfg = {"kandidierende": [
        {"id": "a", "name": "Natalie Rickli", "suchbegriffe": ["Natalie Rickli"]},
        {"id": "b", "name": "Mario Fehr", "suchbegriffe": ["Mario Fehr"]},
        {"id": "c", "name": "Nora Ernst", "suchbegriffe": ["Nora Ernst"], "kontext_pflicht": True},
    ], "kanaele": {"news": {}}}
    h = {"titel": "T", "quelle": "Q", "url": "u", "publiziert": "2026-11-26T08:00:00+00:00"}
    snaps = {"2026-11-26": {"werte": {"a": {"news": {"artikel": 1, "schlagzeilen": [h]}}}}}
    seiten = {"u": ("https://x.ch/a", excerpts.texts(HTML))}
    assert fetch_data.kreuz_zuordnen([(h, cfg["kandidierende"][0], "2026-11-26")], seiten, cfg, snaps) == 1
    b = snaps["2026-11-26"]["werte"]["b"]["news"]
    assert b["artikel"] == 1 and b["schlagzeilen"][0]["grund"] == "name_im_artikel"
    assert "c" not in snaps["2026-11-26"]["werte"] or not snaps["2026-11-26"]["werte"]["c"].get("news")


def test_kreuz_zuordnen_auch_bei_kontext_pflicht():
    import fetch_data
    html = "<html><body><p>Gäste: Nicole Wyss und Martin Huber diskutieren über das Handyverbot an Schulen.</p></body></html>"
    cfg = {"kandidierende": [
        {"id": "a", "name": "Martin Hübscher", "suchbegriffe": ["Martin Hübscher"]},
        {"id": "w", "name": "Nicole Wyss", "suchbegriffe": ["Nicole Wyss"], "kontext_pflicht": True},
        {"id": "h", "name": "Martin Huber", "suchbegriffe": ["Martin Huber"], "kontext_pflicht": True, "ausschlussbegriffe": ["Handyverbot"]},
    ], "kanaele": {"news": {}}}
    h = {"titel": "Handyverbot an Schulen - TeleZüri", "quelle": "TeleZüri", "url": "u", "publiziert": "2026-12-01T08:00:00+00:00"}
    alt = {"titel": "Handyverbot an Schulen - TeleZüri", "quelle": "TeleZüri", "url": "u2", "publiziert": "2026-12-01T08:00:00+00:00",
           "nicht_gezaehlt": "kein_kontextbegriff"}
    snaps = {"2026-12-01": {"werte": {"a": {"news": {"artikel": 1, "schlagzeilen": [h]}},
                                      "w": {"news": {"artikel": 0, "schlagzeilen": [], "ohne_kontext": [alt]}}}}}
    seiten = {"u": ("https://x.ch/a", excerpts.texts(html))}
    assert fetch_data.kreuz_zuordnen([(h, cfg["kandidierende"][0], "2026-12-01")], seiten, cfg, snaps) == 1
    w = snaps["2026-12-01"]["werte"]["w"]["news"]
    assert w["artikel"] == 1 and w["schlagzeilen"][0]["grund"] == "name_im_artikel"
    assert "ohne_kontext" not in w   # zählt jetzt, nicht mehr unter «nicht gezählt»
    assert not (snaps["2026-12-01"]["werte"].get("h") or {}).get("news")  # Ausschlussbegriff gilt weiter


def test_kontext_im_artikel_zaehlt_treffer_ohne_kontext():
    import fetch_data
    p = {"id": "w", "name": "Nicole Wyss", "suchbegriffe": ["Nicole Wyss"], "kontextbegriffe": ["AL"], "kontext_pflicht": True}
    zhk = {"titel": "Drei Fragen an... Nicole Wyss und Melanie Berner - ZHK", "quelle": "ZHK", "url": "u", "publiziert": "2026-12-04T08:00:00+00:00",
           "nicht_gezaehlt": "kein_kontextbegriff", "ausschnitt_status": "ok",
           "ausschnitt": "Nicole Wyss und Melanie Berner, AL, im «Top-Sharing»"}
    andere = {"titel": "Nicole Wyss eröffnet Café", "quelle": "Q", "url": "v", "publiziert": "2026-12-04T09:00:00+00:00",
              "nicht_gezaehlt": "kein_kontextbegriff", "ausschnitt_status": "ok", "ausschnitt": "Die Wirtin Nicole Wyss eröffnet ein Café."}
    snaps = {"2026-12-04": {"werte": {"w": {"news": {"artikel": 0, "schlagzeilen": [], "ohne_kontext": [zhk, andere]}}}}}
    cfg = {"globale_kontextbegriffe": ["Regierungsrat"]}
    assert fetch_data.kontext_im_artikel([(zhk, p, "2026-12-04"), (andere, p, "2026-12-04")], cfg, snaps) == 1
    nw = snaps["2026-12-04"]["werte"]["w"]["news"]
    assert nw["artikel"] == 1 and nw["schlagzeilen"][0]["grund"] == "kontext_im_artikel"
    assert "nicht_gezaehlt" not in nw["schlagzeilen"][0]
    assert [x["titel"] for x in nw["ohne_kontext"]] == ["Nicole Wyss eröffnet Café"]


def test_kontext_aufgehoben_uebernimmt_zurueckgehaltene_treffer():
    import fetch_data
    cfg = {"kandidierende": [{"id": "w", "name": "Nicole Wyss", "suchbegriffe": ["Nicole Wyss"], "kontext_pflicht": False},
                             {"id": "h", "name": "Martin Huber", "suchbegriffe": ["Martin Huber"], "kontext_pflicht": True}]}
    a = {"titel": "Wahlumfrage RR-Wahlen 2027", "quelle": "TA", "url": "u", "publiziert": "x", "grund": "phrasensuche", "nicht_gezaehlt": "kein_kontextbegriff"}
    b = {"titel": "Skispringen Ramsau", "quelle": "Q", "url": "v", "publiziert": "x", "grund": "phrasensuche", "nicht_gezaehlt": "kein_kontextbegriff"}
    snaps = {"2026-11-26": {"werte": {"w": {"news": {"artikel": 0, "schlagzeilen": [], "ohne_kontext": [a]}},
                                      "h": {"news": {"artikel": 0, "schlagzeilen": [], "ohne_kontext": [b]}}}}}
    assert fetch_data.kontext_aufgehoben(cfg, snaps) == ["2026-11-26"]
    w = snaps["2026-11-26"]["werte"]["w"]["news"]
    assert w["artikel"] == 1 and "ohne_kontext" not in w and "nicht_gezaehlt" not in w["schlagzeilen"][0]
    assert snaps["2026-11-26"]["werte"]["h"]["news"]["ohne_kontext"] == [b]   # Huber: Pflicht bleibt
    assert fetch_data.kontext_aufgehoben(cfg, snaps) == []
