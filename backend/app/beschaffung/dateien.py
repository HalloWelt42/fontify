"""Liest angelieferte Schriftdateien: packt Archive aus, ordnet Dateien zu Familien, liest Lizenz und Art aus der Datei.

Aus einem Projektarchiv kommt jede Schrift oft mehrfach (variabel, einzeln, als Web-Schrift). Behalten wird je Schnitt eine."""

from __future__ import annotations

import re
import shutil
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from fontTools.ttLib import TTFont

from app.modell.schrift import Achse, Schnitt

FORMATE = {".ttf": 0, ".otf": 1, ".woff2": 2, ".woff": 3}   # die kleinere Zahl gewinnt
LIZENZNAMEN = re.compile(r"^(OFL|UFL|LICEN[CS]E|COPYING)\b.*$", re.I)
AUSGEPACKT_HOECHSTENS = 3_000_000_000
DATEIEN_HOECHSTENS = 5_000
BREITEN = {1: "Ultra Condensed", 2: "Extra Condensed", 3: "Condensed", 4: "Semi Condensed", 6: "Semi Expanded", 7: "Expanded",
           8: "Extra Expanded", 9: "Ultra Expanded"}
NORMALE_BREITE = 5
URHEBER, FAMILIE, UNTERART, VOLL, GESTALTER, LIZENZ, LIZENZADRESSE, TYPO_FAMILIE, TYPO_UNTERART = 0, 1, 2, 4, 9, 13, 14, 16, 17
# woran eine Lizenz im Text der Schriftdatei zu erkennen ist
MERKMALE = (("ofl", r"open\s*font\s*licen[cs]e|openfontlicense|scripts\.sil\.org/ofl"), ("apache", r"apache\s*licen[cs]e|apache\.org/licenses"),
            ("ufl", r"ubuntu\s*font\s*licen[cs]e"), ("mit", r"\bmit\s*licen[cs]e"), ("cc0", r"\bcc0\b|publicdomain/zero"))


class LieferungFehler(ValueError):
    """Meldung für den Nutzer."""


@dataclass
class Fund:
    """Eine Schriftdatei mit dem, was in ihr steht."""
    datei: Path
    name: str
    unterart: str
    schnitt: Schnitt
    breite: int
    achsen: list[Achse]
    gestalter: str
    lizenz: str
    art: str


@dataclass
class Lieferung:
    name: str
    funde: list[Fund]
    lizenztext: Path | None = None
    lizenz: str = field(init=False)

    def __post_init__(self) -> None:
        self.lizenz = next((f.lizenz for f in self.funde if f.lizenz), "")


def auspacken(dateien: Iterable[Path], ziel: Path) -> None:
    """Holt Schriften und Lizenztexte aus Archiven und legt einzelne Dateien daneben. Es zählt nur der Dateiname, nie der
    Weg im Archiv: So landet nichts außerhalb von `ziel`."""
    ziel.mkdir(parents=True, exist_ok=True)
    rest, nummer = AUSGEPACKT_HOECHSTENS, 0
    for datei in dateien:
        if datei.suffix.lower() != ".zip":
            nummer += 1
            shutil.copyfile(datei, _platz(ziel, nummer, datei.name))
            continue
        try:
            with zipfile.ZipFile(datei) as archiv:
                for e in archiv.infolist():
                    name = Path(e.filename).name
                    if e.is_dir() or name.startswith(".") or "__MACOSX" in e.filename or not _brauchbar(name):
                        continue
                    nummer, rest = nummer + 1, rest - e.file_size
                    if rest < 0 or nummer > DATEIEN_HOECHSTENS:
                        raise LieferungFehler(f"{datei.name} ist ausgepackt zu groß. Bitte nur die nötigen Schriften schicken.")
                    with archiv.open(e) as quelle, _platz(ziel, nummer, name).open("wb") as d:
                        shutil.copyfileobj(quelle, d, 1 << 20)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as f:
            raise LieferungFehler(f"{datei.name} lässt sich nicht auspacken.") from f


def _brauchbar(name: str) -> bool:
    return Path(name).suffix.lower() in FORMATE or bool(LIZENZNAMEN.match(name))


def _platz(ziel: Path, nummer: int, name: str) -> Path:
    ordner = ziel / f"{nummer:05d}"          # gleiche Namen aus verschiedenen Ordnern überschreiben sich so nicht
    ordner.mkdir()
    return ordner / name


def familien(ordner: Path) -> tuple[list[Lieferung], list[str]]:
    """Alle Familien in `ordner` und dazu, welche Dateien sich nicht lesen ließen."""
    funde, fehler = [], []
    texte = [d for d in sorted(ordner.glob("*/*")) if LIZENZNAMEN.match(d.name)]
    for d in sorted(ordner.glob("*/*")):
        if d.suffix.lower() not in FORMATE:
            continue
        try:
            funde.append(lesen(d))
        except Exception:                    # fremde Dateien scheitern auf jede erdenkliche Art; die übrigen zählen trotzdem
            fehler.append(d.name)
    je_name: dict[str, list[Fund]] = {}
    for f in funde:
        zusatz = BREITEN.get(f.breite, "") if not f.achsen else ""
        voll = f.name if not zusatz or _enthaelt_breite(f.name) else f"{f.name} {zusatz}"
        je_name.setdefault(voll, []).append(f)
    return [Lieferung(n, _auswahl(fs), texte[0] if texte else None) for n, fs in sorted(je_name.items())], fehler


