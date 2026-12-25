"""Textausschnitt pro Meldung: Artikel öffnen und die Stelle mit dem Namen kurz festhalten.

Gespeichert wird nur ein kurzer Ausschnitt (Standard 240 Zeichen) um die erste Nennung, nie der ganze Text.
Google-News-Links sind Weiterleitungen und werden über den Google-News-Endpunkt in die Original-URL aufgelöst.
"""
from __future__ import annotations

import json
import re
import time
from html import unescape
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit

import requests

UA = "Mozilla/5.0 (compatible; ZH-Wahlradar/1.0; +https://github.com/politanch/zh-wahlradar)"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
BATCH = "https://news.google.com/_/DotsSplashUi/data/batchexecute"


class _Text(HTMLParser):
    """Sammelt Fliesstext aus <p>, dazu articleBody aus JSON-LD und die Meta-Beschreibung."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paras, self.ld, self.meta = [], [], []
        self._p = 0
        self._skip = 0
        self._ld = False
        self._buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript"):
            if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
                self._ld = True
            else:
                self._skip += 1
        elif tag in ("p", "figcaption"):  # Bildlegenden gehören zum Artikel (z. B. «Sicherheitsdirektor Mario Fehr»)
            self._p += 1
            self._buf = []
        elif tag == "meta" and (a.get("name") or a.get("property") or "").lower() in ("description", "og:description"):
            if a.get("content"):
                self.meta.append(a["content"])

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            if self._ld and tag == "script":
                self._ld = False
            elif self._skip:
                self._skip -= 1
        elif tag in ("p", "figcaption") and self._p:
            self._p -= 1
            t = " ".join("".join(self._buf).split())
            if t:
                self.paras.append(t)

    def handle_data(self, data):
        if self._ld:
            self.ld.append(data)
        elif self._p and not self._skip:
            self._buf.append(data)


KREUZ_VERSION = 2

def _ld_bodies(chunks: list[str]) -> list[str]:
    out = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("articleBody", "description") and isinstance(v, str):
                    out.append(" ".join(unescape(v).split()))
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for c in chunks:
        try:
            walk(json.loads(c))
        except ValueError:
            continue
    return out


def texts(html: str) -> list[str]:
    """Textblöcke eines Artikels, bester zuerst: Absätze, JSON-LD, Meta-Beschreibung."""
    p = _Text()
    try:
        p.feed(html)
    except Exception:  # kaputtes HTML: nehmen, was da ist
        pass
    return [" ".join(p.paras)] + _ld_bodies(p.ld) + p.meta


def im_lead(blocks: list[str], terms: list[str]) -> bool:
    """Name in der eigenen Beschreibung des Artikels (JSON-LD, Meta-Beschreibung), nicht nur irgendwo auf der Seite."""
    return snippet(blocks[1:], terms) is not None


def eigener_text(blocks: list[str], body: str | None, terms: list[str]) -> str | bool:
    """Steht die Person im eigenen Text (Lead/Beschreibung oder Haupttext), nicht nur in einem Anriss zu einem anderen Beitrag?

    "voll": voller Name; "nachname": nur der Nachname (Artikel nennen die Person nach der ersten Nennung oft so,
    und der Lead mit dem vollen Namen fehlt im Haupttext); False: weder noch.
    """
    if im_lead(blocks, terms) or (body and snippet([body], terms)):
        return "voll"
    nach = sorted({t.split()[-1] for t in terms if len(t.split()) > 1})
    if nach and (im_lead(blocks, nach) or (body and snippet([body], nach))):
        return "nachname"
    return False


def haupttext(html: str) -> str | None:
    """Nur der eigentliche Artikeltext (ohne Seitenleisten, Teaser, Linklisten), per trafilatura. None, wenn nicht ermittelbar."""
    try:
        import trafilatura
        return trafilatura.extract(html, include_comments=False, include_tables=False) or None
    except Exception:  # Beobachtung ist Zusatz
        return None


def beobachten(h: dict, body: str | None, terms: list[str]) -> None:
    """Beobachtungsmodus (seit 13.12.2026): festhalten, ob der Name auch im Haupttext steht. Zählt noch nichts um."""
    if h.get("ausschnitt_status") != "ok":
        return
    h["haupttext"] = "kein_text" if not body else ("name_gefunden" if snippet([body], terms) else "nur_nebenbei")


def frei_lesbar(html: str) -> bool | None:
    """schema.org isAccessibleForFree der Seite: True = ganzer Text frei, False = Paywall, None = keine Angabe."""
    m = re.findall(r'"isAccessibleForFree"\s*:\s*"?(true|false|True|False)', html or "")
    return None if not m else m[0].lower() == "true"


def politischer_bezug(texte: list[str], muster: list[str]) -> str | None:
    """Erster Bezugsbegriff im frei lesbaren Teil (Titel, Lead, Beschreibung, Textanfang), sonst None."""
    t = " ".join(x for x in texte if x)
    for m in muster:
        f = re.search(m, t)
        if f:
            return f.group(0)
    return None


def name_im_html(html: str, terms: list[str]) -> bool:
    """Name irgendwo im Seitenquelltext (Bildlegende, Alt-Text, Daten), nicht nur im Fliesstext."""
    t = unescape(html or "")
    return any(_pattern(x).search(t) for x in terms if x.strip())


_RAND = re.compile(r"comment|kommentar|disqus|teaser|related|recommend|empfehl|sidebar|aside|more|weitere|meistgelesen|most-?read|trending|popular|newsletter|footer|nav|menu|ticker|box", re.I)
_KOMMENTAR = re.compile(r"comment|kommentar|disqus", re.I)
_LEER = {"br", "img", "hr", "meta", "link", "input", "source", "wbr", "col", "area", "base", "embed", "param", "track"}


class _Fund(HTMLParser):
    """Sucht den Namen im Quelltext und hält fest, in welchem Umfeld er steht (Beobachtung seit 25.12.2026)."""

    def __init__(self, pats):
        super().__init__(convert_charrefs=True)
        self.pats, self.stack, self.funde = pats, [], []

    def _treffer(self, text, ort):
        for p in self.pats:
            m = p.search(text)
            if m:
                a, b = max(0, m.start() - 70), m.end() + 70
                self.funde.append((ort, re.sub(r"\s+", " ", text[a:b]).strip()))
                return

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for k in ("alt", "title", "content", "aria-label"):
            if a.get(k):
                self._treffer(a[k], "meta" if tag == "meta" else ("alt_text" if k == "alt" else "attribut"))
        if tag not in _LEER:
            self.stack.append((tag, f"{a.get('class') or ''} {a.get('id') or ''}"))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not data.strip():
            return
        tags = [t for t, _ in self.stack]
        cls = " ".join(c for _, c in self.stack)
        if "script" in tags or "noscript" in tags or "style" in tags:
            ort = "seitendaten"
        elif "figcaption" in tags or "figure" in tags:
            ort = "bildlegende"
        elif _KOMMENTAR.search(cls):
            ort = "kommentar"
        elif any(t in tags for t in ("aside", "nav", "footer", "header")) or _RAND.search(cls):
            ort = "randspalte"
        elif "title" in tags:
            ort = "seitentitel"
        else:
            ort = "text_sonst"
        self._treffer(data, ort)


def fundorte(html: str, terms: list[str]) -> list[dict]:
    """Wo steht der Name im Quelltext? Liste von {ort, text} (Umfeld je ~70 Zeichen), höchstens 5."""
    pats = [_pattern(x) for x in terms if x.strip()]
    f = _Fund(pats)
    try:
        f.feed(html or "")
        f.close()
    except Exception:
        pass
    out, gesehen = [], set()
    for ort, text in f.funde:
        if (ort, text) not in gesehen:
            gesehen.add((ort, text))
            out.append({"ort": ort, "text": text[:200]})
    return out[:5]


def beleg_beobachten(h: dict, html: str | None, blocks: list[str] | None, muster: list[str],
                     terms: list[str] | None = None) -> None:
    """Prüfung (seit 21.12.2026) für Treffer ohne Namen im lesbaren Text.

    Steht der Name doch im Artikel (z. B. Bildlegende), wird der Ausschnitt nachgetragen. Steht er irgendwo im
    Quelltext (Alt-Text, Daten), zählt der Treffer weiter (beleg name_im_quelltext). Sonst:
    frei_ohne_namen (Regel 1, gilt: frei lesbar oder ohne Paywall-Angabe → zählt nicht), ohne_bezug (Regel 2, nur Beobachtung), mit_bezug.
    """
    if blocks is None:
        return
    if terms:
        sn = snippet(blocks, terms)
        if sn:
            h.update(ausschnitt=sn["text"], ausschnitt_name=[sn["name_von"], sn["name_bis"]], ausschnitt_status="ok")
            for k in ("beleg", "frei_lesbar", "bezugsbegriff"):
                h.pop(k, None)
            return
        if name_im_html(html or "", terms):
            h.update(beleg="name_im_quelltext", frei_lesbar=frei_lesbar(html or ""), bezugsbegriff=None)
            return
    frei = frei_lesbar(html or "")
    bezug = politischer_bezug([h.get("titel", "")] + blocks, muster)
    h["frei_lesbar"] = frei
    h["bezugsbegriff"] = bezug
    # Regel 1 (seit 25.12.2026 umgekehrt): ohne Namen zählt nur, wer ausdrücklich eine Paywall angibt
    h["beleg"] = "frei_ohne_namen" if frei is not False else ("mit_bezug" if bezug else "ohne_bezug")


def _pattern(term: str) -> re.Pattern:
    parts = [re.escape(w) for w in term.split()]
    return re.compile(r"(?<!\w)" + r"[\s \-]+".join(parts) + r"(?!\w)", re.IGNORECASE)


def snippet(blocks: list[str], terms: list[str], zeichen: int = 240) -> dict | None:
    """Ausschnitt um die erste Nennung eines Suchbegriffs. Liefert Text und Position des Namens im Ausschnitt."""
    pats = [_pattern(t) for t in sorted(terms, key=len, reverse=True) if t.strip()]
    for text in blocks:
        if not text:
            continue
        hits = [m for m in (p.search(text) for p in pats) if m]
        if not hits:
            continue
        m = min(hits, key=lambda x: x.start())
        rest = max(0, zeichen - (m.end() - m.start()))
        a = max(0, m.start() - rest * 2 // 5)
        b = min(len(text), m.end() + rest - (m.start() - a))
        if a > 0:  # an Wortgrenzen schneiden
            sp = text.find(" ", a, m.start())
            a = sp + 1 if sp != -1 else a
        if b < len(text):
            sp = text.rfind(" ", m.end(), b)
            b = sp if sp != -1 else b
        pre, post = ("… " if a > 0 else ""), (" …" if b < len(text) else "")
        s = pre + text[a:b] + post
        start = len(pre) + m.start() - a
        return {"text": s, "name_von": start, "name_bis": start + m.end() - m.start()}
    return None


def resolve_google_news(url: str, session: requests.Session) -> str | None:
    """news.google.com/rss/articles/<id> in die Original-URL auflösen (Signatur von der Artikelseite holen)."""
    parts = urlsplit(url)
    if "news.google.com" not in parts.netloc:
        return url
    gid = parts.path.rstrip("/").split("/")[-1]
    r = session.get(f"https://news.google.com/rss/articles/{gid}", timeout=20)
    if r.status_code != 200:
        return None
    sg = re.search(r'data-n-a-sg="([^"]+)"', r.text)
    ts = re.search(r'data-n-a-ts="([^"]+)"', r.text)
    if not (sg and ts):
        return None
    inner = ('["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
             f'"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{gid}",{ts.group(1)},"{sg.group(1)}"]')
    body = "f.req=" + quote(json.dumps([[["Fbv4je", inner, None, "generic"]]]))
    r = session.post(BATCH, data=body, timeout=20,
                     headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
    if r.status_code != 200 or "\n\n" not in r.text:
        return None
    try:
        rows = json.loads(r.text.split("\n\n", 1)[1])
        for row in rows:
            if isinstance(row, list) and len(row) > 2 and row[0] == "wrb.fr" and row[2]:
                out = json.loads(row[2])[1]
                return out if isinstance(out, str) and out.startswith("http") else None
    except (ValueError, IndexError, TypeError):
        return None
    return None


def enrich(items: list[tuple[dict, dict]], cfg: dict, session: requests.Session | None = None) -> dict:
    """items: (Schlagzeile, Person). Ergänzt artikel_url und ausschnitt in den Schlagzeilen, wo sie noch fehlen."""
    if not cfg.get("enabled", True):
        return {"versucht": 0, "gefunden": 0}
    s = session or requests.Session()
    s.headers.update({"User-Agent": BROWSER_UA, "Accept-Language": "de-CH,de;q=0.9"})
    s.cookies.set("CONSENT", "YES+", domain=".google.com")
    zeichen = int(cfg.get("zeichen", 240))
    limit = int(cfg.get("max_pro_lauf", 150))
    pause = float(cfg.get("pause_sekunden", 1))
    pages: dict[str, tuple[str | None, list[str] | None]] = {}
    koerper: dict[str, str | None] = {}
    roh: dict[str, str | None] = {}
    muster = list(cfg.get("bezugsbegriffe", [])) + [re.escape(n) for n in cfg.get("_namen", [])]
    versucht = gefunden = 0
    for h, p in items:
        # kreuz_geprueft: 2 = auch für Personen mit kontext_pflicht geprüft (seit 06.12.2026); ältere Werte neu prüfen
        if (h.get("ausschnitt_status") in ("ok", "nicht_im_text") and h.get("kreuz_geprueft") == KREUZ_VERSION) or versucht >= limit:
            continue
        if h.get("ausschnitt_status") == "nicht_erreichbar" and h.get("ausschnitt_versuche", 0) >= 2:
            continue
        url = h.get("url") or ""
        if url not in pages:
            versucht += 1
            target, blocks, body = None, None, None
            try:
                target = resolve_google_news(url, s)
                if target:
                    r = s.get(target, timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
                    if r.status_code == 200 and "html" in r.headers.get("Content-Type", "html"):
                        r.encoding = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else r.apparent_encoding
                        blocks = texts(r.text)
                        body = haupttext(r.text)
                        roh[url] = r.text
            except requests.RequestException:
                pass
            pages[url] = (target, blocks)
            koerper[url] = body
            time.sleep(pause)
        target, blocks = pages[url]
        if target and target != url:
            h["artikel_url"] = target[:600]
        if blocks is None:
            h["ausschnitt_status"] = "nicht_erreichbar"
            h["ausschnitt_versuche"] = h.get("ausschnitt_versuche", 0) + 1
            continue
        terms = p.get("suchbegriffe", []) + [p["name"]]
        sn = snippet(blocks, terms, zeichen)
        h.pop("ausschnitt_versuche", None)
        if sn:
            h.update(ausschnitt=sn["text"], ausschnitt_name=[sn["name_von"], sn["name_bis"]], ausschnitt_status="ok",
                     eigener_text=eigener_text(blocks, koerper.get(url), terms))
            beobachten(h, koerper.get(url), terms)
            gefunden += 1
        else:
            h["ausschnitt_status"] = "nicht_im_text"
            beleg_beobachten(h, roh.get(url), blocks, muster, terms)
    return {"versucht": versucht, "gefunden": gefunden, "seiten": pages, "koerper": koerper}
