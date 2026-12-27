"""Baut aus einem Schriftsatz eine Icon-Font (TTF und WOFF2) und das CSS dazu.

Einfarbige Symbole folgen der Textfarbe. Bunte und durchscheinende bekommen zusätzlich Farbebenen (COLR und CPAL); wo ein
Programm die nicht kennt, erscheint der einfarbige Umriss."""

from __future__ import annotations

import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import pathops
from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.otTables import PaintFormat

from app.modell.lizenz import lizenzen
from app.modell.symbol import RASTER, Schriftsatz, Zeichen

from .bearbeitung import Fertig, bearbeiten
from .lizenzpruefung import pruefen
from .umriss import Ebene, verknuepfen

EINHEITEN = 1200                             # je Geviert, also 50 je Rasterpunkt
UNTERLAENGE = 150                            # so weit reichen Symbole unter die Grundlinie, damit sie neben Text mittig sitzen
GENAU = 0.6                                  # größte Abweichung beim Umrechnen der Kurven, in Einheiten
TEXTFARBE = 0xFFFF                           # Nummer der Textfarbe in den Farbebenen
ERSTES = 0xE001


@dataclass
class Bau:
    ttf: bytes
    woff2: bytes
    fertig: dict[str, Fertig]                # je Kennung des Zeichens das bearbeitete Symbol


def bauen(satz: Schriftsatz, fassung: int = 1) -> Bau:
    fertig = {z.id: bearbeiten(z.svg, z.bearbeitung) for z in satz.zeichen}
    glyphen: dict[str, Glyph] = {".notdef": _glyph([])}
    belegung: dict[int, str] = {}
    farben: dict[tuple[float, float, float, float], int] = {}
    ebenen: dict[str, list] = {}
    for z in satz.zeichen:
        name = glyphname(z)
        teile = fertig[z.id].ebenen
        glyphen[name] = _glyph([_grundform(teile).pfad])
        belegung[z.zeichen] = name
        if any(e.farbe or e.deckkraft < 1 for e in teile):
            ebenen[name] = _farbebenen(name, teile, glyphen, farben)
    font = _font(satz, fassung, glyphen, belegung)
    if ebenen:
        font["COLR"] = buildCOLR(ebenen, glyphMap=font.getReverseGlyphMap())
        font["CPAL"] = buildCPAL([list(farben) or [(0, 0, 0, 1)]])
    return Bau(_bytes(font), _bytes(font, "woff2"), fertig)


def glyphname(z: Zeichen) -> str:
    return f"uni{z.zeichen:04X}"


def _grundform(teile: Sequence[Ebene]) -> Ebene:
    """Der einfarbige Umriss: was deckt; gibt es nichts Deckendes, alles."""
    deckend = [e for e in teile if e.deckkraft >= 1] or list(teile)
    form = pathops.Path()
    for e in deckend:
        form = verknuepfen(form, e.pfad, pathops.PathOp.UNION)
    return Ebene(form, None)


def _glyph(pfade: Iterable[pathops.Path]) -> Glyph:
    stift = TTGlyphPen(None)
    mass = EINHEITEN / RASTER
    for p in pfade:
        # Y nach oben; der Umlauf dreht sich dabei um und passt damit zu TrueType
        p.transform(mass, 0, 0, -mass, 0, EINHEITEN - UNTERLAENGE).draw(Cu2QuPen(stift, GENAU))
    return stift.glyph()


