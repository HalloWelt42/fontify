"""Was einer gebauten Schrift beiliegt: Lizenztext mit allen Urhebern und die Umrisse in einem offenen Format."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from fontTools.ttLib import TTFont
from fontTools.ufoLib import UFOWriter

from app.modell.lizenz import Lizenz

LIZENZDATEI = "LICENSE.txt"
STILE = {"Regular": "regular", "Bold": "bold", "Italic": "italic", "Bold Italic": "bold italic"}


def reservierte_namen(urheber: str) -> set[str]:
    """Namen, die abgeleitete Schriften nach der Open Font License nicht tragen dürfen, aus dem Urhebervermerk gelesen."""
    namen: set[str] = set()
    for m in re.finditer(r"reserved\s+font\s+names?:?\s*([^\n]+)", urheber, re.I):
        rest = m[1]
        in_zeichen = re.findall(r"[\"'\u201c\u2018\u201e]([^\"'\u201c\u201d\u2018\u2019\u201e]+)[\"'\u201d\u2019\u201c]", rest)
        namen |= {n.strip() for n in in_zeichen or re.split(r",|\band\b|\bund\b|&", re.split(r"\.(?:\s|$)|[()<]", rest)[0])}
    return {n for n in namen if re.search(r"\w", n)}


def traegt(name: str, reserviert: str) -> bool:
    """Steckt der reservierte Name als Wort oder ganz im neuen Namen?"""
    glatt = lambda t: re.sub(r"[\W_]+", " ", t.casefold()).strip()   # noqa: E731
    return f" {glatt(reserviert)} " in f" {glatt(name)} " or glatt(reserviert).replace(" ", "") == glatt(name).replace(" ", "")


def lizenzbeilage(ziel: Path, lizenz: Lizenz, teile: Iterable[tuple[str, str, Lizenz]]) -> Path:
    """`teile`: Name, Urhebervermerk und Lizenz jeder verwendeten Schrift. Bringt ein Teil eine andere Lizenz mit, liegt auch ihr Text bei."""
    teile = list(teile)
    abschnitte = ["\n".join(dict.fromkeys(u for _, u, _ in teile if u)), f"{lizenz.name}\n{lizenz.adresse}".strip(),
                  "\n".join(f"{name}: {je.name}" for name, _, je in teile),
                  *(je.volltext() for je in {je.id: je for je in (lizenz, *(je for _, _, je in teile))}.values())]
    datei = ziel / LIZENZDATEI
    datei.write_text("\n\n----------\n\n".join(a.strip() for a in abschnitte if a.strip()) + "\n", encoding="utf-8")
    return datei


def umrisse(dateien: Sequence[Path], ziel: Path) -> None:
    """Je Schnitt ein UFO (Unified Font Object) in ein ZIP: Text und XML, von jedem Schriftenprogramm zu öffnen und zu bearbeiten."""
    with TemporaryDirectory(prefix="fontify-") as ordner, zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        for datei in dateien:
            ufo = Path(ordner) / f"{datei.stem}.ufo"
            _ufo(datei, ufo)
            for d in sorted(ufo.rglob("*")):
                if d.is_file():
                    z.write(d, d.relative_to(ordner))


def _ufo(datei: Path, ziel: Path) -> None:
    with TTFont(datei) as f:
        name, os2, hhea, satz = f["name"].getDebugName, f["OS/2"], f["hhea"], f.getGlyphSet()
        w = UFOWriter(ziel)
        stil = name(17) or name(2) or "Regular"
        angaben = dict(familyName=name(16) or name(1), styleName=stil, copyright=name(0), postscriptFontName=name(6), unitsPerEm=f["head"].unitsPerEm,
                       ascender=hhea.ascent, descender=hhea.descent, xHeight=getattr(os2, "sxHeight", 0) or None, capHeight=getattr(os2, "sCapHeight", 0) or None,
                       openTypeOS2WeightClass=os2.usWeightClass, openTypeNameDesigner=name(9), openTypeNameLicense=name(13),
                       openTypeNameLicenseURL=name(14), openTypeNameDescription=name(10), styleMapFamilyName=name(1), styleMapStyleName=STILE.get(name(2) or ""))
        w.writeInfo(SimpleNamespace(**{k: v for k, v in angaben.items() if v is not None}))
        stellen: dict[str, list[int]] = {}
        for c, g in (f.getBestCmap() or {}).items():
            stellen.setdefault(g, []).append(c)
        glyphen = w.getGlyphSet()
        for g in f.getGlyphOrder():
            glyphen.writeGlyph(g, SimpleNamespace(width=satz[g].width, unicodes=stellen.get(g, [])), satz[g].drawPoints)
        glyphen.writeContents()
        w.writeLib({"public.glyphOrder": f.getGlyphOrder()})
        w.writeLayerContents()
        w.close()
