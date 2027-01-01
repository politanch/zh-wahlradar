"""Gezählte Medientreffer bereinigen: Teaser-Treffer und derselbe Artikel unter mehreren Adressen.

Teaser: Manche Seiten zeigen neben dem Artikel Anrisse anderer Beiträge (z. B. «neueste Beiträge» unter dem
Newsletter-Formular). Google findet den Namen dann auch auf Seiten, die die Person gar nicht behandeln. Erkennbar ist
das daran, dass derselbe Ausschnitt bei mehreren Artikeln derselben Quelle vorkommt. Gezählt wird dann nur der Artikel,
dessen eigener Text den Namen enthält (sonst den Nachnamen); nennt ihn keiner, zählt keiner (der Anriss gehört
dann zu einem Beitrag, den Google nicht geliefert hat). Eigener Text heisst: Lead, Meta-Beschreibung, articleBody oder der per trafilatura
ermittelte Haupttext (ohne Seitenleisten und Linklisten).

Dublette: Derselbe Artikel (gleiche Domain und Artikelnummer, sonst gleicher Pfad) zählt pro Person nur einmal,
auch wenn Google ihn unter zwei Adressen oder zwei Titeln liefert.

Beide Fälle bleiben unter «Gefunden, aber nicht gezählt» mit Link sichtbar.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from html.parser import HTMLParser
from urllib.parse import urlsplit

EIGENE = ("nur_teaser", "artikel_dublette")
BELEG_VERSION = 2  # 2: Bildlegenden und Quelltext berücksichtigt (21.12.2026)


def schluessel(h: dict) -> tuple[str, str] | None:
    """Domain plus Artikelnummer (letzte Ziffernfolge ab 6 Stellen im Pfad), sonst Domain plus Pfad."""
    u = h.get("artikel_url")
    if not u:
        return None
    s = urlsplit(u)
    d = s.netloc.lower()
    d = d[4:] if d.startswith("www.") else d
    nr = re.findall(r"\d{6,}", s.path)
    return (d, nr[-1]) if nr else (d, s.path.rstrip("/").lower())


def _ausschnitt(h: dict) -> str:
    t = (h.get("ausschnitt") or "").strip()
    t = t[2:] if t.startswith("… ") else t
    t = t[:-2] if t.endswith(" …") else t
    return " ".join(t.split())


def _zaehlt(h: dict) -> bool:
    return h.get("zaehlt") is not False and not h.get("video_urn")


def pruefen(snapshots: dict, persons: dict, lead_fn=None, ziel_fn=None) -> dict:
    """Markiert Teaser-Treffer und Dubletten in allen Snapshots und setzt die Zahlen neu.

    persons: id → Person. lead_fn(h, person) → True/False/None (None = Seite nicht lesbar); nur für Treffer ohne
    gespeichertes eigener_text ("voll", "nachname" oder False). ziel_fn(treffer, person) → neuer Treffer für den
    Beitrag, zu dem der Anriss führt, oder None. Liefert geänderte Tage, Zähler und Warnungen.
    """
    from channels.srf_video import zaehle
    vorher = {k: json.dumps(s, sort_keys=True) for k, s in snapshots.items()}
    alle: dict[str, list[tuple[str, dict, dict]]] = defaultdict(list)  # Person → (Tag, Treffer, news)
    for k in sorted(snapshots):
        for pid, row in (snapshots[k].get("werte") or {}).items():
            nw = (row or {}).get("news")
            for h in (nw or {}).get("schlagzeilen", []):
                if h.get("nicht_gezaehlt") in EIGENE:  # bei jedem Lauf neu entscheiden
                    h.pop("zaehlt", None)
                    h.pop("nicht_gezaehlt", None)
                alle[pid].append((k, h, nw))

    st = {"teaser": 0, "dubletten": 0, "abgerufen": 0, "ziele": 0, "warnungen": []}
    for pid, treffer in alle.items():
        p = persons.get(pid) or {"id": pid, "name": pid}
        # 1) Teaser: gleicher Ausschnitt bei verschiedenen Artikeln derselben Quelle
        gruppen: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for _, h, _ in treffer:
            key = schluessel(h)
            if _zaehlt(h) and h.get("ausschnitt_status") == "ok" and key and _ausschnitt(h):
                gruppen[(key[0], _ausschnitt(h))].append(h)
        for (dom, _), hs in gruppen.items():
            if len({schluessel(h) for h in hs}) < 2:
                continue
            for h in hs:
                if "eigener_text" not in h and lead_fn:
                    res = lead_fn(h, p)
                    st["abgerufen"] += 1
                    if res is not None:
                        h["eigener_text"] = res
            # voller Name im eigenen Text, sonst Nachname; die anderen Seiten zeigen nur den Anriss
            behalten = {schluessel(h) for h in hs if h.get("eigener_text") == "voll"} or \
                {schluessel(h) for h in hs if h.get("eigener_text") == "nachname"}
            # Nennt keine Seite die Person im eigenen Text, ist der Anriss zu einem Beitrag, den Google nicht geliefert
            # hat (z. B. ein Video): dann zählt keine. Nur wenn alle Seiten lesbar waren, sonst lieber nichts streichen.
            if not behalten and any("eigener_text" not in h for h in hs):
                st["warnungen"].append(f"{p.get('name', pid)}: gleicher Ausschnitt in {len(hs)} Artikeln von {dom}, "
                                       "nicht alle Seiten lesbar; nichts gestrichen")
                continue
            for h in hs:
                if schluessel(h) not in behalten:
                    h["zaehlt"], h["nicht_gezaehlt"] = False, "nur_teaser"
                    st["teaser"] += 1
            if not behalten:
                ziel_nachtragen(hs, p, treffer, ziel_fn, st)
        # 2) Dubletten: derselbe Artikel zählt pro Person einmal (frühester Tag gewinnt)
        gesehen = set()
        for _, h, _ in sorted(treffer, key=lambda x: (x[0], x[1].get("publiziert") or "")):
            key = schluessel(h)
            if not _zaehlt(h) or not key:
                continue
            if key in gesehen:
                h["zaehlt"], h["nicht_gezaehlt"] = False, "artikel_dublette"
                st["dubletten"] += 1
            gesehen.add(key)
        for nw in {id(nw): nw for _, _, nw in treffer}.values():
            zaehle(nw)
    st["geaendert"] = [k for k, s in snapshots.items() if json.dumps(s, sort_keys=True) != vorher.get(k)]
    return st


def ziel_nachtragen(hs, p, treffer, ziel_fn, st) -> None:
    """Der Anriss führt zu einem Beitrag, den Google nicht geliefert hat (z. B. ein Video): diesen einmal zählen.

    Der Zielbeitrag wird beim Tag des frühesten Teaser-Treffers eingetragen. Das Ergebnis der Suche steht in
    anriss_ziel (URL oder None), damit nicht bei jedem Lauf neu gesucht wird.
    """
    if not any("anriss_ziel" in h for h in hs):
        if not ziel_fn:
            return
        neu = ziel_fn(hs, p)
        st["abgerufen"] += 1
        for h in hs:
            h["anriss_ziel"] = (neu or {}).get("artikel_url")
        if not neu:
            return
    else:
        return  # schon gesucht; ein gefundenes Ziel steht bereits in den Treffern
    key = schluessel(neu)
    if any(schluessel(x) == key for _, x, _ in treffer):
        return
    tag, erster, nw = min(((k, h, n) for k, h, n in treffer if any(h is x for x in hs)), key=lambda t: (t[0], t[1].get("publiziert") or ""))
    neu.setdefault("publiziert", erster.get("publiziert"))
    neu.update(grund="ziel_des_anrisses", kanal=erster.get("kanal", "google_news"))
    nw["schlagzeilen"].append(neu)
    nw["artikel"] = (nw.get("artikel") or 0) + 1
    if "treffer" in nw:
        nw["treffer"] += 1
    treffer.append((tag, neu, nw))
    st["ziele"] += 1


class _Links(HTMLParser):
    """Text und Links einer Seite in Reihenfolge, um den Link beim Anriss zu finden."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.folge: list[tuple[str, str]] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag == "a" and dict(attrs).get("href"):
            self.folge.append(("a", dict(attrs)["href"]))

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.folge.append(("t", data))


