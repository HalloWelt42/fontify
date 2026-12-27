"""Teilt eine große Schrift in Stücke, von denen der Browser nur lädt, was eine Seite braucht.

Jedes Zeichen der Schrift landet in genau einem Stück, es geht also keines verloren. Kleine Schriften bleiben ganz."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from fontTools.unicodedata import script

GANZ_BIS = 1200                              # so viele Zeichen darf eine Schrift haben, um ungeteilt zu bleiben
STUECK = 400                                 # Zeichen je Stück bei Schriftsystemen mit Tausenden Zeichen
GANZ = "alles"
LATEIN, WEITERES_LATEIN, SYMBOLE, OSTASIEN = "latn", "latn-erweitert", "symbole", "ostasien"
GRUNDBEREICHE = ((0x20, 0x17F), (0x2000, 0x206F), (0x20AC, 0x20AC), (0x2122, 0x2122), (0x2212, 0x2212))
OSTASIATISCH = {"Hani", "Hang", "Hira", "Kana", "Bopo"}
OSTASIEN_SATZZEICHEN = ((0x3000, 0x33FF), (0xFE30, 0xFE4F), (0xFF00, 0xFFEF))
OHNE_SYSTEM = {"Zyyy", "Zinh", "Zzzz"}


@dataclass(frozen=True)
class Teil:
    name: str
    zeichen: tuple[int, ...]


def _in(c: int, bereiche: Iterable[tuple[int, int]]) -> bool:
    return any(von <= c <= bis for von, bis in bereiche)


def _gruppe(c: int) -> str:
    if _in(c, GRUNDBEREICHE):
        return LATEIN
    system = script(chr(c))
    if system in OSTASIATISCH or _in(c, OSTASIEN_SATZZEICHEN):
        return OSTASIEN
    if system == "Latn" or (system in OHNE_SYSTEM and unicodedata.combining(chr(c))):
        return WEITERES_LATEIN
    return SYMBOLE if system in OHNE_SYSTEM else system.lower()


def teilen(zeichen: Iterable[int]) -> list[Teil]:
    alle = sorted(set(zeichen))
    if len(alle) <= GANZ_BIS:
        return [Teil(GANZ, tuple(alle))]
    gruppen: dict[str, list[int]] = {}
    for c in alle:
        gruppen.setdefault(_gruppe(c), []).append(c)
    teile = []
    for name, inhalt in gruppen.items():
        if len(inhalt) <= GANZ_BIS:
            teile.append(Teil(name, tuple(inhalt)))
        else:
            teile += [Teil(f"{name}-{i // STUECK + 1}", tuple(inhalt[i:i + STUECK])) for i in range(0, len(inhalt), STUECK)]
    return teile
