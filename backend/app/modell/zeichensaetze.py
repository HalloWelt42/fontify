"""Zeichensätze zum Zuschneiden ganzer Schriften und Zeichengruppen zum Mischen."""

from __future__ import annotations

import unicodedata

SATZZEICHEN = "\u00a0\u00ad§©«»°·\u2013\u2014\u2018\u2019\u201a\u201c\u201d\u201e\u2020\u2022\u2026\u2030\u2039\u203a\u20ac\u2122\u2212"
ASCII = "".join(map(chr, range(0x20, 0x7F)))


def _bereich(*paare: tuple[int, int]) -> str:
    return "".join(chr(c) for von, bis in paare for c in range(von, bis + 1))


# Kennung zu Name und Zeichen; "alle" lässt die Schrift ganz
ZEICHENSAETZE: dict[str, tuple[str, str]] = {
    "deutsch": ("Deutsch", ASCII + "ÄÖÜäöüßẞ" + SATZZEICHEN),
    "englisch": ("Englisch", ASCII + SATZZEICHEN),
    "europa": ("Europa", ASCII + _bereich((0xA0, 0x17F), (0x218, 0x21B), (0x1E80, 0x1E85), (0x1E9E, 0x1E9E), (0x1EF2, 0x1EF3)) + SATZZEICHEN),
    "griechisch": ("Griechisch", _bereich((0x370, 0x3FF), (0x1F00, 0x1FFF))),
    "kyrillisch": ("Kyrillisch", _bereich((0x400, 0x52F))),
}
ALLE = "alle"

LATEIN = _bereich((0x41, 0x24F), (0x1E00, 0x1EFF))
FEHLENDE = "fehlende"


def _art(*arten: str) -> str:
    return "".join(c for c in LATEIN if unicodedata.category(c) in arten and "MODIFIER" not in unicodedata.name(c, ""))


# Was ein Teil zu einer gemischten Schrift beiträgt; "fehlende" ist alles, was der Grundschrift fehlt
GRUPPEN: dict[str, tuple[str, str]] = {
    "ziffern": ("Ziffern", "0123456789"),
    "gross": ("Großbuchstaben", _art("Lu")),
    "klein": ("Kleinbuchstaben", _art("Ll")),
    "umlaute": ("Umlaute", "ÄÖÜäöüßẞ"),
    "satzzeichen": ("Satzzeichen", "".join(c for c in ASCII + SATZZEICHEN if unicodedata.category(c)[0] in "PS")),
    "griechisch": ("Griechisch", ZEICHENSAETZE["griechisch"][1]),
    "kyrillisch": ("Kyrillisch", ZEICHENSAETZE["kyrillisch"][1]),
    FEHLENDE: ("Fehlende", ""),
}
