"""Packt Schriften zum Mitnehmen: für Webseiten (WOFF2 mit CSS und Musterblatt), für den Rechner (Originaldateien) oder beides.
Jedes Paket enthält die Liste der Urheber und die Lizenztexte."""

from __future__ import annotations

import zipfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Literal

from app.modell.lizenz import lizenzen
from app.modell.schrift import Familie, Rolle

from . import css
from .aufteilung import GANZ, Teil
from .webschrift import Webschriften
from .zuschnitt import Stueck, Zuschnitt, dateistamm, stuecke

Paketart = Literal["web", "desktop", "komplett"]
LESBAR = 0o644                               # Rechte im Archiv: Ein Webserver muss die ausgepackten Dateien lesen dürfen
LIZENZDATEIEN = ("OFL.txt", "UFL.txt", "LICENSE.txt", "LICENCE.txt", "LIZENZ.txt")


@dataclass
class Posten:
    """Eine Familie im Paket und der Ordner mit ihren Dateien."""
    familie: Familie
    ordner: Path
    zuschnitt: Zuschnitt


@dataclass
class Web:
    """Eine fertige Web-Datei des Pakets."""
    posten: Posten
    stueck: Stueck
    datei: Path
    name: str


async def web_dateien(posten: Iterable[Posten], webschriften: Webschriften) -> list[Web]:
    ergebnis, vergeben = [], set[str]()
    for p in posten:
        zeichen = p.zuschnitt.unicodes()
        for s in stuecke(p.familie, p.zuschnitt):
            quelle = p.ordner / s.schnitt.datei
            staerke = None if s.von is None or s.bis is None else (s.von, s.bis)
            fertig = await webschriften.zuschnitt(quelle, staerke, zeichen)
            ergebnis.append(Web(p, s, fertig, _frei(dateistamm(s, quelle), ".woff2", vergeben)))
    return ergebnis


def packen(ziel: Path, name: str, posten: Sequence[Posten], art: Paketart, web: Sequence[Web], rollen: Sequence[tuple[Rolle, Familie]] = ()) -> None:
    k = css.kennwort(name)
    with zipfile.ZipFile(ziel, "w") as z:
        def text(weg: str, inhalt: str) -> None:
            _schreiben(z, f"{k}/{weg}", inhalt.encode(), zipfile.ZIP_DEFLATED)

        text("LIZENZEN.txt", lizenzliste(name, posten, art))
        for p in posten:
            if inhalt := lizenztext(p):
                text(f"lizenzen/{css.kennwort(p.familie.name)}.txt", inhalt)
        if art != "desktop":
            vorsatz = "web/" if art == "komplett" else ""
            regeln = "".join(css.regel(w.posten.familie, w.stueck.schnitt, Teil(GANZ, ()), f"schriften/{w.name}", _staerke(w)) for w in web)
            text(f"{vorsatz}{k}.css", regeln + css.rollen(rollen))
            text(f"{vorsatz}musterblatt.html", musterblatt(name, k, posten, rollen))
            for w in web:                    # WOFF2 ist schon gepackt
                _schreiben(z, f"{k}/{vorsatz}schriften/{w.name}", w.datei.read_bytes(), zipfile.ZIP_STORED)
        if art != "web":
            vorsatz, vergeben = "desktop/" if art == "komplett" else "", set[str]()
            for p in posten:
                for s in {s.schnitt.datei: s for s in stuecke(p.familie, p.zuschnitt)}.values():
                    datei = p.ordner / s.schnitt.datei
                    _schreiben(z, f"{k}/{vorsatz}{_frei(datei.stem, datei.suffix, vergeben)}", datei.read_bytes(), zipfile.ZIP_DEFLATED)


def _staerke(w: Web) -> str:
    s = w.stueck
    if s.von is None or s.bis is None:
        return ""
    return css.zahl(s.von) if s.von == s.bis else f"{css.zahl(s.von)} {css.zahl(s.bis)}"


def _schreiben(z: zipfile.ZipFile, weg: str, inhalt: bytes, art: int) -> None:
    e = zipfile.ZipInfo(weg, datetime.now().timetuple()[:6])
    e.external_attr = LESBAR << 16
    z.writestr(e, inhalt, art)


def _frei(stamm: str, endung: str, vergeben: set[str]) -> str:
    name, i = stamm + endung, 2
    while name.casefold() in vergeben:
        name, i = f"{stamm}-{i}{endung}", i + 1
    vergeben.add(name.casefold())
    return name


def lizenztext(p: Posten) -> str:
    """Der Text, der bei der Schrift liegt, sonst der allgemeine Wortlaut der Lizenz."""
    for name in LIZENZDATEIEN:
        if (p.ordner / name).is_file():
            return (p.ordner / name).read_text(encoding="utf-8", errors="replace")
    return lizenzen()[p.familie.lizenz].volltext()


def lizenzliste(name: str, posten: Sequence[Posten], art: Paketart) -> str:
    zeilen = [name, "=" * len(name)]
    for p in posten:
        f, lizenz = p.familie, lizenzen()[p.familie.lizenz]
        zeilen += ["", f.name, "-" * len(f.name)]
        zeilen += [f"Gestalter: {f.gestalter}"] if f.gestalter else []
        zeilen += [f"Lizenz: {lizenz.name}" + (f" ({lizenz.adresse})" if lizenz.adresse else "")]
        zeilen += list(dict.fromkeys(s.urheber for s in f.schnitte if s.urheber))
        zeilen += [f"- {b}" for b in lizenz.de.bedingungen]
        if art != "desktop" and (p.zuschnitt.staerke or p.zuschnitt.unicodes() is not None):
            zeilen.append("Für das Web zugeschnitten: Das Paket enthält nur ausgewählte Stärken oder Zeichen.")
    return "\n".join([*zeilen, "", "Die vollständigen Lizenztexte liegen im Ordner lizenzen."]) + "\n"


BLATT = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titel}</title>
<link rel="stylesheet" href="{css}.css">
<style>
:root {{ color-scheme: light dark; }}
body {{ font: 17px/1.4 system-ui, sans-serif; margin: 24px; }}
section {{ margin: 0 0 36px; }}
h2 {{ font-size: 17px; font-weight: 600; margin: 0 0 6px; }}
p {{ font-size: 34px; line-height: 1.3; margin: 0; overflow-wrap: anywhere; }}
</style>
</head>
<body>
<h1>{titel}</h1>
{teile}</body>
</html>
"""


def musterblatt(name: str, stamm: str, posten: Sequence[Posten], rollen: Sequence[tuple[Rolle, Familie]]) -> str:
    probe = "Zwölf Boxkämpfer jagen Viktor quer über den Deich 0123456789"
    zeilen = [(f"{r.name}: {f.name}", f.name, r.staerke) for r, f in rollen] or \
        [(f"{p.familie.name} {w}", p.familie.name, w) for p in posten for w in p.zuschnitt.staerke or sorted({s.staerke for s in p.familie.schnitte})]
    teile = "".join(f"<section><h2>{escape(t)}</h2><p style=\"font-family: '{escape(f, quote=True)}'; font-weight: {w}\">{probe}</p></section>\n"
                    for t, f, w in zeilen)
    return BLATT.format(titel=escape(name), css=stamm, teile=teile)
