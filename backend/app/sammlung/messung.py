"""Misst eine Schriftdatei: Name, Achsen, belegte Zeichen, Breite. Öffnet nur die Tabellen, die nötig sind."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from fontTools.ttLib import TTFont

from app.modell.schrift import Achse, Messung

BREITENPROBE = "abdehnou"
NAME_URHEBER, NAME_FAMILIE, NAME_TYPOGRAFISCH = 0, 1, 16
KURSIV = 2                                   # Bit in head.macStyle
LEERPROBE = 500                              # so viele Zeichen reichen, um eine leere Schrift zu erkennen


def bereiche(zeichen: Iterable[int]) -> list[tuple[int, int]]:
    ergebnis: list[tuple[int, int]] = []
    for c in sorted(zeichen):
        if ergebnis and ergebnis[-1][1] == c - 1:
            ergebnis[-1] = (ergebnis[-1][0], c)
        else:
            ergebnis.append((c, c))
    return ergebnis


def messen(datei: Path) -> Messung:
    with TTFont(datei, lazy=True) as schrift:
        belegt = schrift.getBestCmap() or {}
        breiten = schrift["hmtx"]
        # haben die Zeichen alle keine Breite, zeigt die Schrift nichts (Platzhalter): sie gilt als leer
        if not any(breiten[g][0] for g in list(dict.fromkeys(belegt.values()))[:LEERPROBE]):
            belegt = {}
        namen = schrift["name"]
        achsen = schrift["fvar"].axes if "fvar" in schrift else []
        return Messung(
            name=namen.getDebugName(NAME_TYPOGRAFISCH) or namen.getDebugName(NAME_FAMILIE) or "",
            urheber=namen.getDebugName(NAME_URHEBER) or "",
            staerke=int(schrift["OS/2"].usWeightClass), kursiv=bool(schrift["head"].macStyle & KURSIV),
            achsen=[Achse(name=a.axisTag, von=a.minValue, bis=a.maxValue) for a in achsen],
            bereiche=bereiche(belegt), breite=_breite(schrift, belegt))


def _breite(schrift: TTFont, belegt: dict[int, str]) -> float | None:
    glyphen = [belegt.get(ord(b)) for b in BREITENPROBE]
    if None in glyphen or "glyf" not in schrift or ord("x") not in belegt:
        return None
    hoehe = getattr(schrift["glyf"][belegt[ord("x")]], "yMax", 0)
    if hoehe <= 0:
        return None
    return round(sum(schrift["hmtx"][g][0] for g in glyphen) / len(glyphen) / hoehe, 3)
