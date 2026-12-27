"""Baut aus vorhandenen Schriften eine neue: Zeichen aus mehreren Schriften mischen, zuschneiden, Achsen fest einstellen,
umbenennen. Kennt nur Dateien und Wünsche, keinen Katalog.

Die Grundschrift gibt Linien, Zeilenhöhe und Raster vor. Jeder Teil bringt seine Zeichen samt eigener Unterschneidung und
Ligaturen mit, wird auf das Raster der Grundschrift umgerechnet und in der Größe angeglichen."""

from __future__ import annotations

import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools import subset
from fontTools.merge import Merger
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.ttLib.tables.ttProgram import Program
from fontTools.varLib import instancer

ABWEICHUNG = 0.001                           # so genau folgen quadratische Kurven den kubischen, Anteil am Geviert
MASSZEICHEN = "xHo0"                         # woran die Größe gemessen wird, das erste gemeinsame zählt
STAERKE = "wght"
GLYPHEN_HOECHSTENS = 65_535
# Was zu einer festen, neu zusammengesetzten Schrift nicht passt. Die Anweisungen fürs Bildschirmraster (fpgm, prep, cvt) gelten
# nur in der Schrift, aus der sie stammen, und verzerren fremde Zeichen.
WEG = ("DSIG", "STAT", "MVAR", "HVAR", "VVAR", "avar", "fvar", "gvar", "cvar", "meta", "hdmx", "VDMX", "LTSH", "PCLT", "kern", "BASE", "JSTF", "MATH",
       "COLR", "CPAL", "SVG ", "CBDT", "CBLC", "sbix", "FFTM", "TTFA", "prop", "feat", "morx", "mort", "trak", "vhea", "vmtx", "VORG", "Zapf", "kerx", "lcar",
       "opbd", "bsln", "just", "fmtx", "acnt", "fdsc", "gcid", "ltag", "xref", "Silf", "Glat", "Gloc", "Sill", "fpgm", "prep", "cvt ", "gasp")


class MischFehler(ValueError):
    """Meldung für den Nutzer."""


@dataclass(frozen=True)
class Quelle:
    datei: Path
    zeichen: frozenset[int] | None = None    # None: alle
    achsen: dict[str, float] = field(default_factory=dict)   # feste Werte; alle übrigen Achsen stehen auf ihrer Vorgabe
    groesse: float | None = None             # Anteil der Originalgröße; None: an die Grundschrift angleichen


@dataclass(frozen=True)
class Angaben:
    """Was in der Schrift über sie steht."""
    familie: str
    staerke: int
    kursiv: bool
    urheber: Sequence[str]
    gestalter: str
    lizenz: str
    lizenz_adresse: str
    beschreibung: str


@dataclass(frozen=True)
class Achsenangabe:
    name: str
    titel: str
    von: float
    bis: float
    vorgabe: float


@dataclass(frozen=True)
class Befund:
    """Was über eine Schriftdatei zu wissen ist, bevor sie gemischt wird."""
    zeichen: frozenset[int]
    achsen: tuple[Achsenangabe, ...]
    urheber: str


def befund(datei: Path) -> Befund:
    return _befund(datei, datei.stat().st_mtime_ns)


@lru_cache(maxsize=256)
def _befund(datei: Path, _stand: int) -> Befund:
    with TTFont(datei, lazy=True) as f:
        name = f["name"].getDebugName
        achsen = f["fvar"].axes if "fvar" in f else []
        return Befund(frozenset(f.getBestCmap() or {}),
                      tuple(Achsenangabe(a.axisTag, name(a.axisNameID) or a.axisTag, a.minValue, a.maxValue, a.defaultValue) for a in achsen if not a.flags & 1),
                      (name(0) or "").strip())


def hoehen(datei: Path, achsen: dict[str, float]) -> dict[str, float]:
    """Höhe von x, H, o und 0 als Anteil am Geviert, soweit vorhanden."""
    return _hoehen(datei, datei.stat().st_mtime_ns, tuple(sorted(achsen.items())))


@lru_cache(maxsize=512)
def _hoehen(datei: Path, _stand: int, achsen: tuple[tuple[str, float], ...]) -> dict[str, float]:
    with TTFont(datei, lazy=True) as f:
        satz, belegt, ergebnis = f.getGlyphSet(location=_lage(f, dict(achsen))), f.getBestCmap() or {}, {}
        for z in MASSZEICHEN:
            if ord(z) in belegt:
                stift = BoundsPen(satz)
                satz[belegt[ord(z)]].draw(stift)
                if stift.bounds and stift.bounds[3] > 0:
                    ergebnis[z] = stift.bounds[3] / f["head"].unitsPerEm
        return ergebnis


