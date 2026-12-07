from channels import news, srf_video

P = {"id": "andri-silberschmidt", "name": "Andri Silberschmidt", "suchbegriffe": ["Andri Silberschmidt", "Andri Silberschmidt-Buhofer"]}
HUBER = {"id": "martin-huber", "name": "Martin Huber", "suchbegriffe": ["Martin Huber"], "kontext_pflicht": True}

VTT = """WEBVTT

1
00:00:01.000 --> 00:00:03.000
Guten Abend und willkommen.

2
00:12:30.500 --> 00:12:33.000
<c.yellow>Heute ist auch Andri</c>

3
00:12:33.000 --> 00:12:35.000
Silber Schmid im Publikum.
"""


def h(url, titel="Video - SRF", **kw):
    return dict({"titel": titel, "quelle": "SRF", "url": "https://news.google.com/rss/articles/x", "artikel_url": url,
                 "publiziert": "2026-11-22T20:00:00+00:00", "grund": "phrasensuche", "ausschnitt_status": "nicht_im_text"}, **kw)


URL_A = "https://www.srf.ch/play/tv/late-night-switzerland/video/mit-gast?urn=urn:srf:video:30991547-d0aa-4bbb-8ccc-123456789abc"
URL_A2 = "https://www.srf.ch/play/tv/late-night-switzerland/video/mit-gast?urn=urn%3Asrf%3Avideo%3A30991547-d0aa-4bbb-8ccc-123456789abc"


def test_video_urn_only_for_play_videos():
    assert srf_video.video_urn(h(URL_A)) == "urn:srf:video:30991547-d0aa-4bbb-8ccc-123456789abc"
    assert srf_video.video_urn(h(URL_A2)) == srf_video.video_urn(h(URL_A))
    assert srf_video.video_urn(h("https://www.srf.ch/news/schweiz/arena-zu-bundesbudget")) is None
    assert srf_video.video_urn(h("https://www.nzz.ch/zuerich/x?urn=urn:srf:video:30991547-d0aa")) is None


def test_video_urn_from_apigee_id():
    # So kam «Wetten, dass..? Live aus Halle» am 05.12.2026 ungeprüft in die Zahl von Andri Silberschmidt
    u = "https://www.srf.ch/play/tv/-/video/apigee?id=b407c327-12fc-4b18-b1de-aa51c40547d0"
    assert srf_video.video_urn(h(u)) == "urn:srf:video:b407c327-12fc-4b18-b1de-aa51c40547d0"
    assert srf_video.video_urn(h("https://www.srf.ch/play/tv/-/video/apigee?id=123")) is None


def test_parse_vtt_and_fuzzy_name_across_cues():
    cues = srf_video.parse_vtt(VTT)
    assert cues[1] == (750.5, "Heute ist auch Andri")
    t = srf_video.suchen(cues, P)
    assert t and t["zeit"] == 750
    assert t["text"][t["name_von"]:t["name_bis"]] == "Andri Silber Schmid"


def test_surname_alone_and_no_false_hit():
    assert srf_video.suchen([(5.0, "Der Silberschmidt hat gesagt")], P)["zeit"] == 5
    assert srf_video.suchen([(5.0, "Der Silberschmid hat gesagt")], P)["zeit"] == 5
    assert srf_video.suchen([(5.0, "Ein Silberschmied bei der Arbeit")], P) is None  # Wort, nicht Name
    assert srf_video.suchen([(5.0, "Silber und Schmidt kaufen ein, Andrea Meier lacht")], P) is None
    # Namensgleichheit: nur voller Name, kein Nachname allein
    assert srf_video.suchen([(1.0, "Herr Huber kommt")], HUBER) is None
    assert srf_video.suchen([(1.0, "Martin Hubr kommt")], HUBER)["zeit"] == 1


