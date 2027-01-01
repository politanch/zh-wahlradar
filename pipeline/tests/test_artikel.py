from channels import artikel, excerpts

TEASER = "Nationalrat, SVP, Bauer – und doch ist Martin Hübscher ein No-Name."


def _h(url, titel, aus=TEASER, **kw):
    return dict(titel=titel, quelle="IP", url="g/" + titel, publiziert="2026-12-11T06:00:00+00:00",
                artikel_url=url, ausschnitt="… " + aus + " …", ausschnitt_status="ok", **kw)


def _snaps(hs, pid="mh"):
    return {"2026-12-11": {"werte": {pid: {"news": {"artikel": len(hs), "schlagzeilen": hs}}}}}


P = {"mh": {"id": "mh", "name": "Martin Hübscher", "suchbegriffe": ["Martin Hübscher"]}}


def test_schluessel_artikelnummer():
    a = artikel.schluessel({"artikel_url": "https://www.tagesanzeiger.ch/schutzstatus-s-461616711318"})
    b = artikel.schluessel({"artikel_url": "https://tagesanzeiger.ch/schutzstatus-s1-461616711318"})
    assert a == b == ("tagesanzeiger.ch", "461616711318")
    assert artikel.schluessel({"artikel_url": "https://insideparadeplatz.ch/2026/12/11/vernissage/"}) == ("insideparadeplatz.ch", "/2026/12/11/vernissage")


def test_teaser_nur_artikel_mit_namen_im_lead_zaehlt():
    hs = [_h("https://ip.ch/2026/12/11/saxo/", "Saxo"), _h("https://ip.ch/2026/12/11/vernissage/", "Vernissage"),
          _h("https://ip.ch/2026/12/11/gold/", "Gold", eigener_text=False)]
    snaps = _snaps(hs)
    st = artikel.pruefen(snaps, P, lambda h, p: "vernissage" in h["artikel_url"] and "voll")
    assert st["teaser"] == 2 and st["abgerufen"] == 2  # Gold hatte die Lead-Angabe schon
    assert [h.get("nicht_gezaehlt") for h in hs] == ["nur_teaser", None, "nur_teaser"]
    assert snaps["2026-12-11"]["werte"]["mh"]["news"]["artikel"] == 1
    assert artikel.pruefen(snaps, P, None)["geaendert"] == []  # zweiter Lauf ändert nichts


def test_teaser_nicht_lesbar_streicht_nichts():
    hs = [_h("https://ip.ch/a/", "A"), _h("https://ip.ch/b/", "B")]
    st = artikel.pruefen(_snaps(hs), P, lambda h, p: None)
    assert st["teaser"] == 0 and st["warnungen"] and all(h.get("zaehlt") is not False for h in hs)


def test_teaser_ohne_eigenen_text_zaehlt_keiner():
    hs = [_h("https://ip.ch/a/", "A"), _h("https://ip.ch/b/", "B")]
    snaps = _snaps(hs)
    st = artikel.pruefen(snaps, P, lambda h, p: False)
    assert st["teaser"] == 2 and snaps["2026-12-11"]["werte"]["mh"]["news"]["artikel"] == 0


def test_verschiedene_ausschnitte_bleiben():
    hs = [_h("https://ip.ch/a/", "A", "Martin Hübscher sagt A"), _h("https://ip.ch/b/", "B", "Martin Hübscher sagt B")]
    assert artikel.pruefen(_snaps(hs), P, None)["teaser"] == 0


def test_dublette_ueber_tage():
    a = _h("https://www.faz.net/x-accg-201709367.html", "A", "eins")
    b = _h("https://www.faz.net/y-accg-201709367.html", "B", "zwei")
    snaps = {"2026-12-08": {"werte": {"mh": {"news": {"artikel": 1, "schlagzeilen": [a]}}}},
             "2026-12-09": {"werte": {"mh": {"news": {"artikel": 1, "schlagzeilen": [b]}}}}}
    st = artikel.pruefen(snaps, P, None)
    assert st["dubletten"] == 1 and b["nicht_gezaehlt"] == "artikel_dublette" and a.get("zaehlt") is not False
    assert snaps["2026-12-09"]["werte"]["mh"]["news"]["artikel"] == 0
    assert snaps["2026-12-08"]["werte"]["mh"]["news"]["artikel"] == 1