def angleichung(grund: Quelle, teil: Quelle) -> float:
    """Faktor, mit dem die Zeichen des Teils so groß wirken wie die der Grundschrift."""
    a, b = hoehen(grund.datei, grund.achsen), hoehen(teil.datei, teil.achsen)
    return next((a[z] / b[z] for z in MASSZEICHEN if z in a and z in b), 1.0)


def bauen(grund: Quelle, teile: Sequence[Quelle], angaben: Angaben) -> TTFont:
    """Eine feste Schrift mit genau einer Stärke. Bringen zwei Teile dasselbe Zeichen, geht der spätere vor."""
    vergeben: set[int] = set()
    auswahl: list[tuple[Quelle, set[int]]] = []
    for q in reversed(teile):
        belegt = befund(q.datei).zeichen
        eigene = set(belegt if q.zeichen is None else q.zeichen & belegt) - vergeben
        vergeben |= eigene
        if eigene:
            auswahl.insert(0, (q, eigene))
    belegt = befund(grund.datei).zeichen
    rest = set(belegt if grund.zeichen is None else grund.zeichen & belegt) - vergeben
    if not rest and not auswahl:
        raise MischFehler("In der Schrift bleibt kein Zeichen übrig.")
    basis = _fest(grund, rest)
    geviert, linien, zelle = basis["head"].unitsPerEm, _linien(basis), _zelle(grund)
    stuecke = []
    for q, eigene in auswahl:
        f = _fest(q, eigene)
        faktor = q.groesse if q.groesse is not None else angleichung(grund, q)
        scale_upem(f, max(16, round(geviert * faktor)))
        f["head"].unitsPerEm = geviert
        if zelle:
            _in_zelle(f, round(zelle * geviert))
        stuecke.append(f)
    fertig = _zusammen([basis, *stuecke]) if stuecke else basis
    _linien_setzen(fertig, linien)
    _raster(fertig)
    _benennen(fertig, angaben, fest=zelle is not None)
    return fertig


def verengen(q: Quelle, angaben: Angaben) -> TTFont:
    """Eine variable Schrift bleibt in der Stärke verstellbar: zuschneiden, übrige Achsen nach Wunsch festlegen, umbenennen."""
    f = TTFont(q.datei)
    if q.zeichen is not None:
        _zuschneiden(f, set(q.zeichen) & befund(q.datei).zeichen, raster=True)
    if fest := {k: w for k, w in _lage(f, q.achsen).items() if k in q.achsen and k != STAERKE}:
        f = instancer.instantiateVariableFont(f, fest, inplace=True)
    for t in ("DSIG", "meta"):
        if t in f:
            del f[t]
    f.flavor = None
    _benennen(f, angaben, fest=_zelle(q) is not None)
    return f


def _lage(f: TTFont, achsen: dict[str, float]) -> dict[str, float]:
    return {a.axisTag: min(a.maxValue, max(a.minValue, achsen.get(a.axisTag, a.defaultValue))) for a in f["fvar"].axes} if "fvar" in f else {}


def _fest(q: Quelle, zeichen: set[int]) -> TTFont:
    # zuerst zuschneiden, dann haben die übrigen Schritte wenig zu tun
    f = TTFont(q.datei if zeichen == befund(q.datei).zeichen else io.BytesIO(_zuschnitt(q.datei, q.datei.stat().st_mtime_ns, frozenset(zeichen))))
    if "glyf" not in f and "CFF " not in f and "CFF2" not in f:
        raise MischFehler(f"{q.datei.name} enthält keine Umrisse, die sich mischen lassen.")
    if "fvar" in f:
        f = instancer.instantiateVariableFont(f, _lage(f, q.achsen), inplace=True)
    if "glyf" not in f:
        _quadratisch(f)
    f["glyf"].removeHinting()
    for t in WEG:
        if t in f:
            del f[t]
    f.flavor = None
    return f


@lru_cache(maxsize=24)
def _zuschnitt(datei: Path, _stand: int, zeichen: frozenset[int]) -> bytes:
    """Der langsamste Schritt, und für jede Stärke, Achse und Größe derselbe. Darum bleibt er gemerkt."""
    ziel = io.BytesIO()
    with TTFont(datei) as f:
        _zuschneiden(f, zeichen)
        f.flavor = None
        f.save(ziel)
    return ziel.getvalue()


