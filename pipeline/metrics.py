"""Normalisierung, gleitende Summen und Anteile."""
from __future__ import annotations

Series = list  # list[float | None]


def rolling_sum(values: Series, window: int = 7, max_missing: int = 3) -> Series:
    """Gleitende Summe. Tage vor Beginn der Reihe zählen als fehlend."""
    out = []
    for i in range(len(values)):
        win = values[max(0, i - window + 1): i + 1]
        missing = (window - len(win)) + sum(v is None for v in win)
        out.append(None if missing > max_missing else float(sum(v for v in win if v is not None)))
    return out


def shares(x_by_person: dict[str, Series], active: list[str]) -> dict[str, Series]:
    """Share of Attention in Prozent. Summe 0 oder fehlender Wert → null für alle."""
    ids = list(x_by_person)
    n = len(next(iter(x_by_person.values()), []))
    out = {pid: [None] * n for pid in ids}
    for t in range(n):
        vals = {pid: x_by_person[pid][t] for pid in active if pid in x_by_person}
        if not vals or any(v is None for v in vals.values()):
            continue
        total = sum(vals.values())
        if total <= 0:
            continue
        for pid, v in vals.items():
            out[pid][t] = 100.0 * v / total
    return out


def round_series(s: Series, digits: int = 2) -> Series:
    return [None if v is None else round(v, digits) for v in s]
