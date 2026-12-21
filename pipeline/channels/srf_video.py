"""SRF-Videos (srf.ch/play): zählen nur mit Beleg in den Untertiteln.

Google News findet SRF-Play-Videos über die Phrasensuche, ohne dass auf der Seite ein Text mit dem Namen steht
(Spec 5.2). Für diese Treffer holen wir die Untertitel über den SRG Integration Layer
(mediaComposition → subtitleList → VTT/TTML) und suchen den Namen darin unscharf, weil Live-Untertitel Namen
oft verschreiben («Silberschmid», «Silber Schmidt»). Gespeichert werden nur die Zeitstelle und ein kurzer
Ausschnitt rund um die Nennung, nie die ganzen Untertitel.

Felder an einer Schlagzeile:
  video_urn       urn:srf:video:…
  untertitel      gefunden | nicht_gefunden | keine | nicht_erreichbar
  zeitstelle      Sekunden ab Videobeginn (bei «gefunden»)
  zaehlt          False, wenn der Treffer nicht in die Zahl eingeht (sonst fehlt das Feld)
  nicht_gezaehlt  Grund: nicht_in_untertiteln | keine_untertitel | untertitel_nicht_erreichbar | dublette
"""
from __future__ import annotations

import re
import time
import unicodedata
from difflib import SequenceMatcher
from html import unescape
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

import requests

IL = "https://il.srgssr.ch/integrationlayer/2.0/mediaComposition/byUrn/{urn}.json"
UA = "Mozilla/5.0 (compatible; ZH-Wahlradar/1.0; +https://github.com/politanch/zh-wahlradar)"
URN_RE = re.compile(r"urn:srf:video:[0-9a-f-]{8,}", re.IGNORECASE)
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
MAX_VERSUCHE = 3  # Integration Layer nicht erreichbar: so oft in späteren Läufen erneut versuchen


# --- Erkennung ---------------------------------------------------------------------------------------------------

def video_urn(h: dict) -> str | None:
    """URN eines SRF-Play-Videos aus der aufgelösten Artikel-URL, sonst None (Textbeiträge bleiben unberührt)."""
    for u in (h.get("artikel_url"), h.get("url")):
        if not u:
            continue
        parts = urlsplit(u)
        host = parts.netloc.lower()
        if not (host.endswith("srf.ch") and (parts.path.startswith("/play/tv") or host.startswith("play."))):
            continue
        for v in parse_qs(parts.query).get("urn", []):
            m = URN_RE.search(unquote(v))
            if m:
                return m.group(0).lower()
        m = URN_RE.search(unquote(u))
        if m:
            return m.group(0).lower()
        # Google News löst manche Videos auf «/play/tv/-/video/apigee?id=<uuid>» auf, ohne urn-Parameter
        for v in parse_qs(parts.query).get("id", []):
            if UUID_RE.match(v.strip()):
                return f"urn:srf:video:{v.strip().lower()}"
    return None


# --- Untertitel laden und lesen -------------------------------------------------------------------------------------

def _ts(s: str) -> float:
    """«01:02:03.450», «02:03.450», «00:00:01:12» (TTML-Frames) oder «123.4s» in Sekunden."""
    s = s.strip()
    if s.endswith("s") and not s.endswith("ms"):
        return float(s[:-1])
    if s.endswith("ms"):
        return float(s[:-2]) / 1000
    parts = s.replace(",", ".").split(":")
    if len(parts) == 4:  # hh:mm:ss:frames
        parts = parts[:3]
    sec = 0.0
    for p in parts:
        sec = sec * 60 + float(p)
    return sec


_TAG = re.compile(r"<[^>]+>")


def parse_vtt(text: str) -> list[tuple[float, str]]:
    cues, start, buf = [], None, []
    for line in text.splitlines() + [""]:
        if "-->" in line:
            start, buf = _ts(line.split("-->")[0]), []
        elif not line.strip():
            if start is not None and buf:
                cues.append((start, unescape(_TAG.sub("", " ".join(buf))).strip()))
            start, buf = None, []
        elif start is not None:
            buf.append(line.strip())
    return cues