def _quadratisch(f: TTFont) -> None:
    """Kubische Umrisse (OTF) in quadratische (TTF) wandeln, sonst passen die Teile nicht in eine Datei."""
    satz, folge, abweichung = f.getGlyphSet(), f.getGlyphOrder(), f["head"].unitsPerEm * ABWEICHUNG
    glyphen = {}
    for name in folge:
        stift = TTGlyphPen(None)
        satz[name].draw(Cu2QuPen(stift, abweichung, reverse_direction=True))
        glyphen[name] = stift.glyph()
    _umrisse_setzen(f, folge, glyphen)
    maxp = f["maxp"] = newTable("maxp")
    maxp.tableVersion, maxp.numGlyphs = 0x00010000, len(folge)
    for feld in ("maxPoints", "maxContours", "maxCompositePoints", "maxCompositeContours", "maxTwilightPoints", "maxStorage", "maxFunctionDefs",
                 "maxInstructionDefs", "maxStackElements", "maxSizeOfInstructions", "maxComponentElements", "maxComponentDepth"):
        setattr(maxp, feld, 0)
    maxp.maxZones = 1
    for t in ("CFF ", "CFF2"):
        if t in f:
            del f[t]
    f.sfntVersion = "\x00\x01\x00\x00"


def _umrisse_setzen(f: TTFont, folge: list[str], glyphen: dict[str, object]) -> None:
    glyf = newTable("glyf")
    glyf.glyphOrder, glyf.glyphs = folge, glyphen
    f["loca"], f["glyf"] = newTable("loca"), glyf
    for name, g in glyphen.items():
        g.recalcBounds(glyf)
        f["hmtx"][name] = (f["hmtx"][name][0], getattr(g, "xMin", 0))


def _zelle(q: Quelle) -> float | None:
    """Breite jedes Zeichens als Anteil am Geviert, wenn die Schrift eine feste Breite hat."""
    return _zellbreite(q.datei, q.datei.stat().st_mtime_ns)


@lru_cache(maxsize=256)
def _zellbreite(datei: Path, _stand: int) -> float | None:
    with TTFont(datei, lazy=True) as f:
        belegt = f.getBestCmap() or {}
        breiten = {f["hmtx"][belegt[c]][0] for c in range(0x21, 0x7F) if c in belegt}
        return breiten.pop() / f["head"].unitsPerEm if len(breiten) == 1 else None


def _in_zelle(f: TTFont, breite: int) -> None:
    """In einer Schrift mit fester Breite stehen auch die Zeichen der anderen Teile in ihrer Zelle, mittig."""
    satz, folge, glyphen = f.getGlyphSet(), f.getGlyphOrder(), {}
    for name in folge:
        alt, _ = f["hmtx"][name]
        aufnahme, stift = DecomposingRecordingPen(satz), TTGlyphPen(None)
        satz[name].draw(aufnahme)
        aufnahme.replay(TransformPen(stift, (1, 0, 0, 1, round((breite - alt) / 2) if alt else 0, 0)))
        glyphen[name] = stift.glyph()
        if alt:
            f["hmtx"][name] = (breite, 0)
    _umrisse_setzen(f, folge, glyphen)
    if "GPOS" in f:
        del f["GPOS"]                        # Abstände und Anker gelten für die alten Breiten


def _zuschneiden(f: TTFont, zeichen: Iterable[int], *, raster: bool = False) -> None:
    o = subset.Options(layout_features=["*"], name_IDs=["*"], name_languages=["*"], notdef_outline=True, glyph_names=True, hinting=raster)
    s = subset.Subsetter(options=o)
    s.populate(unicodes=zeichen)
    s.subset(f)


def _zusammen(stuecke: Sequence[TTFont]) -> TTFont:
    if sum(len(f.getGlyphOrder()) for f in stuecke) > GLYPHEN_HOECHSTENS:
        raise MischFehler("Zusammen sind das mehr Zeichen, als in eine Schrift passen. Schneide die Zeichen zu.")
    with TemporaryDirectory(prefix="fontify-") as ordner:
        wege = [str(Path(ordner) / f"{i}.ttf") for i in range(len(stuecke))]
        for f, weg in zip(stuecke, wege, strict=True):
            f.save(weg)
        ziel = Path(ordner) / "fertig.ttf"
        Merger().merge(wege).save(ziel)
        fertig = TTFont(ziel, lazy=False)
        fertig.ensureDecompiled()            # der Ordner ist gleich weg
        return fertig


