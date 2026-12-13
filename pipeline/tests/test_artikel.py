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