def test_andere_nicht_gezaehlt_bleiben_unberuehrt():
    a = _h("https://x.ch/1234567", "A", "eins", zaehlt=False, nicht_gezaehlt="quelle_ausgeschlossen")
    b = _h("https://x.ch/z-1234567", "B", "zwei")
    artikel.pruefen(_snaps([a, b]), P, None)
    assert a["nicht_gezaehlt"] == "quelle_ausgeschlossen" and b.get("zaehlt") is not False


SEITE = """<html><head><meta name="description" content="Bankenthema ohne Politiker"></head><body>
<article><h1>Saxo gibt Gas</h1><p>Die Bank Saxo baut aus und erhöht das Tempo im Schweizer Geschäft deutlich. Die Konkurrenz
reagiert mit Preiserhöhungen, wie mehrere Quellen bestätigen. Postfinance zieht nach und verlangt mehr Gebühren.</p>
<p>Weitere Details zum Ausbau folgen in den nächsten Wochen, heisst es aus dem Umfeld der Bank. Kunden sollen informiert werden.</p></article>
<aside class="widget"><h3>Neueste Beiträge</h3><p>Nationalrat, SVP, Bauer – und doch ist Martin Hübscher ein No-Name.</p></aside>
</body></html>"""


def test_im_lead_und_haupttext_beobachtung():
    terms = ["Martin Hübscher"]
    blocks = excerpts.texts(SEITE)
    assert excerpts.snippet(blocks, terms) is not None  # alter Weg findet den Teaser
    assert excerpts.im_lead(blocks, terms) is False
    h = {"ausschnitt_status": "ok"}
    excerpts.beobachten(h, excerpts.haupttext(SEITE), terms)
    assert h["haupttext"] == "nur_nebenbei"


def test_eigener_text_ueber_haupttext():
    terms = ["Martin Hübscher"]
    seite = SEITE.replace("Die Bank Saxo baut aus", "Martin Hübscher baut aus")
    assert excerpts.eigener_text(excerpts.texts(seite), excerpts.haupttext(seite), terms) == "voll"
    nur_nach = SEITE.replace("Die Bank Saxo baut aus", "Hübscher baut aus")
    assert excerpts.eigener_text(excerpts.texts(nur_nach), excerpts.haupttext(nur_nach), terms) == "nachname"
    assert excerpts.eigener_text(excerpts.texts(SEITE), excerpts.haupttext(SEITE), terms) is False


def test_teaser_nachname_als_rueckfall():
    hs = [_h("https://ip.ch/a/", "A"), _h("https://ip.ch/b/", "B"), _h("https://ip.ch/c/", "C")]
    st = artikel.pruefen(_snaps(hs), P, lambda h, p: "nachname" if h["titel"] == "B" else False)
    assert st["teaser"] == 2 and hs[1].get("zaehlt") is not False


TEASER_SEITE = """<html><body><article><h1>Saxo</h1><p>Bankentext ohne Politiker, lang genug für den Haupttext und mit mehreren
Sätzen, damit die Extraktion greift. Noch ein Satz über Gebühren und Kunden.</p></article>
<aside><a href="/category/videos/">Videos</a><a href="/videos/keine-sau-kennt-sie-herr-huebscher/">Keine Sau kennt Sie, Herr Hübscher</a>
<p>Nationalrat, SVP, Bauer – und doch ist Martin Hübscher ein No-Name.</p><a href="https://andere.ch/x">extern</a></aside></body></html>"""

VIDEO = """<html><head><meta property="og:title" content="«Keine Sau kennt Sie, Herr Hübscher»">
<meta name="description" content="Nationalrat, SVP, Bauer – und doch ist Martin Hübscher ein No-Name."></head><body><p>Video</p></body></html>"""