HHEA = ("ascent", "descent", "lineGap", "caretSlopeRise", "caretSlopeRun", "caretOffset")
OS2 = ("sTypoAscender", "sTypoDescender", "sTypoLineGap", "sxHeight", "sCapHeight", "yStrikeoutSize", "yStrikeoutPosition", "panose", "sFamilyClass",
       "usWinAscent", "usWinDescent", "fsSelection")
POST = ("italicAngle", "underlinePosition", "underlineThickness")
Linien = dict[str, dict[str, object]]


def _linien(f: TTFont) -> Linien:
    return {t: {n: getattr(f[t], n) for n in namen if hasattr(f[t], n)} for t, namen in (("hhea", HHEA), ("OS/2", OS2), ("post", POST))}


def _linien_setzen(f: TTFont, linien: Linien) -> None:
    """Zeilenhöhe und Linien kommen von der Grundschrift; nur der Rand gegen Abschneiden richtet sich nach allen Zeichen."""
    for tabelle, werte in linien.items():
        for n, w in werte.items():
            setattr(f[tabelle], n, w)
    f["OS/2"].usWinAscent = max(f["OS/2"].usWinAscent, f["head"].yMax, 0)
    f["OS/2"].usWinDescent = max(f["OS/2"].usWinDescent, -f["head"].yMin, 0)


def _raster(f: TTFont) -> None:
    """Ohne Anweisungen für das Bildschirmraster: überall glätten, nichts abschalten."""
    gasp = f["gasp"] = newTable("gasp")
    gasp.version, gasp.gaspRange = 1, {0xFFFF: 0x000F}
    prep = f["prep"] = newTable("prep")
    prep.program = Program()
    prep.program.fromAssembly(["PUSHW[]", "511", "SCANCTRL[]", "PUSHB[]", "4", "SCANTYPE[]"])


# --- Namen ------------------------------------------------------------------------------------------------------------

STAERKEN = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black"}
VIERER = ("Regular", "Bold", "Italic", "Bold Italic")   # nur diese vier Schnitte kennen ältere Programme je Familie
KURSIV, FETT, NORMAL = 1 << 0, 1 << 5, 1 << 6           # Bits in OS/2.fsSelection


def schnittname(staerke: int, kursiv: bool) -> str:
    name = STAERKEN.get(staerke, f"W{staerke}")
    if not kursiv:
        return name
    return "Italic" if name == "Regular" else f"{name} Italic"


def dateiname(familie: str, staerke: int, kursiv: bool) -> str:
    return f"{_postscript(familie)}-{schnittname(staerke, kursiv).replace(' ', '')}"


def _postscript(text: str) -> str:
    um = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
    return "".join(c for c in text.translate(um) if c.isascii() and c.isalnum())[:40] or "Schrift"


def _benennen(f: TTFont, a: Angaben, *, fest: bool) -> None:
    schnitt, voll = schnittname(a.staerke, a.kursiv), dateiname(a.familie, a.staerke, a.kursiv)
    vierer = schnitt in VIERER
    texte = {0: "\n".join(dict.fromkeys(u for u in a.urheber if u)),
             1: a.familie if vierer else f"{a.familie} {schnitt.removesuffix(' Italic')}",
             2: schnitt if vierer else "Italic" if a.kursiv else "Regular",
             3: f"1.000;{voll}", 4: f"{a.familie} {schnitt}", 5: "Version 1.000", 6: voll, 9: a.gestalter, 10: a.beschreibung, 13: a.lizenz,
             14: a.lizenz_adresse, 16: "" if vierer else a.familie, 17: "" if vierer else schnitt,
             25: _postscript(a.familie) + ("Italic" if a.kursiv else "") if "fvar" in f else ""}
    name = f["name"]
    # Namen von Achsen, Schnitten und Zeichenvarianten (ab 256) gehören zur Technik der Schrift und bleiben
    name.names = [n for n in name.names if n.nameID > 255]
    for nr, text in texte.items():
        if text:
            name.setName(text, nr, 3, 1, 0x409)
    fett = schnitt.startswith("Bold") and vierer
    os2 = f["OS/2"]
    os2.usWeightClass, os2.fsType, os2.achVendID = a.staerke, 0, "NONE"
    os2.fsSelection = (os2.fsSelection & ~(KURSIV | FETT | NORMAL)) | (KURSIV if a.kursiv else 0) | (FETT if fett else 0) | (NORMAL if schnitt == "Regular" else 0)
    f["head"].macStyle = (1 if fett else 0) | (2 if a.kursiv else 0)
    f["head"].fontRevision = 1.0
    f["post"].isFixedPitch = int(fest)