def _farbebenen(name: str, teile: Sequence[Ebene], glyphen: dict[str, Glyph], farben: dict[tuple[float, float, float, float], int]) -> list:
    """Ebenen von unten nach oben. Eine durchscheinende Textfarbe braucht die neuere Form der Farbtabelle."""
    ergebnis = []
    neuere = any(e.farbe is None and e.deckkraft < 1 for e in teile)
    for i, e in enumerate(teile):
        teil = f"{name}.{i}"
        glyphen[teil] = _glyph([e.pfad])
        nummer, deckkraft = TEXTFARBE, e.deckkraft
        if e.farbe:
            r, g, b = (int(e.farbe[k:k + 2], 16) / 255 for k in (1, 3, 5))
            nummer = farben.setdefault((r, g, b, round(e.deckkraft, 3)), len(farben))
            deckkraft = 1
        ergebnis.append({"Format": PaintFormat.PaintGlyph, "Glyph": teil, "Paint": {
            "Format": PaintFormat.PaintSolid, "PaletteIndex": nummer, "Alpha": deckkraft}} if neuere else (teil, nummer))
    return {"Format": PaintFormat.PaintColrLayers, "Layers": ergebnis} if neuere else ergebnis


def _font(satz: Schriftsatz, fassung: int, glyphen: dict[str, Glyph], belegung: dict[int, str]) -> TTFont:
    urheber = sorted({z.urheber for z in satz.zeichen if z.urheber})
    ganzes = pruefen(satz.zeichen).lizenz
    lizenz = lizenzen().get(ganzes)
    b = FontBuilder(EINHEITEN, isTTF=True)
    b.setupGlyphOrder(list(glyphen))
    b.setupCharacterMap(belegung)
    b.setupGlyf(glyphen)
    b.setupHorizontalMetrics({n: (EINHEITEN, getattr(g, "xMin", 0) or 0) for n, g in b.font["glyf"].glyphs.items()})
    b.setupHorizontalHeader(ascent=EINHEITEN - UNTERLAENGE, descent=-UNTERLAENGE)
    b.setupNameTable({
        "familyName": satz.name, "styleName": "Regular", "uniqueFontIdentifier": f"{satz.id};{fassung}", "fullName": satz.name,
        "psName": "".join(c for c in satz.vorsilbe.title() if c.isalnum()) + "-Regular", "version": f"Version {fassung}.000",
        "copyright": "Symbole von " + ", ".join(urheber) if urheber else "Eigene Symbole",
        "licenseDescription": lizenz.name if lizenz else "Jedes Symbol behält seine Lizenz, siehe LIZENZEN.txt",
        **({"licenseInfoURL": lizenz.adresse} if lizenz else {})})
    b.setupOS2(usWeightClass=400, sTypoAscender=EINHEITEN - UNTERLAENGE, sTypoDescender=-UNTERLAENGE, sTypoLineGap=0,
               usWinAscent=EINHEITEN - UNTERLAENGE, usWinDescent=UNTERLAENGE, fsType=0)
    b.setupPost(isFixedPitch=1)
    return b.font


def _bytes(font: TTFont, art: str | None = None) -> bytes:
    font.flavor = art
    ziel = io.BytesIO()
    font.save(ziel)
    return ziel.getvalue()


# --- CSS --------------------------------------------------------------------------------------------------------------


def css(satz: Schriftsatz, adresse: str) -> str:
    """`adresse`: wo die WOFF2-Datei liegt, vom CSS aus gesehen."""
    v = satz.vorsilbe
    name = satz.name.replace("\\", "").replace('"', "")
    regeln = "".join(f'.{v}-{z.name}::before {{ content: "\\{z.zeichen:x}"; }}\n' for z in satz.zeichen)
    return f"""@font-face {{
  font-family: "{name}";
  src: url("{adresse}") format("woff2");
  font-weight: 400;
  font-style: normal;
  font-display: block;
}}
.{v} {{
  font-family: "{name}";
  font-weight: 400;
  font-style: normal;
  line-height: 1;
  display: inline-block;
  text-transform: none;
  letter-spacing: normal;
  vertical-align: -0.125em;
  -webkit-font-smoothing: antialiased;
}}
{regeln}"""


def einbindung(satz: Schriftsatz, z: Zeichen) -> str:
    return f'<i class="{satz.vorsilbe} {satz.vorsilbe}-{z.name}"></i>'
