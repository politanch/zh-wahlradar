from datetime import date, timedelta

from checks import bericht, pruefen

PERS = [{"id": "a", "name": "Anna", "wikipedia_artikel": "Anna"}, {"id": "b", "name": "Beat", "wikipedia_artikel": "Beat"}]
CFG = {"erhebung_start": "2026-11-01", "kandidierende": PERS,
       "kanaele": {"wikipedia": {"enabled": True}, "news": {"enabled": True}, "meta_ads": {"enabled": True}}}


def snap(t, wiki=(20, 30), news=(1, 0), ads=(3, 3)):
    return {"bezugstag": t, "kanal_status": {c: {"status": "ok"} for c in ("wikipedia", "news", "meta_ads")},
            "werte": {p["id"]: {"wikipedia": None if wiki[i] is None else {"aufrufe": wiki[i]},
                                "news": {"artikel": news[i], "schlagzeilen": []},
                                "meta_ads": {"anzeigen_aktiv": ads[i]}} for i, p in enumerate(PERS)}}


def reihe(n=20, **letzter):
    tage = [(date(2026, 11, 1) + timedelta(days=i)).isoformat() for i in range(n)]
    s = {t: snap(t) for t in tage}
    s[tage[-1]] = snap(tage[-1], **letzter)
    return s


def arten(out):
    return sorted((p["art"], p["kanal"] or "-") for p in out)


def test_normaler_verlauf_ohne_befund():
    assert pruefen(CFG, reihe()) == []
    assert bericht([], []) == ""


def test_fehlender_tag_und_fehlender_wert():
    s = reihe()
    del s["2026-11-05"]
    s["2026-11-06"] = snap("2026-11-06", wiki=(None, 30))
    out = pruefen(CFG, s)
    assert arten(out) == [("luecke", "-"), ("luecke", "wikipedia")]
    assert "Anna" in out[1]["text"]


def test_ausgefallener_kanal_ist_keine_luecke():
    s = reihe()
    s["2026-11-06"]["kanal_status"]["wikipedia"] = {"status": "failed"}
    s["2026-11-06"]["werte"]["a"]["wikipedia"] = None
    assert pruefen(CFG, s) == []


def test_wikipedia_plotzlich_null():
    assert arten(pruefen(CFG, reihe(wiki=(0, 0)))) == [("null", "wikipedia")]
    assert arten(pruefen(CFG, reihe(wiki=(0, 30)))) == [("null", "wikipedia")]


def test_ausreisser():
    out = pruefen(CFG, reihe(wiki=(900, 30)))
    assert arten(out) == [("ausreisser", "wikipedia")] and "Anna 900" in out[0]["text"]
    assert pruefen(CFG, reihe(wiki=(90, 30))) == []  # unter der Mindestschwelle


def test_meta_faellt_auf_null():
    assert arten(pruefen(CFG, reihe(ads=(0, 0)))) == [("null", "meta_ads")]


def test_medien_mehrere_tage_null():
    s = reihe()
    for t in list(s)[-3:]:
        s[t] = snap(t, news=(0, 0))
    assert arten(pruefen(CFG, s)) == [("null", "news")]


def test_bericht():
    txt = bericht([{"text": "Kanal news ausgefallen"}], [{"text": "Lücke"}])
    assert txt == "- Kanal news ausgefallen\n- Lücke\n"