class _Resp:
    def __init__(self, text):
        self.text, self.status_code = text, 200


class _Sess:
    def __init__(self):
        self.abgerufen = []

    def get(self, url, **kw):
        self.abgerufen.append(url)
        return _Resp(VIDEO if "/videos/keine-sau" in url else TEASER_SEITE)


def test_anriss_links_findet_ziel():
    links = artikel.anriss_links(TEASER_SEITE, "https://insideparadeplatz.ch/2026/12/11/saxo/", ["Martin Hübscher"])
    assert links[0] == "https://insideparadeplatz.ch/videos/keine-sau-kennt-sie-herr-huebscher/"
    assert all("category" not in u and "andere.ch" not in u for u in links)


def test_ziel_wird_einmal_nachgetragen():
    hs = [_h("https://insideparadeplatz.ch/2026/12/11/saxo/", "Saxo"), _h("https://insideparadeplatz.ch/2026/12/11/gold/", "Gold")]
    snaps = _snaps(hs)
    s = _Sess()
    terms = lambda p: p["suchbegriffe"]  # noqa: E731
    st = artikel.pruefen(snaps, P, artikel.lead_laden(s, terms), artikel.ziel_laden(s, terms))
    nw = snaps["2026-12-11"]["werte"]["mh"]["news"]
    assert st["teaser"] == 2 and st["ziele"] == 1
    neu = nw["schlagzeilen"][-1]
    assert neu["grund"] == "ziel_des_anrisses" and "keine-sau" in neu["artikel_url"] and "Hübscher" in neu["titel"]
    assert nw["artikel"] == 1
    # zweiter Lauf: nichts Neues, kein erneuter Abruf
    n = len(s.abgerufen)
    st2 = artikel.pruefen(snaps, P, artikel.lead_laden(s, terms), artikel.ziel_laden(s, terms))
    assert st2["geaendert"] == [] and len(s.abgerufen) == n and nw["artikel"] == 1


def test_schema_kennt_ziel_des_anrisses():
    import json
    from pathlib import Path
    s = json.loads((Path(__file__).parent.parent / "schemas" / "news.schema.json").read_text(encoding="utf-8"))
    assert "ziel_des_anrisses" in json.dumps(s)


FREI = """<html><head><script type="application/ld+json">{"@type":"NewsArticle","isAccessibleForFree":true}</script>
<meta name="description" content="Ein 15-jähriges Mädchen kommt frei."></head><body><p>Der Tod des Kochs löste eine Debatte aus.</p></body></html>"""
PAY = """<html><head><script type="application/ld+json">{"@type":"NewsArticle","isAccessibleForFree":"False"}</script></head>
<body><p>Nebel über dem Flughafen Zürich.</p></body></html>"""
PAY_POL = PAY.replace("Nebel über dem Flughafen Zürich.", "Der Kantonsrat streitet.")


def test_beleg_regel1_gilt_regel2_beobachtet():
    import json as _j
    from pathlib import Path
    muster = _j.loads((Path(__file__).parent.parent / "config.json").read_text(encoding="utf-8"))["kanaele"]["news"]["ausschnitte"]["bezugsbegriffe"]
    seiten = {"https://ta.ch/koch-1": FREI, "https://ta.ch/nebel-2": PAY, "https://ta.ch/rat-3": PAY_POL}

    class S:
        n = 0

        def get(self, u, **kw):
            S.n += 1
            return _Resp(seiten[u])
    hs = [dict(titel=t, quelle="TA", url="g/" + t, publiziert="2026-12-17T06:00:00+00:00", artikel_url=u,
               grund="phrasensuche", ausschnitt_status="nicht_im_text") for t, u in
          (("Koch", "https://ta.ch/koch-1"), ("Nebel-Chaos", "https://ta.ch/nebel-2"), ("Budget", "https://ta.ch/rat-3"))]
    snaps = _snaps(hs)
    st = artikel.beleg_nachholen(snaps, muster, S())
    assert [h.get("beleg") for h in hs] == ["frei_ohne_namen", "ohne_bezug", "mit_bezug"]
    assert hs[0]["nicht_gezaehlt"] == "frei_ohne_namen" and hs[1].get("zaehlt") is not False
    assert snaps["2026-12-11"]["werte"]["mh"]["news"]["artikel"] == 2
    assert len(st["frei"]) == 1 and len(st["ohne"]) == 1
    n = S.n
    st2 = artikel.beleg_nachholen(snaps, muster, S())
    assert S.n == n and st2["geaendert"] == [] and len(st2["frei"]) == 1