def test_parse_ttml():
    cues = srf_video.parse_ttml('<tt><body><div><p begin="00:01:02.000" end="x">Andri<br/>Silberschmidt</p></div></body></tt>')
    assert cues == [(62.0, "Andri Silberschmidt")]


def _snaps(*tage):
    return {k: {"bezugstag": k, "werte": {P["id"]: {"news": {"artikel": len(hs), "schlagzeilen": hs}}}} for k, hs in tage}


def test_pruefen_counts_only_with_subtitle_and_dedupes():
    snaps = _snaps(
        ("2026-11-15", [h("https://www.srf.ch/play/tv/x/video/y?urn=urn:srf:video:aaaaaaaa-0000"), h("https://www.srf.ch/news/text", ausschnitt_status="ok")]),
        ("2026-11-22", [h(URL_A, "mit Gast - SRF"), h(URL_A2, "Büsser empfängt Gast - SRF")]),
    )
    def lade(urn):
        if urn.startswith("urn:srf:video:aaaa"):
            return {"status": "ok", "cues": [(1.0, "Kein Name hier")]}
        return {"status": "ok", "cues": srf_video.parse_vtt(VTT)}
    st = srf_video.pruefen(snaps, {P["id"]: P}, {}, laden_fn=lade)
    n15 = snaps["2026-11-15"]["werte"][P["id"]]["news"]
    n22 = snaps["2026-11-22"]["werte"][P["id"]]["news"]
    assert n15["artikel"] == 1 and n15["treffer"] == 2  # Textbeitrag bleibt, Video ohne Namen fällt weg
    assert n15["schlagzeilen"][0]["nicht_gezaehlt"] == "nicht_in_untertiteln"
    assert "zaehlt" not in n15["schlagzeilen"][1]
    assert n22["artikel"] == 1 and n22["schlagzeilen"][0]["zeitstelle"] == 750
    assert n22["schlagzeilen"][1]["nicht_gezaehlt"] == "dublette"
    assert st["abgerufen"] == 2
    # zweiter Lauf: nichts neu abrufen, Zahlen bleiben gleich
    st2 = srf_video.pruefen(snaps, {P["id"]: P}, {}, laden_fn=lambda u: 1 / 0)
    assert st2["abgerufen"] == 0 and n15["artikel"] == 1 and n22["artikel"] == 1


def test_unreachable_not_counted_then_retried():
    snaps = _snaps(("2026-12-03", [h(URL_A)]))
    srf_video.pruefen(snaps, {P["id"]: P}, {}, laden_fn=lambda u: {"status": "nicht_erreichbar"})
    nw = snaps["2026-12-03"]["werte"][P["id"]]["news"]
    assert nw["artikel"] == 0 and nw["schlagzeilen"][0]["nicht_gezaehlt"] == "untertitel_nicht_erreichbar"
    srf_video.pruefen(snaps, {P["id"]: P}, {}, laden_fn=lambda u: {"status": "ok", "cues": srf_video.parse_vtt(VTT)})
    assert nw["artikel"] == 1 and "zaehlt" not in nw["schlagzeilen"][0]


def test_title_with_name_counts_without_subtitles():
    snaps = _snaps(("2026-12-03", [h(URL_A, "Andri Silberschmidt in der Arena - SRF", grund="name_im_titel")]))
    srf_video.pruefen(snaps, {P["id"]: P}, {}, laden_fn=lambda u: {"status": "keine"})
    assert snaps["2026-12-03"]["werte"][P["id"]]["news"]["artikel"] == 1


def test_merge_keeps_net_count():
    old = {"artikel": 1, "treffer": 2, "schlagzeilen": [h(URL_A, "A - SRF", zaehlt=False, nicht_gezaehlt="keine_untertitel"), h("https://x.ch/b", "B")]}
    new = {"artikel": 2, "schlagzeilen": [h(URL_A, "A - SRF"), h("https://x.ch/b", "B")]}
    m = news.merge(old, new)
    assert m["artikel"] == 1 and m["treffer"] == 2
