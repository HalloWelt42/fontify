"""Die geschützte Schnittstelle zu allem Eigenen: Favoriten, Farben, Themen, eigene Schriften und Pakete."""

from __future__ import annotations

import asyncio
import shutil
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from fastapi import Path as Wegteil
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from appkern.app import Geruest
from appkern.auftraege import Auftrag

from app.ablauf.eigenes import ThemaUnbekannt
from app.ablauf.eigenschriften import Bereit, Eigenschriften, Uebernahme
from app.ablauf.katalogdienst import Katalogdienst, SchriftUnbekannt
from app.ausgabe import css, pakete
from app.ausgabe.webschrift import Webschriften
from app.ausgabe.zuschnitt import Zuschnitt, stuecke
from app.beschaffung.ablage import NichtDa
from app.beschaffung.dateien import LieferungFehler
from app.beschaffung.github import Angebot
from app.modell.schrift import Familie, Rolle, Thema
from app.modell.zeichensaetze import ALLE, ZEICHENSAETZE
from app.rechte import zugang

HOCHLADEN_HOECHSTENS = 1_000_000_000
STUECK = 1 << 20
Farbe = Annotated[str, Wegteil(pattern="^[0-9a-f]{6}$")]


class ThemaNeu(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"\S")
    rollen: list[Rolle] = Field([], max_length=12)


class ThemaAenderung(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60, pattern=r"\S")
    rollen: list[Rolle] | None = Field(None, max_length=12)


class RolleSicht(Rolle):
    schriftname: str
    variabel: bool
    kursiv: bool
    lizenz: str
    marke: str                               # so heißt die Rolle im CSS


class ThemaSicht(BaseModel):
    id: str
    name: str
    geaendert: str
    rollen: list[RolleSicht]
    css: str


class Bereitstand(BaseModel):
    schriften: list[Bereit]
    fehler: list[str] = []


class Projektwunsch(BaseModel):
    adresse: str = Field(min_length=3, max_length=300)
    datei: str = Field(min_length=1, max_length=300)


class Lizenzwahl(BaseModel):
    lizenz: str


class Paketangaben(BaseModel):
    groesse: int
    original: int


class Zeichensatz(BaseModel):
    id: str
    name: str


@asynccontextmanager
async def meldungen() -> AsyncIterator[None]:
    try:
        yield
    except (SchriftUnbekannt, ThemaUnbekannt, NichtDa) as f:
        raise HTTPException(404, str(f)) from f
    except LieferungFehler as f:
        raise HTTPException(422, str(f)) from f