def test_regel1_nicht_bei_namen_in_bildlegende():
    html = FREI.replace("<p>Der Tod", "<figure><img alt=''><figcaption>Sicherheitsdirektor Mario Fehr</figcaption></figure><p>Der Tod")
    h = {"titel": "ZH 1 000 000"}
    excerpts.beleg_beobachten(h, html, excerpts.texts(html), [], ["Mario Fehr"])
    assert h.get("beleg") != "frei_ohne_namen"
    assert excerpts.snippet(excerpts.texts(html), ["Mario Fehr"]) is not None  # Legende zählt als Artikeltext


def test_regel1_name_nur_im_alt_text():
    html = FREI.replace("<p>Der Tod", "<img alt='Mario Fehr am Pult'><p>Der Tod")
    h = {"titel": "X"}
    excerpts.beleg_beobachten(h, html, excerpts.texts(html), [], ["Mario Fehr"])
    assert h.get("beleg") != "frei_ohne_namen"


def test_bildlegende_traegt_ausschnitt_nach():
    html = PAY.replace("<p>Nebel", "<figure><figcaption>Stadtpräsident Nicolas Galladé</figcaption></figure><p>Nebel")
    h = {"titel": "Krankenkassenprämien", "ausschnitt_status": "nicht_im_text"}
    excerpts.beleg_beobachten(h, html, excerpts.texts(html), [], ["Nicolas Galladé"])
    assert h["ausschnitt_status"] == "ok" and "beleg" not in h


def test_name_nur_im_quelltext_zaehlt_weiter():
    html = PAY.replace("<p>Nebel", "<img alt='Nicolas Galladé'><p>Nebel")
    h = {"titel": "X", "ausschnitt_status": "nicht_im_text"}
    excerpts.beleg_beobachten(h, html, excerpts.texts(html), [], ["Nicolas Galladé"])
    assert h["beleg"] == "name_im_quelltext"


OHNE_ANGABE = """<html><head><meta name="description" content="Geschenktrends 2026."></head><body><p>Die Schweizer schenken Bücher.</p></body></html>"""


def test_regel1_ohne_paywall_angabe():
    h = {"titel": "Diese Geschenke liegen im Trend"}
    excerpts.beleg_beobachten(h, OHNE_ANGABE, excerpts.texts(OHNE_ANGABE), [], ["Martin Neukom"])
    assert h["frei_lesbar"] is None and h["beleg"] == "frei_ohne_namen"


def test_regel1_rueckwirkend_ohne_abruf():
    hs = [dict(titel=t, quelle="Watson", url="g/" + t, publiziert="2026-12-17T06:00:00+00:00", artikel_url="https://w.ch/" + t,
               grund="phrasensuche", ausschnitt_status="nicht_im_text", beleg_version=artikel.BELEG_VERSION,
               beleg=b, frei_lesbar=f) for t, b, f in (("a", "ohne_bezug", None), ("b", "mit_bezug", None), ("c", "ohne_bezug", False))]
    snaps = _snaps(hs)

    class S:
        def get(self, u, **kw):
            raise AssertionError("kein Abruf nötig")
    st = artikel.beleg_nachholen(snaps, [], S())
    assert [h.get("nicht_gezaehlt") for h in hs] == ["frei_ohne_namen", "frei_ohne_namen", None]
    assert snaps["2026-12-11"]["werte"]["mh"]["news"]["artikel"] == 1 and len(st["frei"]) == 2


