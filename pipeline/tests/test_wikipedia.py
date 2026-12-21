from datetime import date

from channels import wikipedia


class Resp:
    def __init__(self, items, status=200):
        self.items, self.status_code = items, status

    def raise_for_status(self):
        pass

    def json(self):
        return {"items": self.items}


class FakeSession:
    headers = {}
    views = {"user": {"20261129": 50, "20261130": 40}, "spider": {"20261129": 7}, "automated": {"20261130": 3}}

    def __init__(self):
        self.urls = []

    def get(self, url, timeout):
        self.urls.append(url)
        agent = url.split("/all-access/")[1].split("/")[0]
        return Resp([{"timestamp": k + "00", "views": v} for k, v in self.views[agent].items()])


def test_bots_getrennt_von_menschen(monkeypatch):
    monkeypatch.setenv("WIKIMEDIA_USER_AGENT", "test")
    monkeypatch.setattr(wikipedia.time, "sleep", lambda s: None)
    s = FakeSession()
    werte, st = wikipedia.fetch([{"id": "a", "wikipedia_artikel": "Andri Silberschmidt"}, {"id": "b", "wikipedia_artikel": None}],
                                [date(2026, 11, 29), date(2026, 11, 30)], {}, session=s)
    assert st["status"] == "ok"
    assert werte["2026-11-29"]["a"] == {"aufrufe": 50, "bots": 7, "kein_artikel": False}
    assert werte["2026-11-30"]["a"] == {"aufrufe": 40, "bots": 3, "kein_artikel": False}
    assert werte["2026-11-30"]["b"]["kein_artikel"] is True
    assert sum("/user/" in u for u in s.urls) == 1 and sum("/spider/" in u for u in s.urls) == 1


class LueckenSession(FakeSession):
    """Artikel «Wenig» hat am 29.11. keine Aufrufe: die API lässt den Tag weg."""

    def get(self, url, timeout):
        self.urls.append(url)
        if "/user/" in url and "Wenig" in url:
            return Resp([{"timestamp": "2026113000", "views": 2}])
        return super().get(url, timeout)


def test_fehlender_tag_ist_null_aber_nicht_nach_letztem_publizierten(monkeypatch):
    monkeypatch.setenv("WIKIMEDIA_USER_AGENT", "test")
    monkeypatch.setattr(wikipedia.time, "sleep", lambda s: None)
    werte, _ = wikipedia.fetch([{"id": "a", "wikipedia_artikel": "Viel"}, {"id": "w", "wikipedia_artikel": "Wenig"}],
                               [date(2026, 11, 29), date(2026, 11, 30), date(2026, 12, 1)], {}, session=LueckenSession())
    assert werte["2026-11-29"]["w"]["aufrufe"] == 0
    assert werte["2026-11-30"]["w"]["aufrufe"] == 2
    assert werte["2026-12-01"]["w"]["aufrufe"] is None and werte["2026-12-01"]["a"]["aufrufe"] is None
