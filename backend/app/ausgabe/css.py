"""Schreibt die CSS-Regeln, mit denen eine Seite eine Schrift einbindet."""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.modell.schrift import Familie, Rolle, Schnitt
from app.sammlung.messung import bereiche

from .aufteilung import GANZ, Teil
from .zuschnitt import achse


def zahl(wert: float) -> str:
    return f"{wert:g}"


def zeichenbereich(zeichen: Iterable[int]) -> str:
    return ", ".join(f"U+{von:X}" if von == bis else f"U+{von:X}-{bis:X}" for von, bis in bereiche(zeichen))


def kette(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def staerke_von(familie: Familie, schnitt: Schnitt) -> str:
    a = achse(familie, "wght")
    return f"{zahl(a.von)} {zahl(a.bis)}" if a else str(schnitt.staerke)


def regel(familie: Familie, schnitt: Schnitt, teil: Teil, adresse: str, staerke: str = "") -> str:
    """`staerke`: nur dieser Ausschnitt; leer heißt alles, was die Datei kann."""
    breite = achse(familie, "wdth")
    zeilen = [f"font-family: {kette(familie.name)}", f"font-style: {schnitt.stil}",
              f"font-weight: {staerke or staerke_von(familie, schnitt)}"]
    if breite:
        zeilen.append(f"font-stretch: {zahl(breite.von)}% {zahl(breite.bis)}%")
    zeilen += ["font-display: swap", f'src: url({kette(adresse)}) format("woff2")']
    if teil.name != GANZ:
        zeilen.append(f"unicode-range: {zeichenbereich(teil.zeichen)}")
    return "@font-face {\n" + "".join(f"  {z};\n" for z in zeilen) + "}\n"


def kopf(familie: Familie, lizenz: str) -> str:
    angaben = [familie.name, familie.gestalter, lizenz]
    return "/* " + ", ".join(a for a in angaben if a).replace("*/", "") + " */\n"


def kennwort(name: str) -> str:
    """Aus einem Rollennamen ein Bezeichner für CSS: Überschrift wird zu ueberschrift."""
    text = name.casefold()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "rolle"


def rollen(rollen_: Iterable[tuple[Rolle, Familie]]) -> str:
    """Je Rolle zwei Marken für das eigene CSS: Schrift und Stärke."""
    zeilen = []
    for r, f in rollen_:
        k = kennwort(r.name)
        zeilen += [f"  --schrift-{k}: {kette(f.name)};", f"  --staerke-{k}: {r.staerke};"]
    return ":root {\n" + "\n".join(zeilen) + "\n}\n" if zeilen else ""
