"""Die offene Auslieferung im eigenen Netz: Schriftdateien, CSS, Vorschau und Lizenztext, ohne Anmeldung, nur lesend.

Jede Seite darf diese Adressen einbinden, deshalb erlauben sie fremde Herkunft."""

from __future__ import annotations

import asyncio
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.ablauf.katalogdienst import Katalogdienst, SchriftUnbekannt
from app.ausgabe import css, webschrift
from app.modell.lizenz import lizenzen
from app.modell.schrift import Familie

FREMDE_HERKUNFT = {"Access-Control-Allow-Origin": "*"}
FUER_IMMER = {**FREMDE_HERKUNFT, "Cache-Control": "public, max-age=31536000, immutable"}
NACHFRAGEN = {**FREMDE_HERKUNFT, "Cache-Control": "no-cache"}
LIZENZDATEIEN = ("OFL.txt", "UFL.txt", "LICENSE.txt", "LICENCE.txt")
TEXT_HOECHSTENS = 300
WOFF2 = "font/woff2"
DATEITYPEN = {".ttf": "font/ttf", ".otf": "font/otf"}


class Adressen(BaseModel):
    css: str
    vorschau: str
    lizenztext: str
    dateien: dict[str, str]


def adressen(familie: Familie) -> Adressen:
    k = familie.kennung
    return Adressen(css=f"/css/{k}.css", vorschau=f"/vorschau/{k}.woff2", lizenztext=f"/lizenz/{k}",
                    dateien={s.datei: f"/datei/{k}/{quote(s.datei)}" for s in familie.schnitte})


def router(dienst: Katalogdienst, webschriften: webschrift.Webschriften) -> APIRouter:
    r = APIRouter(tags=["Auslieferung"])
    alle_lizenzen = lizenzen()

    def familie(quelle: str, ordner: str) -> Familie:
        try:
            return dienst.familie(f"{quelle}/{ordner}")
        except SchriftUnbekannt as f:
            raise HTTPException(404, str(f)) from f

    def datei(quelle: str, ordner: str, name: str) -> Path:
        try:
            weg = dienst.datei(f"{quelle}/{ordner}", name)
        except SchriftUnbekannt as f:
            raise HTTPException(404, str(f)) from f
        if not weg.is_file():
            raise HTTPException(503, "Die Schriftensammlung ist gerade nicht erreichbar.")
        return weg

    @r.get("/datei/{quelle}/{ordner}/{name}")
    async def original(quelle: str, ordner: str, name: str) -> FileResponse:
        """Die unveränderte Originaldatei."""
        weg = datei(quelle, ordner, name)
        return FileResponse(weg, media_type=DATEITYPEN[weg.suffix.lower()], headers=NACHFRAGEN)

    @r.get("/css/{quelle}/{ordner}.css")
    async def einbinden(quelle: str, ordner: str) -> Response:
        """Alle Schnitte einer Familie als CSS; der Browser lädt davon nur, was die Seite braucht."""
        f = familie(quelle, ordner)
        wege = [(s, datei(quelle, ordner, s.datei)) for s in f.schnitte]

        def schreiben() -> str:
            regeln = [css.regel(f, s, t, f"/web/{f.kennung}/{quote(s.datei)}/{webschrift.abdruck(weg)}/{t.name}.woff2")
                      for s, weg in wege for t in webschrift.teile(weg)]
            return css.kopf(f, alle_lizenzen[f.lizenz].name) + "".join(regeln)
        return Response(await asyncio.to_thread(schreiben), media_type="text/css", headers=NACHFRAGEN)

    @r.get("/web/{quelle}/{ordner}/{name}/{abdruck}/{teil}.woff2")
    async def web(quelle: str, ordner: str, name: str, abdruck: str, teil: str) -> FileResponse:
        """Ein Stück als Web-Schrift. Mit einem alten Abdruck kommt die heutige Datei, aber nicht für immer."""
        weg = datei(quelle, ordner, name)
        fertig = await webschriften.teil(weg, teil)
        if fertig is None:
            raise HTTPException(404, f"Das Stück {teil} gibt es nicht.")
        return FileResponse(fertig, media_type=WOFF2, headers=FUER_IMMER if abdruck == webschrift.abdruck(weg) else NACHFRAGEN)

    @r.get("/vorschau/{quelle}/{ordner}.woff2")
    async def vorschau(quelle: str, ordner: str, text: str = Query("", max_length=TEXT_HOECHSTENS)) -> FileResponse:
        """Kleine Schrift für eine Probezeile: Grundzeichen und die Zeichen von `text`, Achsen bleiben verstellbar."""
        grund = familie(quelle, ordner).grundschnitt
        fertig = await webschriften.vorschau(datei(quelle, ordner, grund.datei), text)
        return FileResponse(fertig, media_type=WOFF2, headers=NACHFRAGEN)

    @r.get("/lizenz/{quelle}/{ordner}")
    async def lizenztext(quelle: str, ordner: str) -> FileResponse:
        """Der Originaltext der Lizenz, wie er bei der Schrift liegt."""
        f = familie(quelle, ordner)
        weg = datei(quelle, ordner, f.grundschnitt.datei).parent
        for name in LIZENZDATEIEN:
            if (weg / name).is_file():
                return FileResponse(weg / name, media_type="text/plain; charset=utf-8", headers=NACHFRAGEN)
        lizenz = alle_lizenzen[f.lizenz]
        raise HTTPException(404, f"Bei {f.name} liegt kein Lizenztext. Es gilt {lizenz.name}: {lizenz.adresse}")

    return r
