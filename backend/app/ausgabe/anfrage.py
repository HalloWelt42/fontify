"""Liest die verbreitete Schreibweise von Schriftadressen: `family=Caveat:wght@400..700&family=Lora:ital,wght@0,400;1,700`,
dazu die ältere `family=Lora:400,700i|Caveat`. So lassen sich bestehende Seiten allein durch den Rechnernamen umstellen."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.modell.schrift import Familie, Schnitt

from .zuschnitt import achse

WORTE = {"regular": 400, "normal": 400, "bold": 700, "b": 700, "italic": 400, "i": 400, "bolditalic": 700, "bi": 700}
ALT = re.compile(r"^(\d{1,4})?([a-z]*)$")


class AnfrageFehler(ValueError):
    pass


@dataclass(frozen=True)
class Stelle:
    """Ein gewünschter Schnitt: Richtung und Stärke von bis."""
    kursiv: bool
    von: float
    bis: float


@dataclass(frozen=True)
class Wunsch:
    name: str
    stellen: tuple[Stelle, ...]


@dataclass(frozen=True)
class Ausgabe:
    """Ein Schnitt und die Stärke, unter der ihn das CSS nennt."""
    schnitt: Schnitt
    staerke: str


def neu(angabe: str) -> Wunsch:
    name, _, rest = angabe.partition(":")
    if not name.strip():
        raise AnfrageFehler("In family fehlt der Name der Schrift.")
    if not rest:
        return Wunsch(name.strip(), (Stelle(False, 400, 400),))
    achsen, _, werte = rest.partition("@")
    namen = achsen.split(",")
    stellen = []
    for tupel in werte.split(";") if werte else [",".join("1" if n == "ital" else "400" for n in namen)]:
        teile = tupel.split(",")
        if len(teile) != len(namen):
            raise AnfrageFehler(f"{name}: Zu {achsen} passen die Werte {tupel} nicht.")
        belegt = dict(zip(namen, teile, strict=True))
        von, bis = _spanne(belegt.get("wght", "400"), name)
        stellen.append(Stelle(belegt.get("ital", "0") == "1", von, bis))
    return Wunsch(name.strip(), tuple(dict.fromkeys(stellen)))


def _spanne(text: str, name: str) -> tuple[float, float]:
    try:
        von, _, bis = text.partition("..")
        a, b = float(von), float(bis or von)
    except ValueError as f:
        raise AnfrageFehler(f"{name}: {text} ist keine Stärke.") from f
    return min(a, b), max(a, b)


def alt(angabe: str) -> list[Wunsch]:
    ergebnis = []
    for teil in filter(None, angabe.split("|")):
        name, _, rest = teil.partition(":")
        stellen = []
        for wert in filter(None, rest.split(":")[0].split(",")):
            m = ALT.match(wert.strip().lower())
            if not m or (m[2] and m[2] not in WORTE):
                raise AnfrageFehler(f"{name}: {wert} ist kein Schnitt.")
            staerke = float(m[1] or WORTE[m[2]])
            stellen.append(Stelle(m[2] in ("i", "italic", "bi", "bolditalic"), staerke, staerke))
        ergebnis.append(Wunsch(name.strip(), tuple(stellen) or (Stelle(False, 400, 400),)))
    return ergebnis


def aufloesen(familie: Familie, stellen: Iterable[Stelle]) -> list[Ausgabe]:
    """Welche Dateien den Wunsch erfüllen. Was es nicht gibt, fehlt; bleibt gar nichts, kommt der Grundschnitt."""
    a, ergebnis = achse(familie, "wght"), []
    for s in stellen:
        passend = [x for x in familie.schnitte if (x.stil == "italic") == s.kursiv]
        if not passend:
            continue
        if a:
            von, bis = max(a.von, min(a.bis, s.von)), max(a.von, min(a.bis, s.bis))
            ergebnis += [Ausgabe(passend[0], f"{von:g}" if s.von == s.bis else f"{von:g} {bis:g}")]
        else:
            genau = [x for x in passend if s.von <= x.staerke <= s.bis] or [min(passend, key=lambda x: abs(x.staerke - s.von))]
            ergebnis += [Ausgabe(x, str(x.staerke)) for x in genau]
    return _einmalig(ergebnis) or [Ausgabe(familie.grundschnitt, f"{a.von:g} {a.bis:g}" if a else str(familie.grundschnitt.staerke))]


def _einmalig(alle: list[Ausgabe]) -> list[Ausgabe]:
    """Je Richtung und Stärke der erste: Bei gleicher Stärke steht das echte Kursiv vorn."""
    return list({(e.schnitt.stil, e.staerke): e for e in reversed(alle)}.values())[::-1]
