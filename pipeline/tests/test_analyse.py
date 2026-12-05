import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analyse"))
from entwurf import pruefe, setze_ein  # noqa: E402
from fakten import rechne  # noqa: E402

DATEN = Path(__file__).resolve().parents[2] / "public" / "data"
FAKTEN = {"a.summe": {"wert": 12, "anzeige": "12", "quelle": "https://x.ch/a"},
          "a.spitze_tag": {"wert": "2026-12-01", "anzeige": "1.12.2026", "quelle": "https://x.ch/b"}}


def test_gueltiger_text_ohne_fehler():
    assert pruefe("Am [[a.spitze_tag]] gab es [[a.summe]] Beiträge.", FAKTEN) == []


def test_ziffern_ausserhalb_platzhalter_werden_abgelehnt():
    assert any("Ziffer" in f for f in pruefe("Es gab 12 Beiträge.", FAKTEN))


def test_unbekannte_und_kaputte_platzhalter():
    fehler = pruefe("[[b.summe]] und [[A Summe]]", FAKTEN)
    assert any("Unbekannter" in f for f in fehler)
    assert any("Fehlerhafter" in f for f in fehler)


def test_verbotene_begriffe():
    assert pruefe("Sie führt die Rangliste an.", FAKTEN)
    assert pruefe("Laut Umfrage liegt er vorne.", FAKTEN)


def test_einsetzen_mit_quelle():
    assert setze_ein("[[a.summe]] Beiträge", FAKTEN) == "[12](https://x.ch/a) Beiträge"


def test_fakten_aus_echten_daten_haben_quelle():
    if not (DATEN / "timeseries.json").exists():
        return
    d = rechne(DATEN)
    assert d["fakten"]
    for fid, f in d["fakten"].items():
        assert f["quelle"].startswith("https://"), fid
        assert not any(w in fid for w in ("index", "rang", "trends", "umfrage")), fid
