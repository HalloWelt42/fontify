"""Die geschützte Schnittstelle zu Symbolen und Werkstatt."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from appkern.app import Geruest
from appkern.auftraege import Auftrag

from app.ablauf.schriftsaetze import SatzFehler, SatzUnbekannt
from app.ablauf.semantikdienst import Semantikdienst
from app.ablauf.symboldienst import Paketstand, SetSicht, Symboldienst, SymbolUnbekannt
from app.ablauf.werkstattdienst import Ersatz, SatzKurz, SatzSicht, Werkstatt
from app.modell.lizenz import Lizenz, lizenzen
from app.modell.symbol import Bearbeitung, Symbol, Symbolset
from app.rechte import zugang
from app.symbole.ordnung import ordnung
from app.symbole.suche import Symbolanfrage, Symbolergebnis
from app.werkstatt.pakete import Paketart

SVG_HOECHSTENS = 1_000_000
JE_AUFNAHME = 500


class Setliste(BaseModel):
    gruppen: dict[str, str]
    sets: list[SetSicht]


class SymbolSicht(BaseModel):
    symbol: Symbol
    satz: Symbolset
    lizenz: Lizenz
    adresse: str


class SatzNeu(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"\S")


class SatzAenderung(SatzNeu):
    vorsilbe: str | None = Field(None, max_length=60)


class Aufnahme(BaseModel):
    symbole: list[str] = Field(min_length=1, max_length=JE_AUFNAHME)


class EigenesSvg(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    svg: str = Field(min_length=1, max_length=SVG_HOECHSTENS)
    lizenz: str = "eigen"
    urheber: str = Field("", max_length=200)


class Zeichenaenderung(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    suchworte: str | None = Field(None, max_length=300)
    bearbeitung: Bearbeitung | None = None


class Tausch(BaseModel):
    symbol: str


@asynccontextmanager
async def meldungen() -> AsyncIterator[None]:
    """Fehler der Abläufe als Antworten mit verständlichem Text."""
    try:
        yield
    except (SymbolUnbekannt, SatzUnbekannt) as f:
        raise HTTPException(404, str(f)) from f
    except SatzFehler as f:
        raise HTTPException(422, str(f)) from f


def router(geruest: Geruest, dienst: Symboldienst, werkstatt: Werkstatt, semantik: Semantikdienst) -> APIRouter:
    r = APIRouter(prefix="/api/v1", dependencies=[zugang(geruest)])
    person = Depends(geruest.wer)

    # --- Symbole ------------------------------------------------------------------------------------------------------

    @r.get("/symbole", tags=["Symbole"])
    async def symbole(anfrage: Annotated[Symbolanfrage, Query()]) -> Symbolergebnis:
        """Über alle eingeschalteten Sets suchen oder mit `satz` nur in einzelnen. `bedeutung=aehnlich` hängt an, was dem
        Sinn nach passt; bei `ki` nennt ein Sprachmodell vorher passende Bildbegriffe."""
        return await semantik.symbole_suchen(anfrage)

    @r.get("/symbole/{satz}/{name}", tags=["Symbole"])
    async def symbol(satz: str, name: str) -> SymbolSicht:
        async with meldungen():
            s, angaben = await dienst.symbol(satz, name), dienst.satz(satz)
        return SymbolSicht(symbol=s, satz=angaben, lizenz=lizenzen()[angaben.lizenz], adresse=f"/symbol/{satz}/{name}.svg")

    @r.get("/symbolsets", tags=["Symbole"])
    async def sets() -> Setliste:
        return Setliste(gruppen=ordnung().gruppen, sets=dienst.sets())

    @r.put("/symbolsets/{satz}/aus", status_code=204, tags=["Symbole"])
    async def set_aus(satz: str) -> None:
        """Nimmt ein Set aus der gemeinsamen Suche. Schriftsätze behalten ihre Symbole."""
        async with meldungen():
            await dienst.schalten(satz, False)

    @r.delete("/symbolsets/{satz}/aus", status_code=204, tags=["Symbole"])
    async def set_an(satz: str) -> None:
        async with meldungen():
            await dienst.schalten(satz, True)

    @r.get("/symbolpaket", tags=["Symbole"])
    async def paketstand() -> Paketstand:
        return dienst.stand()

    @r.post("/symbolpaket", status_code=201, tags=["Symbole"])
    async def paket_holen(wer: str = person) -> Auftrag:
        """Holt das neueste Symbolpaket (rund 170 MB). Ist es schon da, geschieht nichts."""
        return await dienst.holen_beginnen(von=wer)

    # --- Werkstatt ----------------------------------------------------------------------------------------------------

    @r.get("/schriftsaetze", tags=["Werkstatt"])
    async def alle() -> list[SatzKurz]:
        return await werkstatt.uebersicht()

    @r.post("/schriftsaetze", status_code=201, tags=["Werkstatt"])
    async def anlegen(neu: SatzNeu) -> SatzSicht:
        return await werkstatt.ansicht(await werkstatt.anlegen(neu.name))

    @r.get("/schriftsaetze/{satz}", tags=["Werkstatt"])
    async def einer(satz: str) -> SatzSicht:
        async with meldungen():
            return await werkstatt.ansicht(satz)

    @r.patch("/schriftsaetze/{satz}", tags=["Werkstatt"])
    async def umbenennen(satz: str, neu: SatzAenderung) -> SatzSicht:
        async with meldungen():
            await werkstatt.umbenennen(satz, neu.name, neu.vorsilbe)
            return await werkstatt.ansicht(satz)

    @r.delete("/schriftsaetze/{satz}", status_code=204, tags=["Werkstatt"])
    async def loeschen(satz: str) -> None:
        await werkstatt.ablage.loeschen(satz)

    @r.post("/schriftsaetze/{satz}/zeichen", status_code=201, tags=["Werkstatt"])
    async def aufnehmen(satz: str, neu: Aufnahme) -> SatzSicht:
        """Symbole aus dem Symbolpaket aufnehmen, je `set:name`."""
        async with meldungen():
            await werkstatt.uebernehmen(satz, neu.symbole)
            return await werkstatt.ansicht(satz)

    @r.post("/schriftsaetze/{satz}/svg", status_code=201, tags=["Werkstatt"])
    async def hochladen(satz: str, neu: EigenesSvg) -> SatzSicht:
        async with meldungen():
            await werkstatt.hochladen(satz, neu.name, neu.svg, neu.lizenz, neu.urheber)
            return await werkstatt.ansicht(satz)

    @r.patch("/schriftsaetze/{satz}/zeichen/{zeichen}", tags=["Werkstatt"])
    async def bearbeiten(satz: str, zeichen: str, neu: Zeichenaenderung) -> SatzSicht:
        async with meldungen():
            await werkstatt.bearbeiten(satz, zeichen, neu.name, neu.suchworte, neu.bearbeitung)
            return await werkstatt.ansicht(satz)

    @r.put("/schriftsaetze/{satz}/zeichen/{zeichen}/symbol", tags=["Werkstatt"])
    async def tauschen(satz: str, zeichen: str, neu: Tausch) -> SatzSicht:
        """Ein anderes Bild an dieselbe Stelle setzen, etwa wegen der Lizenz."""
        async with meldungen():
            await werkstatt.ersetzen(satz, zeichen, neu.symbol)
            return await werkstatt.ansicht(satz)

    @r.delete("/schriftsaetze/{satz}/zeichen/{zeichen}", tags=["Werkstatt"])
    async def entfernen(satz: str, zeichen: str) -> SatzSicht:
        async with meldungen():
            await werkstatt.ablage.entfernen(satz, zeichen)
            return await werkstatt.ansicht(satz)

    @r.get("/schriftsaetze/{satz}/ersatz", tags=["Werkstatt"])
    async def ersatz(satz: str) -> list[Ersatz]:
        async with meldungen():
            return await werkstatt.ersatz(satz)

    @r.get("/schriftsaetze/{satz}/paket", tags=["Werkstatt"])
    async def packen(satz: str, art: Paketart = "schrift") -> Response:
        """Als ZIP: `schrift` (WOFF2, TTF, CSS, Musterblatt), `svg` oder `sprite`, immer mit Lizenzliste."""
        async with meldungen():
            name, inhalt = await werkstatt.packen(satz, art)
        return Response(inhalt, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})

    return r