def parse_ttml(text: str) -> list[tuple[float, str]]:
    cues = []
    for m in re.finditer(r"<(?:\w+:)?p\b([^>]*)>(.*?)</(?:\w+:)?p>", text, re.S):
        b = re.search(r'begin="([^"]+)"', m.group(1))
        if not b:
            continue
        body = re.sub(r"<(?:\w+:)?br\s*/?>", " ", m.group(2))
        cues.append((_ts(b.group(1)), unescape(_TAG.sub("", body)).strip()))
    return cues


def _hauptkapitel(mc: dict) -> dict | None:
    chapters = mc.get("chapterList") or []
    return next((c for c in chapters if c.get("urn") == mc.get("chapterUrn")), chapters[0] if chapters else None)


def _untertitel_url(ch: dict) -> tuple[str, str] | None:
    subs = ch.get("subtitleList") or []
    if not subs:
        return None
    def rang(s):
        return (s.get("format") != "VTT", not (s.get("locale") or "").lower().startswith(("de", "gsw")), s.get("type") == "SDH")
    s = sorted(subs, key=rang)[0]
    return s.get("url"), (s.get("format") or "VTT").upper()


def laden(urn: str, session: requests.Session, pause: float = 0.5) -> dict:
    """Untertitel eines Videos: {"status": ok|keine|nicht_erreichbar, "cues": [...], "dauer": s, "fehler": str}."""
    try:
        r = session.get(IL.format(urn=urn), timeout=30)
    except requests.RequestException as e:
        return {"status": "nicht_erreichbar", "fehler": type(e).__name__}
    if r.status_code == 404:
        return {"status": "keine", "fehler": "Video nicht (mehr) verfügbar"}
    if r.status_code != 200:
        return {"status": "nicht_erreichbar", "fehler": f"HTTP {r.status_code}"}
    try:
        mc = r.json()
        ch = _hauptkapitel(mc)
    except ValueError:
        return {"status": "nicht_erreichbar", "fehler": "keine gültige Antwort"}
    # Ausschnitt aus einer längeren Sendung: nur dessen Teil der Untertitel, Zeit ab Beginn des Ausschnitts
    seg = next((x for x in (ch or {}).get("segmentList") or [] if mc.get("segmentUrn") and x.get("urn") == mc.get("segmentUrn")), None)
    von, bis = ((seg.get("markIn") or 0) / 1000, (seg.get("markOut") or 0) / 1000) if seg else (0.0, 0.0)
    sub = _untertitel_url(ch or {})
    if (not sub or not sub[0]) and (ch or {}).get("fullLengthUrn") and ch.get("fullLengthUrn") != ch.get("urn"):
        # Ausschnitt ohne eigene Untertitel: die der ganzen Sendung nehmen, nur der Bereich des Ausschnitts
        try:
            time.sleep(pause)
            rf = session.get(IL.format(urn=ch["fullLengthUrn"]), timeout=30)
            full = _hauptkapitel(rf.json()) if rf.status_code == 200 else None
        except (requests.RequestException, ValueError):
            full = None
        if full and _untertitel_url(full):
            sub = _untertitel_url(full)
            von = (ch.get("fullLengthMarkIn") or 0) / 1000
            bis = (ch.get("fullLengthMarkOut") or 0) / 1000 or (von + (ch.get("duration") or 0) / 1000)
            seg = seg or {"_teil": True}
    if not sub or not sub[0]:
        return {"status": "keine", "fehler": "keine Untertitel"}
    url, fmt = sub
    try:
        time.sleep(pause)
        r = session.get(url, timeout=60)
        if r.status_code != 200:
            return {"status": "nicht_erreichbar", "fehler": f"Untertitel HTTP {r.status_code}"}
        r.encoding = "utf-8"
        text = r.text
        if text.lstrip().startswith("#EXTM3U"):  # HLS: Untertitel in Segmenten
            teile = [urljoin(url, z.strip()) for z in text.splitlines() if z.strip() and not z.startswith("#")]
            text = ""
            for t in teile[:3000]:
                rr = session.get(t, timeout=30)
                rr.encoding = "utf-8"
                text += "\n" + rr.text + "\n"
    except requests.RequestException as e:
        return {"status": "nicht_erreichbar", "fehler": type(e).__name__}
    cues = parse_ttml(text) if fmt == "TTML" or text.lstrip().startswith("<") else parse_vtt(text)
    # Segmentierte VTT wiederholen Cues an den Grenzen
    cues = sorted(dict.fromkeys(cues))
    if seg and bis > von:
        cues = [(t - von, x) for t, x in cues if von - 1 <= t < bis]
    if not cues:
        return {"status": "keine", "fehler": "Untertitel leer"}
    return {"status": "ok", "cues": cues, "dauer": (ch or {}).get("duration")}


