from metrics import rolling_sum, shares


def test_glaettung_und_luecken():
    assert rolling_sum([1, 1, 1, 1], window=7, max_missing=3) == [None, None, None, 4.0]
    assert rolling_sum([1, None, None, None, 1, 1, 1], 7, 3)[-1] == 4.0
    assert rolling_sum([1, None, None, None, None, 1, 1], 7, 3)[-1] is None


def test_anteile_summe_100():
    s = shares({"a": [3.0], "b": [1.0]}, ["a", "b"])
    assert s["a"][0] == 75.0 and s["b"][0] == 25.0


def test_summe_null_ist_null():
    assert shares({"a": [0.0], "b": [0.0]}, ["a", "b"]) == {"a": [None], "b": [None]}


def test_badge_countdown():
    from datetime import date
    from outputs import build_badge
    cfg = {"wahl": {"datum": "2027-04-04"}}
    assert build_badge(cfg, date(2027, 4, 1))["message"] == "noch 3 Tage"
    assert build_badge(cfg, date(2027, 4, 4))["message"] == "heute"
    assert build_badge(cfg, date(2027, 4, 5))["message"].startswith("vorbei")
