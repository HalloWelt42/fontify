"""Baut eine kleine Schriftensammlung aus selbst erzeugten Schriften und stellt die Zahlenquellen nach."""

import asyncio
import json
from pathlib import Path

import httpx
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from app.sammlung import nutzung

LATEIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyzÄÖÜäöüß0123456789 .,"
ANGABEN = """name: "{name}"
designer: "{gestalter}"
license: "OFL"
category: "{art}"
date_added: "2024-01-01"
fonts {{
  name: "{name}"
  style: "normal"
  weight: 400
  filename: "{datei}"
  full_name: "{name} Regular"
  copyright: "Testschrift"
}}
"""


def schrift(datei: Path, name: str, zeichen: str, *, art: str = "Regular", staerke: int = 400, breite: int = 5, lizenz: str = "Testlizenz", achse: bool = False) -> None:
    stift = TTGlyphPen(None)
    for ecke, zug in (((50, 0), stift.moveTo), ((50, 500), stift.lineTo), ((450, 500), stift.lineTo), ((450, 0), stift.lineTo)):
        zug(ecke)
    stift.closePath()
    kasten = stift.glyph()
    namen = {ord(c): f"z{ord(c)}" for c in zeichen}
    alle = [".notdef", *namen.values()]
    b = FontBuilder(1000, isTTF=True)
    b.setupGlyphOrder(alle)
    b.setupCharacterMap(namen)
    b.setupGlyf(dict.fromkeys(alle, kasten))
    b.setupHorizontalMetrics(dict.fromkeys(alle, (500, 50)))
    b.setupHorizontalHeader(ascent=800, descent=-200)
    b.setupNameTable({"familyName": name, "styleName": art, "licenseDescription": lizenz})
    b.setupOS2(usWeightClass=staerke, usWidthClass=breite, sxHeight=500)
    b.setupPost()
    if achse:
        b.setupFvar([("wght", 100, 400, 900, "Weight")], [])
        b.setupGvar({})
    b.save(datei)


def familie(wurzel: Path, ordner: str, name: str, art: str, gestalter: str, zeichen: str = LATEIN) -> None:
    ziel = wurzel / "ofl" / ordner
    ziel.mkdir(parents=True)
    datei = f"{ordner}.ttf"
    schrift(ziel / datei, name, zeichen)
    (ziel / "METADATA.pb").write_text(ANGABEN.format(name=name, gestalter=gestalter, art=art, datei=datei), encoding="utf-8")
    (ziel / "OFL.txt").write_text("Testlizenz im Wortlaut", encoding="utf-8")


def sammlung(wurzel: Path) -> Path:
    familie(wurzel, "testhand", "Test Hand", "HANDWRITING", "Erika Beispiel")
    familie(wurzel, "testgrotesk", "Test Grotesk", "SANS_SERIF", "Max Muster", LATEIN + "ẞ")
    familie(wurzel, "testgross", "Test Gross", "SERIF", "Max Muster", LATEIN + "".join(map(chr, range(0x4E00, 0x4E00 + 1500))))
    stichworte = wurzel / "tags" / "all"
    stichworte.mkdir(parents=True)
    (stichworte / "families.csv").write_text("Test Hand,,/Expressive/Playful,90\nTest Grotesk,,/Expressive/Calm,80\n", encoding="utf-8")
    return wurzel


def quellen(request: httpx.Request) -> httpx.Response:
    """Test Grotesk ist beliebter, Test Hand verbreiteter; zu Test Gross gibt es keine Zahlen."""
    fuellung = [f"Fremd {i}" for i in range(nutzung.MINDESTENS)]
    if str(request.url) == nutzung.DOWNLOADS:
        zahlen = {"test-grotesk": 9000, "test-hand": 10, "test-gross": 0, **{nutzung.schluessel(f): 1 for f in fuellung}}
        return httpx.Response(200, json={k: {"total": {"npmDownloadMonthly": z}} for k, z in zahlen.items()})
    if str(request.url) == nutzung.ABRUFE:
        liste = [{"family": f, "viewsByDateRange": {"year": {"views": z}}}
                 for f, z in [("Test Hand", 700), ("Test Grotesk", 600), *((f, 1) for f in fuellung)]]
        return httpx.Response(200, text=nutzung.VORSATZ + "\n" + json.dumps(liste))
    return httpx.Response(404)


async def warten(client: httpx.AsyncClient, art: str | None = None) -> list[dict]:
    """Wartet, bis alle Aufträge (oder die einer Art) zu Ende sind, und liefert sie, die neuesten zuerst."""
    for _ in range(1200):
        alle = (await client.get("/api/v1/auftraege")).json()["eintraege"]
        gesucht = [a for a in alle if art in (None, a["art"])]
        if gesucht and all(a["zustand"] in ("fertig", "fehler", "abgebrochen") for a in gesucht):
            return gesucht
        await asyncio.sleep(0.05)
    raise AssertionError(f"Aufträge wurden nicht fertig: {alle}")