# --- Unscharfe Namenssuche -----------------------------------------------------------------------------------------

def _fold(s: str) -> str:
    s = s.lower().replace("ß", "ss")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return s


def _tokens(text: str) -> list[tuple[str, int, int]]:
    return [(_fold(m.group(0)), m.start(), m.end()) for m in re.finditer(r"\w+", text)]


def suchen(cues: list[tuple[float, str]], person: dict, cfg: dict | None = None) -> dict | None:
    """Erste Nennung der Person in den Untertiteln, unscharf. Liefert Zeitstelle, Ausschnitt und Trefferwort."""
    cfg = cfg or {}
    schwelle = float(cfg.get("aehnlichkeit", 0.85))
    nachname_min = int(cfg.get("nachname_allein_min_zeichen", 9))
    zeichen = int(cfg.get("zeichen", 240))
    # Fliesstext aus allen Cues, mit Startzeit pro Zeichenposition (Namen stehen oft über zwei Cues verteilt)
    text, starts = "", []
    for t, s in cues:
        if not s:
            continue
        if text:
            text += " "
        starts.append((len(text), t))
        text += " ".join(s.split())
    toks = _tokens(text)
    if not toks:
        return None

    ziele: list[tuple[str, int, float]] = []  # (gefaltete Wortfolge ohne Leerzeichen, Anzahl Wörter, Schwelle)
    for term in dict.fromkeys(person.get("suchbegriffe", []) + [person["name"]]):
        w = [t for t, _, _ in _tokens(term)]
        if w:
            ziele.append(("".join(w), len(w), schwelle))
    nn = [t for t, _, _ in _tokens(person["name"])][1:]
    if nn and not person.get("kontext_pflicht") and len("".join(nn)) >= nachname_min:
        ziele.append(("".join(nn), len(nn), max(schwelle, float(cfg.get("aehnlichkeit_nachname", 0.95)))))

    best = None
    for i in range(len(toks)):
        for ziel, n, sw in ziele:
            for w in range(max(1, n - 1), n + 2):
                if i + w > len(toks):
                    break
                cand = "".join(t for t, _, _ in toks[i:i + w])
                if abs(len(cand) - len(ziel)) > max(2, len(ziel) // 5) or cand[0] != ziel[0]:
                    continue
                r = SequenceMatcher(None, cand, ziel).ratio()
                if r >= sw and (best is None or i < best[0] or (i == best[0] and r > best[3])):
                    best = (i, w, ziel, r)
        if best and best[0] < i:
            break
    if not best:
        return None
    i, w, _, ratio = best
    a, b = toks[i][1], toks[i + w - 1][2]
    zeit = max(t for pos, t in starts if pos <= a) if any(pos <= a for pos, _ in starts) else 0.0
    rest = max(0, zeichen - (b - a))
    x = max(0, a - rest * 2 // 5)
    y = min(len(text), b + rest - (a - x))
    if x > 0:
        sp = text.find(" ", x, a)
        x = sp + 1 if sp != -1 else x
    if y < len(text):
        sp = text.rfind(" ", b, y)
        y = sp if sp != -1 else y
    pre, post = ("… " if x > 0 else ""), (" …" if y < len(text) else "")
    start = len(pre) + a - x
    return {"zeit": int(zeit), "text": pre + text[x:y] + post, "name_von": start, "name_bis": start + b - a,
            "wort": text[a:b], "aehnlichkeit": round(ratio, 2)}


# --- Anwenden auf die Snapshots ------------------------------------------------------------------------------------

def zaehle(nw: dict | None) -> None:
    """artikel = gefundene Treffer minus nicht gezählte. Die Bruttozahl bleibt als «treffer» erhalten."""
    if not nw:
        return
    brutto = nw.get("treffer", nw.get("artikel") or 0)
    raus = sum(1 for h in nw.get("schlagzeilen", []) if h.get("zaehlt") is False)
    if raus or "treffer" in nw:
        nw["treffer"] = max(brutto, len(nw.get("schlagzeilen", [])))
        nw["artikel"] = max(0, nw["treffer"] - raus)


def _beleg_ohne_untertitel(h: dict) -> bool:
    """Name steht im Titel/Anriss oder im Seitentext (Sendungsbeschreibung): das ist schon ein Beleg."""
    return h.get("grund") in ("name_im_titel", "name_im_anriss") or (h.get("ausschnitt_status") == "ok" and h.get("ausschnitt_quelle") != "untertitel")


def pruefen(snapshots: dict, persons: dict, cfg: dict, session: requests.Session | None = None, laden_fn=None) -> dict:
    """Alle SRF-Video-Treffer in allen Snapshots prüfen (neue und noch offene), Dubletten markieren, Zahlen neu setzen.

    persons: id → Person. Liefert eine kleine Statistik für das Lauf-Log.
    """
    if not cfg.get("enabled", True):
        return {"videos": 0}
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", UA)
    pause = float(cfg.get("pause_sekunden", 0.5))
    lade = laden_fn or (lambda urn: laden(urn, s, pause))
    cache: dict[str, dict] = {}
    st = {"videos": 0, "abgerufen": 0, "gefunden": 0, "nicht_gefunden": 0, "keine": 0, "nicht_erreichbar": 0, "dubletten": 0}
    gesehen: dict[tuple[str, str], tuple[str, str]] = {}  # (person, urn) → (Tag, Titel) der ersten Nennung
    for k in sorted(snapshots):
        for pid, row in (snapshots[k].get("werte") or {}).items():
            nw = (row or {}).get("news")
            if not nw:
                continue
            p = persons.get(pid)
            geaendert = False
            for h in nw.get("schlagzeilen", []):
                urn = video_urn(h)
                if not urn:
                    continue
                st["videos"] += 1
                geaendert = True
                h["video_urn"] = urn
                offen = h.get("untertitel") in (None, "nicht_erreichbar") and h.get("untertitel_versuche", 0) < MAX_VERSUCHE
                if offen and p:
                    if urn not in cache:
                        cache[urn] = lade(urn)
                        st["abgerufen"] += 1
                    res = cache[urn]
                    if res["status"] == "ok":
                        h.pop("untertitel_versuche", None)
                        treffer = suchen(res["cues"], p, cfg)
                        if treffer:
                            h.update(untertitel="gefunden", zeitstelle=treffer["zeit"], ausschnitt=treffer["text"][:320],
                                     ausschnitt_name=[treffer["name_von"], treffer["name_bis"]], ausschnitt_status="ok",
                                     ausschnitt_quelle="untertitel")
                        else:
                            h["untertitel"] = "nicht_gefunden"
                    elif res["status"] == "keine":
                        h["untertitel"] = "keine"
                    else:
                        h["untertitel"] = "nicht_erreichbar"
                        h["untertitel_versuche"] = h.get("untertitel_versuche", 0) + 1
                u = h.get("untertitel")
                if u:
                    st[u] = st.get(u, 0) + (1 if offen else 0)
                # Zählt: Nennung in den Untertiteln, oder der Name steht schon in Titel/Anriss/Sendungstext
                if u == "gefunden" or _beleg_ohne_untertitel(h):
                    h.pop("zaehlt", None)
                    h.pop("nicht_gezaehlt", None)
                else:
                    h["zaehlt"] = False
                    h["nicht_gezaehlt"] = {"nicht_gefunden": "nicht_in_untertiteln", "keine": "keine_untertitel"}.get(u, "untertitel_nicht_erreichbar")
                erst = gesehen.get((pid, urn))
                if erst and erst != (k, h["titel"]):
                    h["zaehlt"] = False
                    h["nicht_gezaehlt"] = "dublette"
                    st["dubletten"] += 1
                elif h.get("zaehlt") is not False:
                    gesehen[(pid, urn)] = (k, h["titel"])
            if geaendert:
                zaehle(nw)
    return st
