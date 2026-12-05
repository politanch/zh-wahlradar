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
