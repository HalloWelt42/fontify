"""Welche Sprachen eine Schrift schreiben kann: Zeichenbedarf je Sprache aus den Sprachdaten der Sammlung, deutsche
Namen aus den Sprachtabellen von Babel."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from babel import Locale

from app.modell.schrift import Sprache

from . import angaben

ORDNER = Path("lang/Lib/gflanguages/data")
KEINE_BUCHSTABEN = set("{} \u25cc")          # Klammern um Buchstabenpaare und der Punktkreis als Träger
DEUTSCH = Locale("de")


@dataclass(frozen=True)
class Bedarf:
    sprache: Sprache
    zeichen: frozenset[int]


def systemnamen(sammlung: Path) -> dict[str, tuple[str, str]]:
    """ISO-Kürzel eines Schriftsystems zu deutschem und englischem Namen."""
    ergebnis = {}
    for datei in sorted((sammlung / ORDNER / "scripts").glob("*.textproto")):
        a = angaben.lesen(datei.read_text(encoding="utf-8"))
        kuerzel, name = angaben.text(a, "id"), angaben.text(a, "name")
        ergebnis[kuerzel] = (DEUTSCH.scripts.get(kuerzel, name), name)
    return ergebnis


def laden(sammlung: Path) -> list[Bedarf]:
    ergebnis = []
    for datei in sorted((sammlung / ORDNER / "languages").glob("*.textproto")):
        a = angaben.lesen(datei.read_text(encoding="utf-8"))
        muster = angaben.bloecke(a, "exemplar_chars")
        zeichen = frozenset(ord(c) for m in muster for c in angaben.text(m, "base") if c not in KEINE_BUCHSTABEN)
        if not zeichen:
            continue
        code, name = angaben.text(a, "language"), angaben.text(a, "name")
        ergebnis.append(Bedarf(Sprache(
            kennung=angaben.text(a, "id"), code=code, system=angaben.text(a, "script"),
            name_de=DEUTSCH.languages.get(code, name), name_en=name, eigenname=angaben.text(a, "autonym"),
            sprecher=int(angaben.zahl(a, "population"))), zeichen))
    return ergebnis


def moegliche(bedarf: list[Bedarf], zeichen: set[int]) -> list[str]:
    return [b.sprache.kennung for b in bedarf if b.zeichen <= zeichen]
