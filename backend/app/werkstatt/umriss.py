"""Macht aus einem SVG gefüllte Umrisse: Linien werden zu Flächen, Masken und Ausschnitte werden ausgeschnitten. Nur so
entsteht aus jedem Symbol ein Schriftzeichen.

Eine Ebene ist eine Fläche mit einer Farbe. Farbverläufe werden zu ihrer mittleren Farbe, Pixelbilder und Texte gehen nicht."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

import pathops
from fontTools.misc.transform import Identity, Transform
from fontTools.svgLib.path import parse_path

FEIN = 8                                     # Linien werden so stark vergrößert umgerechnet, sonst werden Bögen eckig
MASSSTAEBE = (1, 0.1003, 8.013, 1.37)        # der Reihe nach, bis die Rechnung aufgeht
UNGENAU = 0.01
SCHWARZ = "#000000"
HOECHSTENS_TEILE = 5_000
HOECHSTENS_TIEFE = 24
SICHTBAR = 0.02
LEER = (0, 0, 0, 0)
FARBNAMEN = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
             "yellow": (255, 255, 0), "orange": (255, 165, 0), "gray": (128, 128, 128), "grey": (128, 128, 128), "gold": (255, 215, 0),
             "silver": (192, 192, 192), "purple": (128, 0, 128), "pink": (255, 192, 203), "brown": (165, 42, 42), "navy": (0, 0, 128),
             "teal": (0, 128, 128), "maroon": (128, 0, 0), "lime": (0, 255, 0), "cyan": (0, 255, 255), "magenta": (255, 0, 255)}
ERBT = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray",
        "stroke-dashoffset", "fill-rule", "clip-rule", "fill-opacity", "stroke-opacity", "color", "visibility")
GRUND = {"fill": "#000", "stroke-width": "1"}
FORMEN = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
GRUPPEN = {"g", "svg", "a", "switch", "symbol"}
ENDEN = {"butt": pathops.LineCap.BUTT_CAP, "round": pathops.LineCap.ROUND_CAP, "square": pathops.LineCap.SQUARE_CAP}
ECKEN = {"miter": pathops.LineJoin.MITER_JOIN, "round": pathops.LineJoin.ROUND_JOIN, "bevel": pathops.LineJoin.BEVEL_JOIN}
ZAHL = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
XLINK = "{http://www.w3.org/1999/xlink}href"


class SvgFehler(ValueError):
    """Das SVG lässt sich nicht umsetzen; die Meldung sagt dem Nutzer, warum."""


@dataclass
class Ebene:
    pfad: pathops.Path
    farbe: str | None                        # #rrggbb; None: folgt der Textfarbe
    deckkraft: float = 1.0


@dataclass
class Umriss:
    ebenen: list[Ebene]
    kasten: tuple[float, float, float, float]   # links, oben, breite, hoehe
    linie: float = 0                         # breiteste Linie des Originals; 0: nur Flächen
    verlauf: bool = False                    # enthielt Farbverläufe

    @property
    def bunt(self) -> bool:
        return any(e.farbe for e in self.ebenen)


def lesen(svg: str) -> ET.Element:
    svg = re.sub(r"<!DOCTYPE[^>\[]*>", "", svg, flags=re.I)
    if re.search(r"<!(DOCTYPE|ENTITY)", svg, re.I):
        raise SvgFehler("Das SVG enthält eigene Definitionen (ENTITY). Bitte als einfaches SVG sichern.")
    try:
        wurzel = ET.fromstring(svg)
    except ET.ParseError as f:
        raise SvgFehler("Die Datei ist kein lesbares SVG.") from f
    if _art(wurzel) != "svg":
        raise SvgFehler("Die Datei ist kein SVG.")
    if sum(1 for _ in wurzel.iter()) > HOECHSTENS_TEILE:
        raise SvgFehler(f"Das SVG hat mehr als {HOECHSTENS_TEILE} Teile und ist für ein Symbol zu aufwendig.")
    return wurzel


def umreissen(svg: str, linie_mal: float = 1) -> Umriss:
    """`linie_mal`: alle Linien so viel breiter oder schmaler."""
    wurzel = lesen(svg)
    kasten = _kasten(wurzel)
    leser = _Leser(wurzel, kasten, linie_mal)
    try:
        ebenen = leser.kinder(wurzel, _stil(wurzel, GRUND, leser.klassen), Identity, 0)
    except SvgFehler:
        raise
    except (pathops.PathOpsError, ValueError, OverflowError, IndexError) as f:
        raise SvgFehler("Dieses SVG lässt sich nicht in Umrisse umrechnen.") from f
    ebenen = [e for e in verschmelzen(ebenen) if e.deckkraft > SICHTBAR and e.pfad.bounds != LEER]
    if not ebenen:
        raise SvgFehler("In diesem SVG ist nichts zu sehen.")
    if {e.farbe for e in ebenen} == {SCHWARZ}:      # nur Schwarz, meist weil gar keine Farbe angegeben ist
        ebenen = [Ebene(e.pfad, None, e.deckkraft) for e in ebenen]
    return Umriss(ebenen, kasten, leser.linie, leser.verlauf)


# --- Bausteine --------------------------------------------------------------------------------------------------------


def _art(e: ET.Element) -> str:
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _laenge(wert: str | None, vorgabe: float = 0, ganz: float = 0) -> float:
    text = (wert or "").strip()
    if not (m := ZAHL.match(text)):
        return vorgabe
    return float(m[0]) * ganz / 100 if text.endswith("%") else float(m[0])


def _kasten(wurzel: ET.Element) -> tuple[float, float, float, float]:
    teile = [float(z) for z in ZAHL.findall(wurzel.get("viewBox", ""))]
    if len(teile) != 4:
        teile = [0, 0, _laenge(wurzel.get("width")), _laenge(wurzel.get("height"))]
    if teile[2] <= 0 or teile[3] <= 0:
        raise SvgFehler("Dem SVG fehlt die Angabe seiner Größe (viewBox).")
    return teile[0], teile[1], teile[2], teile[3]


def _wandlung(text: str | None) -> Transform:
    t = Identity
    for art, werte in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        z = [float(x) for x in ZAHL.findall(werte)]
        if art == "matrix" and len(z) == 6:
            t = t.transform(z)
        elif art == "translate" and z:
            t = t.translate(z[0], z[1] if len(z) > 1 else 0)
        elif art == "scale" and z:
            t = t.scale(z[0], z[1] if len(z) > 1 else z[0])
        elif art == "rotate" and z:
            x, y = z[1:3] if len(z) == 3 else (0, 0)
            t = t.translate(x, y).rotate(math.radians(z[0])).translate(-x, -y)
        elif art == "skewX" and z:
            t = t.skew(math.radians(z[0]))
        elif art == "skewY" and z:
            t = t.skew(0, math.radians(z[0]))
    return t


def _angaben(text: str) -> dict[str, str]:
    return {k.strip(): w.replace("!important", "").strip() for k, _, w in (t.partition(":") for t in text.split(";")) if w}


def _endbild(e: ET.Element) -> dict[str, str]:
    """Eine Zeichenanimation zählt mit dem Bild, das am Ende stehen bleibt."""
    ergebnis = {}
    for kind in e:
        name = kind.get("attributeName")
        if name and (_art(kind) == "set" or (_art(kind) == "animate" and kind.get("fill") == "freeze")):
            if ziel := (kind.get("to") or kind.get("values", "").split(";")[-1]).strip():
                ergebnis[name] = ziel
    return ergebnis


def _stil(e: ET.Element, geerbt: Mapping[str, str], klassen: Mapping[str, dict[str, str]]) -> dict[str, str]:
    eigen = dict(e.attrib)
    for k in e.get("class", "").split():
        eigen |= klassen.get(k, {})
    eigen |= _angaben(e.get("style", "")) | _endbild(e)
    return {k: w for k, w in geerbt.items() if k in ERBT} | {k: w for k, w in eigen.items() if w != "inherit"}


def farbwert(text: str) -> tuple[float, float, float, float] | None:
    """Rot, Grün, Blau (0 bis 255) und Deckkraft; None, wenn die Angabe keine Farbe ist."""
    text = text.strip().lower()
    if m := re.fullmatch(r"#([0-9a-f]{3,8})", text):
        h = "".join(c * 2 for c in m[1]) if len(m[1]) in (3, 4) else m[1]
        if len(h) in (6, 8):
            return int(h[:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16) / 255 if len(h) == 8 else 1
    if m := re.fullmatch(r"rgba?\(([^)]*)\)", text):
        teile = re.split(r"[\s,/]+", m[1].strip())
        if len(teile) >= 3:
            r, g, b = (_laenge(t, ganz=255) for t in teile[:3])
            return r, g, b, _laenge(teile[3], 1, 1) if len(teile) > 3 else 1
    return (*FARBNAMEN[text], 1) if text in FARBNAMEN else None


def _hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{min(255, max(0, round(c))):02x}" for c in (r, g, b))


def _gleich(a: float, b: float, mass: float) -> bool:
    return abs(a - b) <= UNGENAU * max(mass, 1e-6)


def _kasten_stimmt(ist: pathops.Path, soll: tuple[float, float, float, float]) -> bool:
    mass = max(soll[2] - soll[0], soll[3] - soll[1])
    return all(_gleich(x, y, mass) for x, y in zip(ist.bounds, soll, strict=True))


def _im_mass(rechnung: Callable[..., pathops.Path], mass: float, *pfade: pathops.Path) -> pathops.Path:
    return rechnung(*(p.transform(mass, 0, 0, mass, 0, 0) for p in pfade)).transform(1 / mass, 0, 0, 1 / mass, 0, 0)


def verknuepfen(a: pathops.Path, b: pathops.Path, wie: pathops.PathOp) -> pathops.Path:
    """Vereinigt, schneidet oder zieht ab. Die Bibliothek verliert dabei selten ein Stück; das zeigt die Fläche, und dann hilft
    ein anderer Maßstab."""
    ergebnis = None
    for mass in MASSSTAEBE:
        try:
            ergebnis = _im_mass(lambda x, y: pathops.op(x, y, wie, fix_winding=True), mass, a, b)
            if wie == pathops.PathOp.UNION:
                teile = [p.bounds for p in (a, b) if p.bounds != LEER]
                soll = tuple(f(k[i] for k in teile) for i, f in enumerate((min, min, max, max))) if teile else LEER
                gut = _kasten_stimmt(ergebnis, soll) and ergebnis.area >= max(a.area, b.area) * (1 - UNGENAU)
            else:
                gegen = pathops.PathOp.DIFFERENCE if wie == pathops.PathOp.INTERSECTION else pathops.PathOp.INTERSECTION
                rest = _im_mass(lambda x, y: pathops.op(x, y, gegen, fix_winding=True), mass, a, b)
                gut = _gleich(ergebnis.area + rest.area, a.area, a.area)
        except pathops.PathOpsError:
            continue
        if gut:
            return ergebnis
    if ergebnis is not None and wie != pathops.PathOp.UNION:
        return ergebnis
    beide = pathops.Path(a)
    if wie == pathops.PathOp.UNION:
        beide.addPath(b)
    return beide


def verschmelzen(ebenen: list[Ebene]) -> list[Ebene]:
    """Aufeinanderfolgende deckende Ebenen einer Farbe werden eine."""
    ergebnis: list[Ebene] = []
    for e in ebenen:
        if ergebnis and (vor := ergebnis[-1]).farbe == e.farbe and vor.deckkraft == e.deckkraft == 1:
            ergebnis[-1] = Ebene(verknuepfen(vor.pfad, e.pfad, pathops.PathOp.UNION), e.farbe)
        else:
            ergebnis.append(e)
    return ergebnis


def _glatt(pfad: pathops.Path) -> pathops.Path:
    """Ohne Überschneidungen, einheitlicher Umlauf. Gelingt das in keinem Maßstab, bleibt die Fläche, wie sie ist: Sie
    überschneidet sich dann nur."""
    pfad.convertConicsToQuads()

    def rechnung(p: pathops.Path) -> pathops.Path:
        p.fillType = pfad.fillType
        p.simplify(fix_winding=True, keep_starting_points=False)
        return p

    for mass in MASSSTAEBE:
        try:
            ergebnis = _im_mass(rechnung, mass, pfad)
        except pathops.PathOpsError:
            continue
        if _kasten_stimmt(ergebnis, pfad.bounds):
            return ergebnis
    return pfad


@dataclass
class _Leser:
    """Geht den Baum durch und sammelt Ebenen in den Maßen des SVG."""
    wurzel: ET.Element
    kasten: tuple[float, float, float, float]
    linie_mal: float
    linie: float = 0
    verlauf: bool = False
    nach_id: dict[str, ET.Element] = field(default_factory=dict)
    klassen: dict[str, dict[str, str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for e in self.wurzel.iter():
            if kennung := e.get("id"):
                self.nach_id[kennung] = e
            if _art(e) == "style":
                for namen, angaben in re.findall(r"([^{}]+)\{([^}]*)\}", e.text or ""):
                    for name in re.findall(r"\.([\w-]+)", namen):
                        self.klassen.setdefault(name, {}).update(_angaben(angaben))

    def kinder(self, e: ET.Element, stil: Mapping[str, str], t: Transform, tiefe: int) -> list[Ebene]:
        return [x for kind in e for x in self.teil(kind, stil, t, tiefe + 1)]

    def teil(self, e: ET.Element, geerbt: Mapping[str, str], t: Transform, tiefe: int) -> list[Ebene]:
        art = _art(e)
        if art == "image":
            raise SvgFehler("Das SVG enthält ein Pixelbild. Für ein Symbol braucht es gezeichnete Flächen.")
        if art == "text":
            raise SvgFehler("Das SVG enthält Text. Bitte den Text im Zeichenprogramm in Pfade umwandeln.")
        if tiefe > HOECHSTENS_TIEFE:
            raise SvgFehler("Das SVG ist zu tief verschachtelt.")
        s = _stil(e, geerbt, self.klassen)
        if s.get("display") == "none":
            return []
        t = t.transform(_wandlung(s.get("transform")))
        if art == "use":
            ebenen = self._verwendet(e, s, t, tiefe)
        elif art in FORMEN:
            ebenen = self._form(art, s, t) if s.get("visibility", "visible") == "visible" else []
        elif art in GRUPPEN:
            ebenen = self.kinder(e, s, t, tiefe)
        else:
            return []                        # Beschreibungen, Vorlagen, Filter: für sich genommen nichts zu sehen
        deckkraft = _laenge(s.get("opacity"), 1, 1)
        if deckkraft < 1:
            ebenen = [replace(x, deckkraft=x.deckkraft * max(0, deckkraft)) for x in verschmelzen(ebenen)]
        if (ausschnitt := self._verweis(s.get("clip-path", ""))) is not None:
            ebenen = self._ausschneiden(ebenen, ausschnitt, t, tiefe)
        if (maske := self._verweis(s.get("mask", ""))) is not None:
            ebenen = self._maskieren(ebenen, maske, t, tiefe)
        return ebenen

    def _verweis(self, text: str) -> ET.Element | None:
        m = re.search(r"#([^)\"']+)", text)
        return self.nach_id.get(m[1]) if m else None

    def _verwendet(self, e: ET.Element, s: Mapping[str, str], t: Transform, tiefe: int) -> list[Ebene]:
        ziel = self._verweis(e.get("href") or e.get(XLINK) or "")
        if ziel is None:
            return []
        t = t.translate(_laenge(e.get("x")), _laenge(e.get("y")))
        return self.teil(ziel, s, t, tiefe + 1)

    # --- Formen -------------------------------------------------------------------------------------------------------

    def _form(self, art: str, s: Mapping[str, str], t: Transform) -> list[Ebene]:
        d = _als_pfad(art, s, self.kasten)
        if not d:
            return []
        pfad = pathops.Path()
        parse_path(d, pfad.getPen(allow_open_paths=True))
        ebenen = []
        if art != "line" and (farbe := self._farbe(s, "fill")):
            flaeche = pathops.Path(pfad)
            flaeche.fillType = pathops.FillType.EVEN_ODD if s.get("fill-rule") == "evenodd" else pathops.FillType.WINDING
            ebenen.append(Ebene(_glatt(flaeche.transform(*t)), *farbe))
        breite = _laenge(s.get("stroke-width"), 1)
        if breite > 0 and (farbe := self._farbe(s, "stroke")):
            self.linie = max(self.linie, breite * math.sqrt(abs(t[0] * t[3] - t[1] * t[2])))
            ebenen.append(Ebene(self._strich(pfad, breite, s, t), *farbe))
        return ebenen

    def _strich(self, pfad: pathops.Path, breite: float, s: Mapping[str, str], t: Transform) -> pathops.Path:
        strich = pfad.transform(FEIN, 0, 0, FEIN, 0, 0)
        muster = [float(z) * FEIN for z in ZAHL.findall(s.get("stroke-dasharray", ""))]
        if len(muster) % 2:
            muster *= 2
        strich.stroke(breite * self.linie_mal * FEIN, ENDEN.get(s.get("stroke-linecap", ""), pathops.LineCap.BUTT_CAP),
                      ECKEN.get(s.get("stroke-linejoin", ""), pathops.LineJoin.MITER_JOIN), _laenge(s.get("stroke-miterlimit"), 4),
                      muster if sum(muster) > 0 else None, _laenge(s.get("stroke-dashoffset")) * FEIN)
        strich.convertConicsToQuads()
        return _glatt(strich.transform(*t.scale(1 / FEIN)))

    def _farbe(self, s: Mapping[str, str], wofuer: str) -> tuple[str | None, float] | None:
        """Farbe und Deckkraft von Fläche oder Linie; None: nichts zu zeichnen."""
        wert = s.get(wofuer, "none").strip()
        deckkraft = max(0.0, min(1.0, _laenge(s.get(f"{wofuer}-opacity"), 1, 1)))
        if wert in ("none", "transparent"):
            return None
        if wert.startswith("url("):
            if (verlauf := self._verweis(wert)) is None:
                return None
            self.verlauf = True
            farbe, d = self._mittel(verlauf)
            return farbe, d * deckkraft
        if wert.lower() == "currentcolor":
            wert = s.get("color", wert)
        if (rgba := farbwert(wert)) is None:
            return None, deckkraft           # currentColor, var(...) und Unbekanntes folgen der Textfarbe
        return _hex(*rgba[:3]), rgba[3] * deckkraft

    def _mittel(self, verlauf: ET.Element) -> tuple[str | None, float]:
        halte = [k for k in verlauf if _art(k) == "stop"]
        quelle = self._verweis(verlauf.get("href") or verlauf.get(XLINK) or "")
        if not halte and quelle is not None:
            halte = [k for k in quelle if _art(k) == "stop"]
        werte = []
        for h in halte:
            s = _stil(h, {}, self.klassen)
            r, g, b, a = farbwert(s.get("stop-color", "#000")) or (0, 0, 0, 1)
            werte.append((r, g, b, a * _laenge(s.get("stop-opacity"), 1, 1)))
        if not werte:
            return None, 0
        gewicht = sum(w[3] for w in werte) or 1
        r, g, b = (sum(w[i] * w[3] for w in werte) / gewicht for i in range(3))
        return _hex(r, g, b), sum(w[3] for w in werte) / len(werte)

    # --- Ausschnitt und Maske -----------------------------------------------------------------------------------------

    def _ausschneiden(self, ebenen: list[Ebene], ausschnitt: ET.Element, t: Transform, tiefe: int) -> list[Ebene]:
        form = pathops.Path()
        for e in self.kinder(ausschnitt, {"fill": "#000"}, t.transform(_wandlung(ausschnitt.get("transform"))), tiefe):
            form = verknuepfen(form, e.pfad, pathops.PathOp.UNION)
        return [replace(e, pfad=verknuepfen(e.pfad, form, pathops.PathOp.INTERSECTION)) for e in ebenen]

    def _maskieren(self, ebenen: list[Ebene], maske: ET.Element, t: Transform, tiefe: int) -> list[Ebene]:
        """Eine Maske deckt nach Helligkeit: Weiß lässt alles stehen, Schwarz nimmt weg, Grau macht durchscheinend."""
        eigene_linie = self.linie
        nach_deckkraft = "alpha" in (maske.get("mask-type", "") + maske.get("style", ""))
        stufen: list[tuple[pathops.Path, float]] = []
        for e in verschmelzen(self.kinder(maske, _stil(maske, GRUND, self.klassen), t, tiefe)):
            r, g, b, _ = farbwert(e.farbe or "#000") or (0, 0, 0, 1)
            hell = 1.0 if nach_deckkraft else (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
            stufen = _uebermalen(stufen, e, hell)
        if eigene_linie:                     # Linien der Maske zählen nur, wenn das Symbol selbst keine hat
            self.linie = eigene_linie
        ergebnis = []
        for e in ebenen:
            for form, wert in stufen:
                if wert > SICHTBAR:
                    teil = verknuepfen(e.pfad, form, pathops.PathOp.INTERSECTION)
                    ergebnis.append(Ebene(teil, e.farbe, e.deckkraft * (1.0 if wert > 0.98 else wert)))
        return [e for e in ergebnis if e.pfad.bounds != LEER]


def _uebermalen(stufen: list[tuple[pathops.Path, float]], e: Ebene, hell: float) -> list[tuple[pathops.Path, float]]:
    """Malt eine Ebene über die bisherigen Helligkeiten einer Maske."""
    ergebnis, rest = [], e.pfad
    for form, wert in stufen:
        if e.deckkraft < 1:
            beide = verknuepfen(form, e.pfad, pathops.PathOp.INTERSECTION)
            if beide.bounds != LEER:
                ergebnis.append((beide, wert * (1 - e.deckkraft) + hell * e.deckkraft))
            rest = verknuepfen(rest, form, pathops.PathOp.DIFFERENCE)
        ergebnis.append((verknuepfen(form, e.pfad, pathops.PathOp.DIFFERENCE), wert))
    return [*ergebnis, (rest, hell * e.deckkraft)]


def _als_pfad(art: str, s: Mapping[str, str], kasten: tuple[float, float, float, float]) -> str:
    def z(name: str, vorgabe: float = 0) -> float:
        return _laenge(s.get(name), vorgabe, kasten[3] if name in ("y", "y1", "y2", "cy", "ry", "height") else kasten[2])

    if art == "path":
        return "" if s.get("d", "none") == "none" else s["d"]
    if art == "line":
        return f"M{z('x1')},{z('y1')} L{z('x2')},{z('y2')}"
    if art in ("polyline", "polygon"):
        p = ZAHL.findall(s.get("points", ""))
        punkte = [f"{x},{y}" for x, y in zip(p[::2], p[1::2], strict=False)]
        return "M" + " L".join(punkte) + (" Z" if art == "polygon" else "") if len(punkte) > 1 else ""
    if art in ("circle", "ellipse"):
        rx, ry = (z("r"), z("r")) if art == "circle" else (z("rx", z("ry")), z("ry", z("rx")))
        cx, cy = z("cx"), z("cy")
        return f"M{cx - rx},{cy} A{rx},{ry} 0 1 1 {cx + rx},{cy} A{rx},{ry} 0 1 1 {cx - rx},{cy} Z" if rx > 0 and ry > 0 else ""
    x, y, b, h = z("x"), z("y"), z("width"), z("height")
    if b <= 0 or h <= 0:
        return ""
    rx, ry = min(z("rx", z("ry")), b / 2), min(z("ry", z("rx")), h / 2)
    if rx <= 0 or ry <= 0:
        return f"M{x},{y} H{x + b} V{y + h} H{x} Z"
    bogen = f"A{rx},{ry} 0 0 1 "
    return (f"M{x + rx},{y} H{x + b - rx} {bogen}{x + b},{y + ry} V{y + h - ry} {bogen}{x + b - rx},{y + h} "
            f"H{x + rx} {bogen}{x},{y + h - ry} V{y + ry} {bogen}{x + rx},{y} Z")
