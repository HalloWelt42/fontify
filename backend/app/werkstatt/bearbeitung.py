"""Wendet eine Bearbeitung an und bringt jedes Symbol auf dasselbe Raster von 24 mal 24."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import pathops
from fontTools.misc.transform import Identity
from fontTools.pens.svgPathPen import SVGPathPen

from app.modell.symbol import ORIGINAL, RASTER, TEXTFARBE, Bearbeitung

from .umriss import FEIN, LEER, Ebene, SvgFehler, umreissen, verknuepfen

DUENNSTE = 0.1


@dataclass
class Fertig:
    """Ein Symbol nach der Bearbeitung, im Raster, die Y-Achse zeigt nach unten."""
    ebenen: list[Ebene]
    linie: float                             # Linienbreite des Originals im Raster; 0: das Symbol besteht aus Flächen
    bunt: bool                               # das Original bringt eigene Farben mit
    verlauf: bool

    def svg(self, farbe: str = "currentColor") -> str:
        teile = "".join(
            f'<path fill="{e.farbe or farbe}"' + (f' opacity="{e.deckkraft:.3g}"' if e.deckkraft < 1 else "") + f' d="{_d(e.pfad)}"/>'
            for e in self.ebenen)
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {RASTER} {RASTER}">{teile}</svg>'


def _d(pfad: pathops.Path) -> str:
    stift = SVGPathPen(None, ntos=lambda z: f"{z:.3f}".rstrip("0").rstrip("."))
    pfad.draw(stift)
    return stift.getCommands()


def bearbeiten(svg: str, b: Bearbeitung) -> Fertig:
    u = umreissen(svg)
    links, oben, breite, hoehe = u.kasten
    mass = RASTER / max(breite, hoehe)
    linie, bunt = u.linie * mass, u.bunt
    if linie and b.linie is not None:
        u = umreissen(svg, max(DUENNSTE, b.linie) / linie)
    t = Identity.translate(RASTER / 2, RASTER / 2)
    if b.gespiegelt:
        t = t.scale(-1, 1)
    t = t.rotate(math.radians(b.drehung)).scale(mass * b.groesse / RASTER).translate(-links - breite / 2, -oben - hoehe / 2)
    ebenen = [replace(e, pfad=e.pfad.transform(*t)) for e in u.ebenen]
    if not linie and b.linie and not bunt:
        ebenen = _dicker(ebenen, b.linie)
    if b.mittig:
        ebenen = _mittig(ebenen)
    if b.farbe != ORIGINAL:
        ebenen = [replace(e, farbe=None if b.farbe == TEXTFARBE else b.farbe) for e in ebenen]
    return Fertig(ebenen, linie, bunt, u.verlauf)


def _dicker(ebenen: list[Ebene], um: float) -> list[Ebene]:
    """Flächen haben keine Linie. Ihr Rand wandert nach außen oder nach innen."""
    wie = pathops.PathOp.UNION if um > 0 else pathops.PathOp.DIFFERENCE
    ergebnis = []
    for e in ebenen:
        rand = e.pfad.transform(FEIN, 0, 0, FEIN, 0, 0)
        rand.stroke(abs(um) * FEIN, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
        rand.convertConicsToQuads()
        ergebnis.append(replace(e, pfad=verknuepfen(e.pfad, rand.transform(1 / FEIN, 0, 0, 1 / FEIN, 0, 0), wie)))
    ergebnis = [e for e in ergebnis if e.pfad.bounds != LEER]
    if not ergebnis:
        raise SvgFehler("So dünn bleibt von diesem Symbol nichts übrig.")
    return ergebnis


def _mittig(ebenen: list[Ebene]) -> list[Ebene]:
    kaesten = [e.pfad.bounds for e in ebenen]
    x = (min(k[0] for k in kaesten) + max(k[2] for k in kaesten)) / 2
    y = (min(k[1] for k in kaesten) + max(k[3] for k in kaesten)) / 2
    return [replace(e, pfad=e.pfad.transform(1, 0, 0, 1, RASTER / 2 - x, RASTER / 2 - y)) for e in ebenen]
