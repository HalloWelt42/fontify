"""Die geschützte Schnittstelle: suchen, ansehen, einordnen, einlesen."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from appkern.app import Geruest
from appkern.auftraege import Auftrag

from app.ablauf.katalogdienst import Bestandsangaben, Katalogdienst, SchriftUnbekannt
from app.ablauf.semantikdienst import SemantikFehler, Semantikdienst, Semantikstand
from app.katalog.suche import Anfrage, Ergebnis, UnbekannterFilter
from app.modell.lizenz import Lizenz, lizenzen
from app.modell.schrift import Einordnung, Familie, Nutzung, Rang, Sprache
from app.offen import Adressen, adressen
from app.rechte import zugang


class KategorieSicht(BaseModel):
    id: str
    de: str
    en: str
    anzahl: int


class GruppeSicht(BaseModel):
    id: str
    de: str
    en: str
    kategorien: list[KategorieSicht]


class SpracheSicht(Sprache):
    anzahl: int


class SchriftSicht(BaseModel):
    familie: Familie
    beschreibung_de: str = ""                # leer: noch nicht übersetzt
    einordnung: list[Einordnung]
    sprachen: list[Sprache]
    zeichen: list[tuple[int, int]]
    nutzung: Nutzung
    rang: Rang
    ausgeblendet: bool
    favorit: bool
    themen: list[str]                        # Kennungen der Themen, in denen sie vorkommt
    lizenz: Lizenz
    adressen: Adressen


class Uebersetzung(BaseModel):
    text: str


class Wert(BaseModel):
    wert: int = Field(80, ge=1, le=100)


def router(geruest: Geruest, dienst: Katalogdienst, semantik: Semantikdienst) -> APIRouter:
    r = APIRouter(prefix="/api/v1", tags=["Schriften"], dependencies=[zugang(geruest)])
    alle_lizenzen = lizenzen()
    person = Depends(geruest.wer)

    def nummer(quelle: str, ordner: str) -> int:
        try:
            return dienst.nummer(f"{quelle}/{ordner}")
        except SchriftUnbekannt as f:
            raise HTTPException(404, str(f)) from f

    @r.get("/schriften")
    async def schriften(anfrage: Annotated[Anfrage, Query()]) -> Ergebnis:
        """Suchen und filtern. Alles lässt sich verbinden, etwa `q=verspielt&kategorie=handschrift&sprache=tr`.
        `bedeutung=aehnlich` hängt an, was dem Sinn nach passt; bei `ki` deutet vorher ein Sprachmodell die Eingabe."""
        try:
            return await semantik.schriften_suchen(anfrage)
        except UnbekannterFilter as f:
            raise HTTPException(422, str(f)) from f

    @r.get("/schriften/{quelle}/{ordner}")
    async def schrift(quelle: str, ordner: str) -> SchriftSicht:
        n = nummer(quelle, ordner)
        familie = dienst.suche.familien[n]
        return SchriftSicht(
            familie=familie.model_copy(update={"beschreibung": await dienst.bestand.beschreibung(n)}),
            beschreibung_de=await semantik.beschreibung_deutsch(familie.kennung),
            einordnung=dienst.suche.einordnungen.get(n, []),
            sprachen=sorted(await dienst.bestand.sprachen_von(n), key=lambda s: -s.sprecher),
            zeichen=await dienst.bestand.zeichen_von(n), nutzung=await dienst.nutzung_von(familie),
            rang=dienst.suche.raenge.get(familie.kennung) or Rang(), ausgeblendet=familie.kennung in dienst.suche.ausgeblendet,
            favorit=familie.kennung in dienst.suche.favoriten,
            themen=[t.id for t in await dienst.eigenes.themen() if any(x.familie == familie.kennung for x in t.rollen)],
            lizenz=alle_lizenzen[familie.lizenz], adressen=adressen(familie))

    @r.post("/schriften/{quelle}/{ordner}/uebersetzung")
    async def uebersetzen(quelle: str, ordner: str) -> Uebersetzung:
        """Übersetzt die Beschreibung ins Deutsche und merkt sie sich; beim zweiten Mal kommt sie sofort."""
        nummer(quelle, ordner)
        try:
            return Uebersetzung(text=await semantik.uebersetzen(f"{quelle}/{ordner}"))
        except SemantikFehler as f:
            raise HTTPException(503, str(f)) from f

    @r.put("/schriften/{quelle}/{ordner}/kategorien/{kategorie}")
    async def einordnen(quelle: str, ordner: str, kategorie: str, wert: Wert) -> list[Einordnung]:
        """Von Hand einordnen; das geht den Regeln vor und bleibt beim nächsten Einlesen erhalten."""
        return await _einordnen(quelle, ordner, kategorie, wert.wert)

    @r.delete("/schriften/{quelle}/{ordner}/kategorien/{kategorie}")
    async def kategorie_entfernen(quelle: str, ordner: str, kategorie: str) -> list[Einordnung]:
        return await _einordnen(quelle, ordner, kategorie, None)

    async def _einordnen(quelle: str, ordner: str, kategorie: str, wert: int | None) -> list[Einordnung]:
        try:
            return await dienst.einordnen(f"{quelle}/{ordner}", kategorie, wert)
        except SchriftUnbekannt as f:
            raise HTTPException(404, str(f)) from f

    @r.put("/schriften/{quelle}/{ordner}/ausgeblendet", status_code=204)
    async def ausblenden(quelle: str, ordner: str) -> None:
        """Nimmt die Schrift aus Katalog und Suche; `ausgeblendet=auch` oder `nur` zeigt sie weiterhin."""
        nummer(quelle, ordner)
        await dienst.ausblenden(f"{quelle}/{ordner}", True)

    @r.delete("/schriften/{quelle}/{ordner}/ausgeblendet", status_code=204)
    async def einblenden(quelle: str, ordner: str) -> None:
        nummer(quelle, ordner)
        await dienst.ausblenden(f"{quelle}/{ordner}", False)

    @r.get("/kategorien")
    async def kategorien() -> list[GruppeSicht]:
        anzahl = (await dienst.suche.suchen(Anfrage(anzahl=1))).je_kategorie
        return [GruppeSicht(id=g.id, de=g.de, en=g.en, kategorien=[
            KategorieSicht(id=k.id, de=k.de, en=k.en, anzahl=anzahl.get(k.id, 0)) for k in dienst.werk.kategorie if k.gruppe == g.id])
            for g in dienst.werk.gruppe]

    @r.get("/sprachen")
    async def sprachen() -> list[SpracheSicht]:
        """Alle Sprachen, die mindestens eine Schrift schreibt, die meistgesprochenen zuerst."""
        return [SpracheSicht(**s.model_dump(), anzahl=n)
                for s, n in sorted(await dienst.bestand.sprachen(), key=lambda x: -x[0].sprecher) if n]

    @r.get("/lizenzen")
    async def alle() -> list[Lizenz]:
        return list(alle_lizenzen.values())

    @r.get("/bestand")
    async def bestand() -> Bestandsangaben:
        return await dienst.angaben()

    @r.post("/bestand/einlesen", status_code=201)
    async def einlesen(wer: str = person) -> Auftrag:
        """Liest die Sammlung neu ein. Läuft es schon, kommt der laufende Auftrag zurück."""
        if meldung := (await dienst.angaben()).ordner_meldung:
            raise HTTPException(409, meldung)
        return await dienst.einlesen_beginnen(von=wer)

    @r.get("/semantik")
    async def semantikstand() -> Semantikstand:
        return await semantik.stand()

    @r.post("/semantik", status_code=201)
    async def embeddings(wer: str = person) -> Auftrag:
        """Rechnet fehlende Embeddings für die semantische Suche über die Leitstelle."""
        try:
            return await semantik.rechnen_beginnen(von=wer)
        except SemantikFehler as f:
            raise HTTPException(409, str(f)) from f

    @r.post("/bestand/nutzung", status_code=201)
    async def nutzung(wer: str = person) -> Auftrag:
        """Holt Beliebtheit und Verbreitung neu."""
        return await dienst.nutzung_beginnen(von=wer)

    return r
