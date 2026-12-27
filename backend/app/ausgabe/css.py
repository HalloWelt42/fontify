"""Schreibt die CSS-Regeln, mit denen eine Seite eine Schrift einbindet."""

from __future__ import annotations

from collections.abc import Iterable

from app.modell.schrift import Achse, Familie, Schnitt
from app.sammlung.messung import bereiche

from .aufteilung import GANZ, Teil


def zahl(wert: float) -> str:
    return f"{wert:g}"


def zeichenbereich(zeichen: Iterable[int]) -> str:
    return ", ".join(f"U+{von:X}" if von == bis else f"U+{von:X}-{bis:X}" for von, bis in bereiche(zeichen))


def kette(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _achse(familie: Familie, name: str) -> Achse | None:
    return next((a for a in familie.achsen if a.name == name), None)


def regel(familie: Familie, schnitt: Schnitt, teil: Teil, adresse: str) -> str:
    staerke, breite = _achse(familie, "wght"), _achse(familie, "wdth")
    zeilen = [f"font-family: {kette(familie.name)}", f"font-style: {schnitt.stil}",
              f"font-weight: {f'{zahl(staerke.von)} {zahl(staerke.bis)}' if staerke else schnitt.staerke}"]
    if breite:
        zeilen.append(f"font-stretch: {zahl(breite.von)}% {zahl(breite.bis)}%")
    zeilen += ["font-display: swap", f'src: url({kette(adresse)}) format("woff2")']
    if teil.name != GANZ:
        zeilen.append(f"unicode-range: {zeichenbereich(teil.zeichen)}")
    return "@font-face {\n" + "".join(f"  {z};\n" for z in zeilen) + "}\n"


def kopf(familie: Familie, lizenz: str) -> str:
    angaben = [familie.name, familie.gestalter, lizenz]
    return "/* " + ", ".join(a for a in angaben if a).replace("*/", "") + " */\n"