def anriss_links(html: str, seite: str, terms: list[str], fenster: int = 30) -> list[str]:
    """Links rund um die erste Nennung der Person, nächste zuerst; nur dieselbe Website, ohne Rubriken/Autoren."""
    from urllib.parse import urljoin
    from channels import excerpts
    p = _Links()
    try:
        p.feed(html)
    except Exception:
        pass
    pats = [excerpts._pattern(t) for t in terms if t.strip()]
    pos = next((i for i, (art, v) in enumerate(p.folge) if art == "t" and any(m.search(v) for m in pats)), None)
    if pos is None:
        return []
    host = (schluessel({"artikel_url": seite}) or ("", ""))[0]
    kand = []
    for i, (art, v) in enumerate(p.folge):
        if art != "a" or abs(i - pos) > fenster:
            continue
        u = urljoin(seite, v).split("#")[0]
        k = schluessel({"artikel_url": u})
        if not k or k[0] != host or k == schluessel({"artikel_url": seite}) or k[1] in ("", "/"):
            continue
        if re.search(r"/(category|kategorie|tag|author|autor|page|feed|wp-login|newsletter)(/|$)", urlsplit(u).path):
            continue
        kand.append((abs(i - pos) + (0 if i < pos else 0.5), u))
    out = []
    for _, u in sorted(kand):
        if u not in out:
            out.append(u)
    return out