SEITE_RAND = """<html><head><title>Laubbläser-Verbot</title><script>var d={"autor":"x","related":"Mario Fehr verteidigt Asylpolitik"};</script></head>
<body><article><p>Die Stadtpolizei erhielt 20 Meldungen.</p><figure><img alt="Foto"><figcaption>Sicherheitsdirektor Mario Fehr am Pult</figcaption></figure></article>
<aside class="meistgelesen"><a href="/x">Mario Fehr kritisiert Bund</a></aside>
<div class="comments"><p>Leser: Mario Fehr sollte zurücktreten</p></div></body></html>"""


def test_fundorte():
    orte = [f["ort"] for f in excerpts.fundorte(SEITE_RAND, ["Mario Fehr"])]
    assert orte == ["seitendaten", "bildlegende", "randspalte", "kommentar"]


def test_fundstellen_nachholen():
    h1 = dict(titel="Laubbläser", quelle="Tsüri", url="g1", publiziert="2026-12-21T06:00:00+00:00", artikel_url="https://t.ch/1",
              grund="phrasensuche", ausschnitt_status="nicht_im_text", beleg="name_im_quelltext", frei_lesbar=None)
    h2 = dict(titel="Budget", quelle="NZZ", url="g2", publiziert="2026-12-21T06:00:00+00:00", artikel_url="https://t.ch/2",
              grund="phrasensuche", ausschnitt_status="ok", ausschnitt="Mario Fehr sagt")
    snaps = _snaps([h1, h2], pid="mf")
    seiten = {"https://t.ch/1": SEITE_RAND, "https://t.ch/2": "<html><body><article><p>Regierungsrat Mario Fehr sagt, das Budget sei solide und ausgeglichen. Die Debatte im Kantonsrat dauerte lange.</p></article></body></html>"}

    class S:
        n = 0

        def get(self, u, **kw):
            S.n += 1
            return _Resp(seiten[u])
    pers = {"mf": {"id": "mf", "name": "Mario Fehr", "suchbegriffe": ["Mario Fehr"]}}
    st = artikel.fundstellen_nachholen(snaps, S(), persons=pers)
    assert S.n == 2 and st["haupttext_nachgeholt"] == 1 and "haupttext" in h2
    assert [x[2]["titel"] for x in st["faelle"]] == ["Laubbläser"] and h1["fundorte"][0]["ort"] == "seitendaten"
    assert snaps["2026-12-11"]["werte"]["mf"]["news"]["artikel"] == 2  # Seitendaten + Bildlegende: zählt weiter
    st2 = artikel.fundstellen_nachholen(snaps, S(), persons=pers)
    assert S.n == 2 and len(st2["faelle"]) == 1


def test_nur_rand():
    assert artikel.nur_rand([{"ort": "randspalte"}, {"ort": "seitendaten"}])
    assert artikel.nur_rand([{"ort": "kommentar"}])
    assert not artikel.nur_rand([{"ort": "seitendaten"}])
    assert not artikel.nur_rand([{"ort": "randspalte"}, {"ort": "bildlegende"}])
    assert not artikel.nur_rand([])


def test_fundstellen_randspalte_zaehlt_nicht():
    html = "<html><body><article><p>Laubbläser sind laut.</p></article><aside class='meistgelesen'><a>Mario Fehr kritisiert Bund</a></aside></body></html>"
    h = dict(titel="Laub", quelle="Tsüri", url="g", publiziert="2026-12-21T06:00:00+00:00", artikel_url="https://t.ch/9",
             grund="phrasensuche", ausschnitt_status="nicht_im_text", beleg="name_im_quelltext")
    snaps = _snaps([h], pid="mf")

    class S:
        def get(self, u, **kw):
            return _Resp(html)
    st = artikel.fundstellen_nachholen(snaps, S(), persons={"mf": {"id": "mf", "name": "Mario Fehr", "suchbegriffe": ["Mario Fehr"]}})
    assert h["nicht_gezaehlt"] == "nur_randspalte" and len(st["rand"]) == 1
    assert snaps["2026-12-11"]["werte"]["mf"]["news"]["artikel"] == 0
