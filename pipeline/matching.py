"""Zuordnung von Treffern (Schlagzeilen, Anzeigentexte) zu Kandidierenden (Spec Abschnitt 6.2)."""
from __future__ import annotations

import re
import unicodedata

_TYPO = {
    "’": "'", "‘": "'", "‚": "'", "“": '"', "”": '"', "„": '"',
    "«": '"', "»": '"', "‹": "'", "›": "'", "–": "-", "—": "-",
    " ": " ", " ": " ",
}
_UMLAUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "é": "e", "è": "e", "à": "a"})


def normalize(text: str | None) -> str:
    t = unicodedata.normalize("NFC", text or "").lower()
    for k, v in _TYPO.items():
        t = t.replace(k, v)
    return re.sub(r"\s+", " ", t).strip()


def variants(text: str | None) -> set[str]:
    """Originalschreibweise plus ae/oe/ue-Variante."""
    n = normalize(text)
    return {n, n.translate(_UMLAUT)}


def contains(text_variants: set[str], term: str) -> bool:
    """Ganzes Wort bzw. ganze Wortfolge, kein Teilstring-Treffer."""
    for tv in variants(term):
        if not tv:
            continue
        pattern = r"(?<!\w)" + re.escape(tv) + r"(?!\w)"
        if any(re.search(pattern, x) for x in text_variants):
            return True
    return False


def matches_person(text: str, person: dict, global_context: list[str]) -> bool:
    tv = variants(text)
    if not any(contains(tv, s) for s in person.get("suchbegriffe", [])):
        return False
    if any(contains(tv, a) for a in person.get("ausschlussbegriffe", []) or []):
        return False
    if person.get("kontext_pflicht"):
        context = list(person.get("kontextbegriffe", []) or []) + list(global_context)
        if not any(contains(tv, c) for c in context):
            return False
    return True


def assign(text: str, persons: list[dict], global_context: list[str]) -> list[str]:
    """IDs aller Personen, denen der Text zugeordnet wird (Mehrfachzuordnung erlaubt)."""
    return [p["id"] for p in persons if matches_person(text, p, global_context)]


def normalize_title(title: str) -> str:
    """Für Deduplizierung: ohne Mediensuffix (« - NZZ»), ohne Satzzeichen."""
    t = normalize(title)
    t = re.sub(r"\s[-|]\s[^-|]{1,40}$", "", t)
    return re.sub(r"[^\w ]", "", t).strip()