def _titel(html: str) -> str | None:
    from html import unescape
    m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html, re.I) or \
        re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return " ".join(unescape(m.group(1)).split()) if m else None


def ziel_laden(session, terms_fn, max_kandidaten: int = 4):
    """ziel_fn für pruefen(): auf einer Teaser-Seite den Link beim Anriss suchen und den Zielbeitrag prüfen."""
    from channels import excerpts

    def get(u):
        try:
            r = session.get(u, timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
            return r.text if r.status_code == 200 else None
        except Exception:
            return None

    def fn(hs, p):
        terms = terms_fn(p)
        gruppe = {schluessel(h) for h in hs}
        for h in hs[:2]:  # der Anriss steht auf allen Seiten gleich; zwei Versuche reichen
            html = get(h.get("artikel_url"))
            if not html:
                continue
            for u in [u for u in anriss_links(html, h["artikel_url"], terms) if schluessel({"artikel_url": u}) not in gruppe][:max_kandidaten]:
                ziel = get(u)
                if not ziel:
                    continue
                titel = _titel(ziel) or u
                blocks, body = excerpts.texts(ziel), excerpts.haupttext(ziel)
                nach = sorted({t.split()[-1] for t in terms if len(t.split()) > 1})
                eigen = excerpts.eigener_text(blocks, body, terms) or \
                    ("nachname" if excerpts.snippet([titel], terms + nach) else False)
                if not eigen:
                    continue
                sn = excerpts.snippet(blocks + ([body] if body else []), terms) or excerpts.snippet([titel], terms + nach)
                neu = {"titel": titel, "quelle": h.get("quelle"), "url": u, "artikel_url": u,
                       "ausschnitt_status": "ok" if sn else "nicht_im_text", "anriss_von": h.get("artikel_url"),
                       "eigener_text": eigen}
                if sn:
                    neu.update(ausschnitt=sn["text"], ausschnitt_name=[sn["name_von"], sn["name_bis"]])
                return neu
        return None
    return fn


def lead_laden(session, terms_fn):
    """lead_fn für pruefen(): Artikel abrufen und prüfen, ob sein eigener Text (Lead oder Haupttext) den Namen enthält."""
    from channels import excerpts
    cache: dict[str, tuple[list[str], str | None] | None] = {}

    def fn(h, p):
        u = h.get("artikel_url")
        if u not in cache:
            try:
                r = session.get(u, timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
                cache[u] = (excerpts.texts(r.text), excerpts.haupttext(r.text)) if r.status_code == 200 else None
            except Exception:
                cache[u] = None
        if cache[u] is None:
            return None
        blocks, body = cache[u]
        return excerpts.eigener_text(blocks, body, terms_fn(p))
    return fn


def beleg_nachholen(snapshots: dict, muster: list[str], session, limit: int = 150, persons: dict | None = None) -> dict:
    """Unbelegte Treffer (Namenssuche, Name nicht im lesbaren Text) einmal abrufen und prüfen.

    Regel 1 gilt (seit 21.12.2026, umgekehrt seit 25.12.2026): Fehlt der Name, zählt der Artikel nur, wenn die
    Seite ausdrücklich eine Paywall angibt (isAccessibleForFree false); sonst frei_ohne_namen. Regel 2 (kein politischer Bezug im freien Teil) wird nur beobachtet.
    Liefert geänderte Tage und die betroffenen Treffer.
    """
    from channels.srf_video import zaehle
    from channels import excerpts
    vorher = {k: json.dumps(s, sort_keys=True) for k, s in snapshots.items()}
    cache: dict[str, tuple[str, list[str]] | None] = {}
    st = {"abgerufen": 0, "frei": [], "ohne": []}
    for k in sorted(snapshots):
        for pid, row in (snapshots[k].get("werte") or {}).items():
            nw = (row or {}).get("news") or {}
            for h in nw.get("schlagzeilen", []):
                if h.get("nicht_gezaehlt") == "frei_ohne_namen":
                    st["frei"].append((k, pid, h))
                    continue
                if h.get("zaehlt") is False or h.get("grund") != "phrasensuche" or h.get("ausschnitt_status") != "nicht_im_text":
                    continue
                u = h.get("artikel_url")
                if u and h.get("beleg_version") != BELEG_VERSION and (u in cache or st["abgerufen"] < limit):
                    if u not in cache:
                        st["abgerufen"] += 1
                        try:
                            r = session.get(u, timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
                            cache[u] = (r.text, excerpts.texts(r.text)) if r.status_code == 200 else None
                        except Exception:
                            cache[u] = None
                    if cache[u]:
                        h["beleg_version"] = BELEG_VERSION
                        p = (persons or {}).get(pid) or {}
                        excerpts.beleg_beobachten(h, *cache[u], muster, p.get("suchbegriffe", []) + ([p["name"]] if p.get("name") else []))
                if h.get("beleg") in ("mit_bezug", "ohne_bezug") and h.get("frei_lesbar") is None:
                    h["beleg"] = "frei_ohne_namen"  # Regel 1 umgekehrt (25.12.2026): keine Paywall-Angabe
                if h.get("beleg") == "frei_ohne_namen":
                    h["zaehlt"], h["nicht_gezaehlt"] = False, "frei_ohne_namen"
                    zaehle(nw)
                    st["frei"].append((k, pid, h))
                elif h.get("beleg") == "ohne_bezug":
                    st["ohne"].append((k, pid, h))
    st["geaendert"] = [k for k, s in snapshots.items() if json.dumps(s, sort_keys=True) != vorher.get(k)]
    return st


FUND_VERSION = 1  # Beobachtung seit 25.12.2026
RAND = {"randspalte", "kommentar"}


def nur_rand(fundorte: list[dict]) -> bool:
    """Name nur in Randspalte/Anriss oder Leserkommentar (Seitendaten zählen dabei nicht als Beleg). Seit 01.01.2027."""
    orte = {f["ort"] for f in fundorte}
    return bool(orte & RAND) and orte <= RAND | {"seitendaten"}


def fundstellen_nachholen(snapshots: dict, session, limit: int = 120, persons: dict | None = None) -> dict:
    """Für gezählte Treffer, deren Name nur im Quelltext steht (beleg name_im_quelltext)
    oder nur ausserhalb des Haupttexts (haupttext nur_nebenbei): festhalten, wo der Name steht (Feld fundorte).
    Gezählte Treffer mit Ausschnitt, aber ohne Haupttext-Prüfung, werden dabei nachgeprüft (Feld haupttext).
    Steht der Name nur in Randspalte/Anriss oder Kommentar, zählt der Treffer nicht (nur_randspalte, seit 01.01.2027).
    """
    from channels import excerpts
    from channels.srf_video import zaehle
    cache: dict[str, str | None] = {}
    st = {"abgerufen": 0, "faelle": [], "haupttext_nachgeholt": 0, "rand": []}

    def laden(u):
        if u not in cache:
            if st["abgerufen"] >= limit:
                return None
            st["abgerufen"] += 1
            try:
                r = session.get(u, timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
                cache[u] = r.text if r.status_code == 200 else None
            except Exception:
                cache[u] = None
        return cache[u]

    for k in sorted(snapshots, reverse=True):
        for pid, row in (snapshots[k].get("werte") or {}).items():
            p = (persons or {}).get(pid) or {}
            terms = p.get("suchbegriffe", []) + ([p["name"]] if p.get("name") else [])
            nw = (row or {}).get("news") or {}
            for h in nw.get("schlagzeilen", []):
                u = h.get("artikel_url")
                if h.get("zaehlt") is False or not u or not terms:
                    continue
                if h.get("ausschnitt_status") == "ok" and "haupttext" not in h:
                    html = laden(u)
                    if html:
                        excerpts.beobachten(h, excerpts.haupttext(html), terms)
                        st["haupttext_nachgeholt"] += 1
                if h.get("beleg") == "name_im_quelltext" or h.get("haupttext") == "nur_nebenbei":
                    if h.get("fund_version") != FUND_VERSION:
                        html = laden(u)
                        if html:
                            h["fundorte"] = excerpts.fundorte(html, terms)
                            h["fund_version"] = FUND_VERSION
                    if "fundorte" in h:
                        st["faelle"].append((k, pid, h))
                        if nur_rand(h["fundorte"]):
                            h["zaehlt"], h["nicht_gezaehlt"] = False, "nur_randspalte"
                            zaehle(nw)
                            st["rand"].append((k, pid, h))
    return st