def _enthaelt_breite(name: str) -> bool:
    return re.search(r"condensed|narrow|expanded|extended|wide|compressed", name, re.I) is not None


def _auswahl(funde: list[Fund]) -> list[Fund]:
    """Variabel vor einzeln, wenn alle Richtungen da sind; je Schnitt das beste Format."""
    variabel = [f for f in funde if any(a.name == "wght" for a in f.achsen)]
    einzeln = [f for f in funde if not f.achsen]
    if variabel and {f.schnitt.stil for f in variabel} >= {f.schnitt.stil for f in einzeln}:
        beste: dict[tuple[object, ...], Fund] = {}
        for f in sorted(variabel, key=lambda f: (FORMATE[f.datei.suffix.lower()], -len(f.achsen))):
            beste.setdefault((f.schnitt.stil,), f)
    else:
        beste = {}
        for f in sorted(einzeln or funde, key=lambda f: FORMATE[f.datei.suffix.lower()]):
            beste.setdefault((f.schnitt.stil, f.schnitt.staerke, f.unterart.casefold()), f)
    # Bei gleicher Stärke steht das echte Kursiv vor dem nur schräg gestellten Schnitt
    return sorted(beste.values(), key=lambda f: (f.schnitt.stil != "normal", f.schnitt.staerke, "oblique" in f.unterart.casefold(), f.unterart))


def lesen(datei: Path) -> Fund:
    with TTFont(datei, lazy=True) as schrift:
        if not schrift.getBestCmap():
            raise LieferungFehler(f"{datei.name} enthält keine Zeichen.")
        n = schrift["name"].getDebugName
        name = (n(TYPO_FAMILIE) or n(FAMILIE) or datei.stem).strip()
        os2, kopf = schrift["OS/2"], schrift["head"]
        unterart = (n(TYPO_UNTERART) or n(UNTERART) or "").strip()
        schraeg = bool(kopf.macStyle & 2 or os2.fsSelection & 1 or re.search(r"italic|oblique", unterart, re.I))
        achsen = [Achse(name=a.axisTag, von=a.minValue, bis=a.maxValue) for a in schrift["fvar"].axes] if "fvar" in schrift else []
        return Fund(datei, name, unterart,
                    Schnitt(datei="", stil="italic" if schraeg else "normal", staerke=max(1, min(1000, int(os2.usWeightClass))),
                            voller_name=(n(VOLL) or name).strip(), urheber=(n(URHEBER) or "").strip()),
                    int(os2.usWidthClass) or NORMALE_BREITE, achsen, (n(GESTALTER) or "").strip(),
                    lizenz_erkennen(f"{n(LIZENZ) or ''} {n(LIZENZADRESSE) or ''}"), _art(schrift, name))


def lizenz_erkennen(text: str) -> str:
    return next((k for k, muster in MERKMALE if re.search(muster, text, re.I)), "")


def _art(schrift: TTFont, name: str) -> str:
    """Die Schreibweise der Sammlung (SANS_SERIF ...), geschätzt aus den Kennwerten der Datei."""
    p = schrift["OS/2"].panose
    if ("post" in schrift and schrift["post"].isFixedPitch) or re.search(r"\b(mono|code)\b", name, re.I):
        return "MONOSPACE"
    if p.bFamilyType in (3, 4):
        return "HANDWRITING" if p.bFamilyType == 3 else "DISPLAY"
    if re.search(r"\bsans\b", name, re.I):
        return "SANS_SERIF"
    return "SERIF" if re.search(r"\b(serif|slab)\b", name, re.I) or 2 <= p.bSerifStyle <= 10 else "SANS_SERIF"


def ablegen(fund: Fund, ziel: Path, vergeben: set[str]) -> Schnitt:
    """Schreibt die Datei nach `ziel`. TTF und OTF bleiben unverändert, Web-Schriften werden in ihr Grundformat ausgepackt."""
    stamm = re.sub(r"[^A-Za-z0-9._-]+", "-", fund.datei.stem).strip("-.") or "schrift"
    endung = fund.datei.suffix.lower()
    if endung in (".woff", ".woff2"):
        with TTFont(fund.datei) as schrift:
            endung = ".otf" if schrift.sfntVersion == "OTTO" else ".ttf"
            name = _frei(stamm, endung, vergeben)
            schrift.flavor = None
            schrift.save(ziel / name)
    else:
        name = _frei(stamm, endung, vergeben)
        shutil.copyfile(fund.datei, ziel / name)
    return fund.schnitt.model_copy(update={"datei": name, "groesse": (ziel / name).stat().st_size})


def _frei(stamm: str, endung: str, vergeben: set[str]) -> str:
    name, i = stamm + endung, 2
    while name.casefold() in vergeben:
        name, i = f"{stamm}-{i}{endung}", i + 1
    vergeben.add(name.casefold())
    return name
