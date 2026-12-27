"""Packt einen Schriftsatz zum Mitnehmen: als Icon-Font, als einzelne SVG oder als Sprite. Jedes Paket enthält die Liste der
Urheber und die Lizenztexte."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime
from html import escape
from typing import Literal

from app.modell.lizenz import lizenzen
from app.modell.symbol import RASTER, Schriftsatz, Zeichen

from .bearbeitung import Fertig, bearbeiten
from .lizenzpruefung import pruefen
from .schriftbau import bauen, css, einbindung

Paketart = Literal["schrift", "svg", "sprite"]
LESBAR = 0o644                               # Rechte im Archiv: Ein Webserver muss die ausgepackten Dateien lesen dürfen


def packen(satz: Schriftsatz, art: Paketart) -> bytes:
    dateien: dict[str, str | bytes] = {"LIZENZEN.txt": lizenzliste(satz)}
    for k in dict.fromkeys(z.lizenz for z in satz.zeichen):
        if text := lizenzen()[k].volltext():
            dateien[f"lizenzen/{lizenzen()[k].spdx}.txt"] = text
    v = satz.vorsilbe
    if art == "schrift":
        bau = bauen(satz)
        dateien |= {f"{v}.woff2": bau.woff2, f"{v}.ttf": bau.ttf, f"{v}.css": css(satz, f"{v}.woff2"), "musterblatt.html": musterblatt(satz)}
    else:
        fertig = {z.id: bearbeiten(z.svg, z.bearbeitung) for z in satz.zeichen}
        if art == "svg":
            dateien |= {f"svg/{z.name}.svg": fertig[z.id].svg() for z in satz.zeichen}
        else:
            dateien |= {f"{v}.svg": sprite(satz, fertig), "musterblatt.html": sprite_muster(satz, fertig)}
    ziel = io.BytesIO()
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        for name, inhalt in dateien.items():
            eintrag = zipfile.ZipInfo(f"{v}/{name}", datetime.now().timetuple()[:6])
            eintrag.external_attr = LESBAR << 16
            z.writestr(eintrag, inhalt, zipfile.ZIP_DEFLATED)
    return ziel.getvalue()


def lizenzliste(satz: Schriftsatz) -> str:
    p, alle = pruefen(satz.zeichen), lizenzen()
    zeilen = [satz.name, "=" * len(satz.name), ""]
    zeilen += [f"Dieses Werk steht als Ganzes unter {p.name}.", alle[p.lizenz].adresse] if p.lizenz else \
        ["Jedes Symbol behält seine eigene Lizenz."]
    if not p.kommerziell:
        zeilen.append("Mindestens eine Lizenz erlaubt nur die nicht kommerzielle Nutzung.")
    if p.konflikte:
        zeilen += ["", "ACHTUNG, diese Lizenzen vertragen sich nicht:", *(f"- {k.grund}" for k in p.konflikte)]
    gruppen: dict[tuple[str, str, str, str], list[Zeichen]] = {}
    for z in satz.zeichen:
        gruppen.setdefault((z.satz_name or "Eigene Symbole", z.urheber, z.urheber_adresse, z.lizenz), []).append(z)
    for (name, urheber, adresse, k), zeichen in sorted(gruppen.items()):
        zeilen += ["", name, "-" * len(name)]
        zeilen += [f"Urheber: {urheber}" + (f" ({adresse})" if adresse else "")] if urheber else []
        zeilen += [f"Lizenz: {alle[k].name}" + (f" ({alle[k].adresse})" if alle[k].adresse else "")]
        zeilen += [f"Symbole: {', '.join(z.name + (' (verändert)' if veraendert(z) else '') for z in zeichen)}"]
    zeilen += ["", "Für die Ausgabe wurden alle Symbole in Umrisse umgerechnet und auf ein gemeinsames Raster gebracht.",
               "Die vollständigen Lizenztexte liegen im Ordner lizenzen."]
    return "\n".join(zeilen) + "\n"


def veraendert(z: Zeichen) -> bool:
    return z.bearbeitung != type(z.bearbeitung)()


def sprite(satz: Schriftsatz, fertig: dict[str, Fertig]) -> str:
    teile = "".join(f'<symbol id="{z.name}" viewBox="0 0 {RASTER} {RASTER}">{_inhalt(fertig[z.id].svg())}</symbol>\n' for z in satz.zeichen)
    return f'<svg xmlns="http://www.w3.org/2000/svg">\n{teile}</svg>\n'


def _inhalt(svg: str) -> str:
    return re.sub(r"^<svg[^>]*>|</svg>$", "", svg)


BLATT = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titel}</title>
{kopf}<style>
:root {{ color-scheme: light dark; }}
body {{ font: 17px/1.4 system-ui, sans-serif; margin: 24px; }}
ul {{ list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 24px 12px; }}
li {{ display: grid; justify-items: center; gap: 8px; min-width: 0; }}
li > :first-child {{ font-size: 48px; width: 48px; height: 48px; }}
code {{ font-size: 15px; overflow-wrap: anywhere; text-align: center; }}
</style>
</head>
<body>
<h1>{titel}</h1>
<ul>
{liste}</ul>
</body>
</html>
"""


def musterblatt(satz: Schriftsatz) -> str:
    liste = "".join(f"<li>{einbindung(satz, z)}<span>{escape(z.name)}</span><code>U+{z.zeichen:04X}</code></li>\n" for z in satz.zeichen)
    return BLATT.format(titel=escape(satz.name), kopf=f'<link rel="stylesheet" href="{satz.vorsilbe}.css">\n', liste=liste)


def sprite_muster(satz: Schriftsatz, fertig: dict[str, Fertig]) -> str:
    """Das Sprite steht mit in der Seite: Aus einer lokal geöffneten Seite lässt ein Browser keine zweite Datei nachladen."""
    liste = "".join(f'<li><svg fill="currentColor"><use href="#{z.name}"/></svg><span>{escape(z.name)}</span>'
                    f"<code>{escape(f'<svg><use href="{satz.vorsilbe}.svg#{z.name}"/></svg>')}</code></li>\n" for z in satz.zeichen)
    blatt = BLATT.format(titel=escape(satz.name), kopf="", liste=liste)
    return blatt.replace("<body>\n", f"<body>\n<div hidden>{sprite(satz, fertig)}</div>\n", 1)
