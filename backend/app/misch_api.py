"""Die geschützte Schnittstelle zu den eigenen Schriften der Werkstatt."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from appkern.app import Geruest
from appkern.auftraege import Auftrag

from app.ablauf.katalogdienst import SchriftUnbekannt
from app.ablauf.mischdienst import ErsatzFuer, Mischdienst, MischungKurz, MischungSicht
from app.ablauf.schriftsaetze import SatzFehler, SatzUnbekannt
from app.ausgabe.css import kennwort
from app.modell.mischung import STAERKEN_HOECHSTENS, TEILE_HOECHSTENS, Name, Staerke, Teil, Zeichensaetze
from app.modell.zeichensaetze import GRUPPEN
from app.rechte import zugang
from app.werkstatt.schriftmischer import MischFehler

PROBE_HOECHSTENS = 1500


class MischungNeu(BaseModel):
    name: Name
    familie: str                             # Kennung der Grundschrift


class MischungAenderung(BaseModel):
    name: Name | None = None
    teile: list[Teil] | None = Field(None, min_length=1, max_length=TEILE_HOECHSTENS)
    staerken: list[Staerke] | None = Field(None, max_length=STAERKEN_HOECHSTENS)
    kursiv: bool | None = None
    zeichen: Zeichensaetze | None = None


class Zeichengruppe(BaseModel):
    id: str
    name: str


@asynccontextmanager
async def meldungen() -> AsyncIterator[None]:
    try:
        yield
    except (SatzUnbekannt, SchriftUnbekannt) as f:
        raise HTTPException(404, str(f)) from f
    except (SatzFehler, MischFehler) as f:
        raise HTTPException(422, str(f)) from f


def router(geruest: Geruest, mischer: Mischdienst) -> APIRouter:
    r = APIRouter(prefix="/api/v1", dependencies=[zugang(geruest)], tags=["Werkstatt"])
    person = Depends(geruest.wer)
    ausgang = geruest.daten / "ausgang"      # fertige Pakete, bis sie abgeholt sind

    @r.get("/zeichengruppen")
    async def gruppen() -> list[Zeichengruppe]:
        """Was sich aus einer Schrift in eine andere holen lässt."""
        return [Zeichengruppe(id=k, name=n) for k, (n, _) in GRUPPEN.items()]

    @r.get("/mischungen")
    async def alle() -> list[MischungKurz]:
        return await mischer.uebersicht()

    @r.post("/mischungen", status_code=201)
    async def anlegen(neu: MischungNeu) -> MischungSicht:
        """Eine eigene Schrift beginnen. Sie steht erst nach dem Bauen im Katalog."""
        async with meldungen():
            return await mischer.anlegen(neu.name, neu.familie)

    @r.get("/mischungen/{mischung}")
    async def eine(mischung: str) -> MischungSicht:
        async with meldungen():
            return await mischer.ansicht(mischung)

    @r.patch("/mischungen/{mischung}")
    async def aendern(mischung: str, neu: MischungAenderung) -> MischungSicht:
        """Der erste Teil ist die Grundschrift. Ohne Stärken bleibt eine einzelne variable Schrift variabel."""
        async with meldungen():
            return await mischer.aendern(mischung, neu.model_dump(exclude_none=True))

    @r.delete("/mischungen/{mischung}", status_code=204)
    async def loeschen(mischung: str) -> None:
        """Löscht den Plan; eine schon gebaute Schrift bleibt im Katalog."""
        await mischer.loeschen(mischung)

    @r.get("/mischungen/{mischung}/probe.woff2")
    async def probe(mischung: str, text: Annotated[str, Query(min_length=1, max_length=PROBE_HOECHSTENS)],
                    staerke: Annotated[int, Query(ge=1, le=1000)] = 400, kursiv: bool = False) -> Response:
        """Die Schrift nach heutigem Plan, nur mit den Zeichen von `text`."""
        async with meldungen():
            return Response(await mischer.probe(mischung, staerke, kursiv, text), media_type="font/woff2", headers={"Cache-Control": "no-store"})

    @r.get("/mischungen/{mischung}/ersatz")
    async def ersatz(mischung: str) -> list[ErsatzFuer]:
        async with meldungen():
            return await mischer.ersatz(mischung)

    @r.post("/mischungen/{mischung}/bauen", status_code=201)
    async def bauen(mischung: str, wer: str = person) -> Auftrag:
        """Baut alle Schnitte und stellt die Schrift in den Katalog. Eine frühere Fassung wird ersetzt, ihre Adressen bleiben."""
        async with meldungen():
            return await mischer.bauen_beginnen(mischung, von=wer)

    @r.get("/mischungen/{mischung}/umrisse")
    async def umrisse(mischung: str) -> FileResponse:
        """Die Umrisse der gebauten Schrift als UFO, dem offenen Format zum Bearbeiten in Schriftenprogrammen."""
        ausgang.mkdir(exist_ok=True)
        ziel = ausgang / f"{uuid.uuid4().hex}.zip"
        try:
            async with meldungen():
                name = await mischer.umrisse(mischung, ziel)
        except BaseException:
            ziel.unlink(missing_ok=True)
            raise
        return FileResponse(ziel, media_type="application/zip", filename=f"{kennwort(name)}-ufo.zip",
                            background=BackgroundTask(ziel.unlink, missing_ok=True))

    return r