def router(geruest: Geruest, dienst: Katalogdienst, eigene: Eigenschriften, webschriften: Webschriften) -> APIRouter:
    r = APIRouter(prefix="/api/v1", dependencies=[zugang(geruest)])
    person = Depends(geruest.wer)
    ausgang = geruest.daten / "ausgang"      # fertige Pakete, bis sie abgeholt sind

    # --- Favoriten ----------------------------------------------------------------------------------------------------

    @r.put("/schriften/{quelle}/{ordner}/favorit", status_code=204, tags=["Favoriten"])
    async def merken(quelle: str, ordner: str) -> None:
        async with meldungen():
            await dienst.merken(f"{quelle}/{ordner}", True)

    @r.delete("/schriften/{quelle}/{ordner}/favorit", status_code=204, tags=["Favoriten"])
    async def vergessen(quelle: str, ordner: str) -> None:
        async with meldungen():
            await dienst.merken(f"{quelle}/{ordner}", False)

    # --- Farben -------------------------------------------------------------------------------------------------------

    @r.get("/farben", tags=["Farben"])
    async def farben() -> list[str]:
        """Eigene Farben zum Einfärben der Symbole."""
        return await dienst.eigenes.farben()

    @r.put("/farben/{farbe}", tags=["Farben"])
    async def farbe_merken(farbe: Farbe) -> list[str]:
        await dienst.eigenes.farbe_merken(f"#{farbe}", True)
        return await dienst.eigenes.farben()

    @r.delete("/farben/{farbe}", tags=["Farben"])
    async def farbe_entfernen(farbe: Farbe) -> list[str]:
        await dienst.eigenes.farbe_merken(f"#{farbe}", False)
        return await dienst.eigenes.farben()

    # --- Themen -------------------------------------------------------------------------------------------------------

    def sicht(t: Thema) -> ThemaSicht:
        rollen = [RolleSicht(**x.model_dump(), schriftname=f.name, variabel=bool(f.achsen), kursiv=any(s.stil == "italic" for s in f.schnitte),
                             lizenz=f.lizenz, marke=css.kennwort(x.name)) for x, f in dienst.besetzung(t)]
        return ThemaSicht(id=t.id, name=t.name, geaendert=t.geaendert, rollen=rollen, css=f"/thema/{t.id}.css")

    def kennen(rollen: Sequence[Rolle] | None) -> None:
        for x in rollen or []:
            dienst.nummer(x.familie)

    @r.get("/themen", tags=["Themen"])
    async def themen() -> list[ThemaSicht]:
        return [sicht(t) for t in await dienst.eigenes.themen()]

    @r.post("/themen", status_code=201, tags=["Themen"])
    async def thema_anlegen(neu: ThemaNeu) -> ThemaSicht:
        """Ein Thema fasst Schriften mit ihren Rollen zusammen, etwa Überschrift, Fließtext und Notiz."""
        async with meldungen():
            kennen(neu.rollen)
            return sicht(await dienst.eigenes.thema_anlegen(neu.name.strip(), neu.rollen))

    @r.get("/themen/{thema}", tags=["Themen"])
    async def thema_lesen(thema: str) -> ThemaSicht:
        async with meldungen():
            return sicht(await dienst.eigenes.thema(thema))

    @r.patch("/themen/{thema}", tags=["Themen"])
    async def thema_aendern(thema: str, neu: ThemaAenderung) -> ThemaSicht:
        async with meldungen():
            kennen(neu.rollen)
            return sicht(await dienst.eigenes.thema_aendern(thema, neu.name.strip() if neu.name else None, neu.rollen))

    @r.delete("/themen/{thema}", status_code=204, tags=["Themen"])
    async def thema_loeschen(thema: str) -> None:
        """Löscht nur das Thema, nie seine Schriften."""
        await dienst.eigenes.thema_loeschen(thema)

    # --- Pakete -------------------------------------------------------------------------------------------------------

    def posten(familie: Familie, z: Zuschnitt) -> pakete.Posten:
        weg = dienst.datei(familie.kennung, familie.grundschnitt.datei)
        if not weg.is_file():
            raise HTTPException(503, "Die Schriftensammlung ist gerade nicht erreichbar.")
        return pakete.Posten(familie, weg.parent, z)

    def zuschnitt(staerke: Annotated[list[int], Query()] = [], stil: Annotated[list[str], Query()] = [],  # noqa: B006
                  zeichen: Annotated[list[str], Query()] = [], dazu: Annotated[str, Query(max_length=500)] = "") -> Zuschnitt:  # noqa: B006
        if falsch := [z for z in zeichen if z != ALLE and z not in ZEICHENSAETZE]:
            raise HTTPException(422, f"Den Zeichensatz {falsch[0]} gibt es nicht.")
        return Zuschnitt(staerke=staerke[:20], stil=stil, zeichen=zeichen, dazu=dazu)

    async def packen(name: str, inhalt: list[pakete.Posten], art: pakete.Paketart, rollen: Sequence[tuple[Rolle, Familie]] = ()) -> FileResponse:
        web = await pakete.web_dateien(inhalt, webschriften) if art != "desktop" else []
        ausgang.mkdir(exist_ok=True)
        ziel = ausgang / f"{uuid.uuid4().hex}.zip"
        try:
            await asyncio.to_thread(pakete.packen, ziel, name, inhalt, art, web, rollen)
        except BaseException:
            ziel.unlink(missing_ok=True)
            raise
        return FileResponse(ziel, media_type="application/zip", filename=f"{css.kennwort(name)}-{art}.zip",
                            background=BackgroundTask(ziel.unlink, missing_ok=True))

    @r.get("/zeichensaetze", tags=["Pakete"])
    async def zeichensaetze() -> list[Zeichensatz]:
        return [*(Zeichensatz(id=k, name=n) for k, (n, _) in ZEICHENSAETZE.items()), Zeichensatz(id=ALLE, name="Alle")]

    @r.get("/schriften/{quelle}/{ordner}/paket", tags=["Pakete"])
    async def schriftpaket(quelle: str, ordner: str, art: pakete.Paketart = "web", z: Zuschnitt = Depends(zuschnitt)) -> FileResponse:
        """Als ZIP: `web` (WOFF2, CSS, Musterblatt), `desktop` (Originaldateien) oder `komplett`. Der Zuschnitt auf Zeichen
        gilt für das Web, Originaldateien bleiben unverändert."""
        async with meldungen():
            f = dienst.familie(f"{quelle}/{ordner}")
            return await packen(f.name, [posten(f, z)], art)

    @r.get("/schriften/{quelle}/{ordner}/paket/angaben", tags=["Pakete"])
    async def paketangaben(quelle: str, ordner: str, art: pakete.Paketart = "web", z: Zuschnitt = Depends(zuschnitt)) -> Paketangaben:
        """Wie groß die Schriftdateien des Pakets werden und wie groß ihre Originale sind."""
        async with meldungen():
            p = posten(dienst.familie(f"{quelle}/{ordner}"), z)
            original = sum({s.schnitt.datei: s.schnitt.groesse for s in stuecke(p.familie, z)}.values())
            web = sum(w.datei.stat().st_size for w in await pakete.web_dateien([p], webschriften)) if art != "desktop" else 0
        return Paketangaben(groesse=web + (original if art != "web" else 0), original=original)

    @r.get("/themen/{thema}/paket", tags=["Pakete"])
    async def themenpaket(thema: str, art: pakete.Paketart = "web", z: Zuschnitt = Depends(zuschnitt)) -> FileResponse:
        async with meldungen():
            t = await dienst.eigenes.thema(thema)
            besetzung = dienst.besetzung(t)
            if not besetzung:
                raise HTTPException(422, "Das Thema hat noch keine Schrift.")
            return await packen(t.name, [posten(f, z) for f in {f.kennung: f for _, f in besetzung}.values()], art, besetzung)

    @r.get("/favoriten/paket", tags=["Pakete"])
    async def favoritenpaket(art: pakete.Paketart = "web") -> FileResponse:
        """Alle Favoriten auf einmal."""
        async with meldungen():
            alle = sorted((dienst.familie(k) for k in dienst.suche.favoriten if k in dienst.suche.nummern), key=lambda f: f.name.casefold())
            if not alle:
                raise HTTPException(422, "Es gibt noch keine Favoriten.")
            return await packen("Favoriten", [posten(f, Zuschnitt()) for f in alle], art)

    # --- Eigene Schriften ---------------------------------------------------------------------------------------------

    @r.get("/eigene/bereit", tags=["Eigene Schriften"])
    async def bereit() -> Bereitstand:
        """Angelieferte Schriften, die noch auf die Übernahme warten."""
        return Bereitstand(schriften=await eigene.bereite())

    @r.post("/eigene/dateien", status_code=201, tags=["Eigene Schriften"])
    async def hochladen(dateien: list[UploadFile]) -> Bereitstand:
        """TTF, OTF, WOFF, WOFF2 oder ZIP. In den Katalog kommen sie erst mit `/eigene/uebernehmen`."""
        async with meldungen():
            arbeit = await asyncio.to_thread(eigene.ablage.arbeitsordner)
            try:
                wege = await asyncio.to_thread(_ablegen, dateien, arbeit)
                fehler = await eigene.hochladen(wege, arbeit)
            finally:
                await asyncio.to_thread(eigene.ablage.verwerfen_arbeit, arbeit)
        return Bereitstand(schriften=await eigene.bereite(), fehler=fehler)

    @r.get("/eigene/github", tags=["Eigene Schriften"])
    async def github_ansehen(adresse: Annotated[str, Query(min_length=3, max_length=300)]) -> Angebot:
        """Was die neueste Version eines GitHub-Projekts zum Laden anbietet, das Passendste zuerst."""
        async with meldungen():
            return await eigene.ansehen(adresse)

    @r.post("/eigene/github", status_code=201, tags=["Eigene Schriften"])
    async def github_laden(wunsch: Projektwunsch, wer: str = person) -> Auftrag:
        async with meldungen():
            return await eigene.laden_beginnen(wunsch.adresse, wunsch.datei, von=wer)

    @r.post("/eigene/uebernehmen", status_code=201, tags=["Eigene Schriften"])
    async def uebernehmen(wahl: Annotated[list[Uebernahme], Field(min_length=1, max_length=200)]) -> list[Familie]:
        async with meldungen():
            return await eigene.uebernehmen(wahl)

    @r.delete("/eigene/bereit/{kennung}", status_code=204, tags=["Eigene Schriften"])
    async def weglassen(kennung: str) -> None:
        async with meldungen():
            await asyncio.to_thread(eigene.ablage.verwerfen, kennung)

    @r.patch("/schriften/eigen/{kennung}", status_code=204, tags=["Eigene Schriften"])
    async def lizenz_setzen(kennung: str, neu: Lizenzwahl) -> None:
        async with meldungen():
            await eigene.lizenz_setzen(kennung, neu.lizenz)

    @r.delete("/schriften/eigen/{kennung}", status_code=204, tags=["Eigene Schriften"])
    async def loeschen(kennung: str) -> None:
        """Löscht eine eigene Schrift samt Dateien. Die Sammlung lässt sich nicht löschen, nur ausblenden."""
        async with meldungen():
            dienst.nummer(f"eigen/{kennung}")
            await dienst.eigene_loeschen(f"eigen/{kennung}")

    # --- Einrichtung --------------------------------------------------------------------------------------------------

    @r.post("/sammlung", status_code=201, tags=["Schriften"])
    async def sammlung_holen(wer: str = person) -> Auftrag:
        """Holt die Schriftensammlung (rund 3 GB) in den Datenordner und liest sie ein. Nur ohne eigenen Ordner."""
        if geruest.einstellungen.stand.sammlung_ordner.strip():
            raise HTTPException(409, "In den Einstellungen steht schon ein Ordner der Sammlung.")
        return await dienst.sammlung_beginnen(von=wer)

    return r


def _ablegen(dateien: list[UploadFile], arbeit: Path) -> list[Path]:
    rest, wege = HOCHLADEN_HOECHSTENS, []
    for i, d in enumerate(dateien):
        name = Path((d.filename or "schrift").replace("\\", "/")).name or "schrift"
        ziel = arbeit / f"hoch-{i}" / name
        ziel.parent.mkdir()
        rest -= d.size or 0
        if rest < 0:
            raise LieferungFehler(f"Mehr als {HOCHLADEN_HOECHSTENS // 10**9} GB auf einmal geht nicht. Bitte in mehreren Schritten hochladen.")
        with ziel.open("wb") as f:
            shutil.copyfileobj(d.file, f, STUECK)
        wege.append(ziel)
    return wege
