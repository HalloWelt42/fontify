"""Die geschützte Schnittstelle zu den Updates: nachsehen, vergleichen, festhalten, übernehmen."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, HTTPException

from appkern.app import Geruest
from appkern.auftraege import Auftrag

from app.ablauf.katalogdienst import SchriftUnbekannt
from app.ablauf.updatedienst import Neuerungsblick, Updatedienst, Updates
from app.beschaffung.neuerungen import NeuerungFehler
from app.rechte import zugang


@asynccontextmanager
async def meldungen() -> AsyncIterator[None]:
    try:
        yield
    except SchriftUnbekannt as f:
        raise HTTPException(404, str(f)) from f
    except NeuerungFehler as f:
        raise HTTPException(409, str(f)) from f


def router(geruest: Geruest, dienst: Updatedienst) -> APIRouter:
    r = APIRouter(prefix="/api/v1", dependencies=[zugang(geruest)], tags=["Updates"])
    person = Depends(geruest.wer)

    @r.get("/updates")
    async def updates() -> Updates:
        """Was sich in der Sammlung und beim Symbolpaket geändert hat, nach dem letzten Nachsehen."""
        return await dienst.sicht()

    @r.post("/updates/nachsehen", status_code=201)
    async def nachsehen(wer: str = person) -> Auftrag:
        return await dienst.nachsehen_beginnen(von=wer)

    @r.post("/updates/uebernehmen", status_code=201)
    async def uebernehmen(wer: str = person) -> Auftrag:
        """Bringt die Sammlung auf den neuen Stand. Festgehaltene Schriften bleiben, wie sie sind."""
        async with meldungen():
            return await dienst.uebernehmen_beginnen(von=wer)

    @r.get("/updates/{quelle}/{ordner}")
    async def blick(quelle: str, ordner: str) -> Neuerungsblick:
        """Bisherige und neue Fassung einer Schrift im Vergleich."""
        async with meldungen():
            return await dienst.blick(f"{quelle}/{ordner}")

    @r.put("/updates/{quelle}/{ordner}/festgehalten", status_code=204)
    async def festhalten(quelle: str, ordner: str) -> None:
        """Die Schrift behält ihre bisherige Fassung, auch nach dem Update."""
        async with meldungen():
            await dienst.festhalten(f"{quelle}/{ordner}")

    @r.delete("/updates/{quelle}/{ordner}/festgehalten")
    async def loesen(quelle: str, ordner: str, wer: str = person) -> Auftrag | None:
        """Die Schrift folgt wieder der Sammlung. Wo dort schon eine neuere Fassung liegt, beginnt das Einlesen."""
        async with meldungen():
            return await asyncio.shield(dienst.loesen(f"{quelle}/{ordner}", von=wer))

    return r
