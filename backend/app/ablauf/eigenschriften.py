"""Eigene Schriften hinzufügen: hochgeladen oder aus einem GitHub-Projekt. Beides landet erst in der Ablage "bereit"; dort
bestätigt der Nutzer Familien und Lizenzen, dann kommen sie in den Katalog."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
from pydantic import BaseModel

from appkern.app import Geruest
from appkern.auftraege import Art, Auftrag, Kontext, Phase

from app.beschaffung import github
from app.beschaffung.dateien import LieferungFehler
from app.beschaffung.schriftzug import Schriftzug, zeichnen
from app.einstellungen import AppEinstellungen
from app.modell.lizenz import lizenzen
from app.modell.schrift import Eigenangaben, Familie

from .katalogdienst import Katalogdienst

GITHUB = "github"
ANTEIL_LADEN = 0.9


class Bereit(BaseModel):
    """Eine angelieferte Schrift, die auf die Übernahme wartet."""
    familie: Familie
    groesse: int
    bild: Schriftzug                         # der Name in der eigenen Schrift
    vorhanden: list[str]                     # Kennungen gleichnamiger Schriften im Katalog


class GithubWunsch(BaseModel):
    projekt: str
    version: str = ""
    lizenz: str = ""
    datei: github.Angebotsdatei


class Uebernahme(BaseModel):
    kennung: str
    lizenz: str | None = None                # None: wie aus der Datei gelesen


class Eigenschriften:
    def __init__(self, geruest: Geruest[AppEinstellungen], katalog: Katalogdienst, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.geruest, self.katalog, self.ablage, self._transport = geruest, katalog, katalog.ablage, transport

    def arten(self) -> list[Art]:
        return [Art(GITHUB, "Schrift von GitHub laden", self._laden, eingabe=GithubWunsch,
                    phasen=[Phase(schluessel="laden", titel="Laden", symbol="download"),
                            Phase(schluessel="lesen", titel="Schriften lesen", symbol="font")])]

    async def bereite(self) -> list[Bereit]:
        namen: dict[str, list[str]] = {}
        for f in self.katalog.suche.familien.values():
            namen.setdefault(f.name.casefold(), []).append(f.kennung)

        def sicht(f: Familie) -> Bereit:
            return Bereit(familie=f, groesse=sum(s.groesse for s in f.schnitte), vorhanden=namen.get(f.name.casefold(), []),
                          bild=zeichnen(self.ablage.bereit_ordner(f.kennung) / f.grundschnitt.datei, f.name))
        return await asyncio.to_thread(lambda: [sicht(f) for f in self.ablage.bereite()])

    async def hochladen(self, dateien: list[Path], arbeit: Path) -> list[str]:
        """Liefert die Namen von Dateien, die sich nicht lesen ließen."""
        return (await asyncio.to_thread(self.ablage.bereitstellen, dateien, arbeit, Eigenangaben()))[1]

    async def ansehen(self, adresse: str) -> github.Angebot:
        return await github.ansehen(adresse, self._transport)

    async def laden_beginnen(self, adresse: str, datei: str, von: str) -> Auftrag:
        """`datei`: Name aus dem Angebot. Geladen wird nur, was das Projekt selbst anbietet, nie eine fremde Adresse."""
        angebot = await self.ansehen(adresse)
        wahl = next((d for d in angebot.dateien if d.name == datei), None)
        if wahl is None:
            raise LieferungFehler(f"{angebot.projekt} bietet {datei} nicht mehr an.")
        wunsch = GithubWunsch(projekt=angebot.projekt, version=angebot.version, lizenz=angebot.lizenz, datei=wahl)
        return await self.geruest.auftraege.einreihen(GITHUB, wunsch, titel=f"{angebot.name} von GitHub laden", von=von)

    async def _laden(self, k: Kontext) -> dict[str, object]:
        w = GithubWunsch.model_validate(k.eingabe)
        arbeit = await asyncio.to_thread(self.ablage.arbeitsordner)

        async def melden(fertig: int, gesamt: int) -> None:
            await k.pruefen()
            await k.fortschritt(ANTEIL_LADEN * min(1, fertig / gesamt) if gesamt else None, f"{fertig / 10**6:.0f} MB", phase="laden")

        try:
            endung = Path(w.datei.name).suffix.lower()
            archiv = arbeit / (w.datei.name if endung else f"{w.datei.name}.zip")
            await github.laden(w.datei, archiv, melden, self._transport)
            await k.fortschritt(ANTEIL_LADEN, "Schriften lesen", phase="lesen")
            herkunft = Eigenangaben(art="github", projekt=w.projekt, version=w.version)
            familien, fehler = await asyncio.to_thread(self.ablage.bereitstellen, [archiv], arbeit, herkunft, w.lizenz)
        finally:
            await asyncio.to_thread(self.ablage.verwerfen_arbeit, arbeit)
        return {"schriften": len(familien), "fehler": fehler}

    async def uebernehmen(self, wahl: list[Uebernahme]) -> list[Familie]:
        for u in wahl:
            _pruefen(u.lizenz)
            self.ablage.bereit_ordner(u.kennung)          # erst alles prüfen, dann bewegen
        familien = [await asyncio.to_thread(self.ablage.uebernehmen, u.kennung, u.lizenz) for u in wahl]
        await self.katalog.aufnehmen(familien)
        return familien

    async def lizenz_setzen(self, kennung: str, lizenz: str) -> None:
        _pruefen(lizenz)
        await self.katalog.aufnehmen([await asyncio.to_thread(self.ablage.lizenz_setzen, kennung, lizenz)])


def _pruefen(lizenz: str | None) -> None:
    if lizenz is not None and lizenz not in lizenzen():
        raise LieferungFehler("Diese Lizenz kennt Fontify nicht.")
