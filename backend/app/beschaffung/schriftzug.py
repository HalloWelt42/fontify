"""Zeichnet einen kurzen Text mit einer Schriftdatei als Umriss. So ist eine angelieferte Schrift zu sehen, bevor sie im Katalog
steht und eine Adresse hat."""

from __future__ import annotations

from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from pydantic import BaseModel

HOEHE = 100                                  # Einheiten des Bildes je Geviert


class Schriftzug(BaseModel):
    pfad: str
    breite: float
    hoehe: float


def zeichnen(datei: Path, text: str) -> Schriftzug:
    """Zeichen, die der Schrift fehlen, bleiben weg."""
    with TTFont(datei, lazy=True) as schrift:
        belegt, glyphen, kopf = schrift.getBestCmap(), schrift.getGlyphSet(), schrift["hhea"]
        mass = HOEHE / schrift["head"].unitsPerEm
        oben, unten = kopf.ascent * mass, -kopf.descent * mass
        stift, x = SVGPathPen(glyphen, ntos=lambda z: f"{z:.1f}".rstrip("0").rstrip(".")), 0.0
        for name in (belegt[ord(c)] for c in text if ord(c) in belegt):
            glyphen[name].draw(TransformPen(stift, (mass, 0, 0, -mass, x, oben)))
            x += glyphen[name].width * mass
        return Schriftzug(pfad=stift.getCommands(), breite=round(x, 1), hoehe=round(oben + unten, 1))
