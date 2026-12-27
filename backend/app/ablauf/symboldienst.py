"""Die Symbole im Betrieb: holt das Symbolpaket als Auftrag, hält Bestand und Suche aktuell, schaltet Sets."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator
from pathlib import Path

import httpx
from pydantic import BaseModel

from appkern.app import Geruest
from appkern.app.begleiter import Begleiter
from appkern.auftraege import Art, Auftrag, AuftragAbgebrochen, Kontext, Phase

from app.einstellungen import AppEinstellungen
from app.modell.symbol import Symbol, Symbolset
from app.symbole import bestand, paket
from app.symbole.ordnung import ordnung
from app.symbole.suche import Symbolsuche

from .eigenes import Eigenes

SYMBOLPAKET = "symbolpaket"
ANTEIL_HOLEN = 0.6
SETS_ETWA = 300                              # nur für die Anzeige des Fortschritts


class SymbolUnbekannt(LookupError):
    pass


class Paketstand(BaseModel):
    fassung: str = ""                        # leer: noch kein Symbolpaket geholt
    sets: int = 0
    symbole: int = 0


class SetSicht(Symbolset):
    an: bool = True


class Symboldienst(Begleiter):
    def __init__(self, geruest: Geruest[AppEinstellungen], transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.geruest, self._transport = geruest, transport
        self.ordnung = ordnung()
        self.bestand = bestand.Symbolbestand(geruest.daten / "symbole.sqlite")
        self.suche = Symbolsuche(self.bestand, self.ordnung)
        self.eigenes = Eigenes(geruest.db)

    def arten(self) -> list[Art]:
        return [Art(SYMBOLPAKET, "Symbolpaket holen", self._holen, nach_neustart="fortsetzen", gegenstand=lambda _e: SYMBOLPAKET,
                    phasen=[Phase(schluessel="holen", titel="Paket laden", symbol="download"),
                            Phase(schluessel="einlesen", titel="Sets einlesen", symbol="icons")])]

    async def starten(self) -> None:
        await self.eigenes.einrichten()
        await self.bestand.oeffnen()
        self.suche.aus = await self.eigenes.ausgeschaltete_sets()

    async def stoppen(self) -> None:
        await self.bestand.schliessen()

    # --- Symbolpaket --------------------------------------------------------------------------------------------------

    async def holen_beginnen(self, von: str) -> Auftrag:
        return await self.geruest.auftraege.einreihen(SYMBOLPAKET, titel="Symbolpaket holen", von=von)

    async def _holen(self, k: Kontext) -> dict[str, object]:
        await k.fortschritt(0, "Sieht nach der neuesten Fassung", phase="holen")
        fassung = await paket.nachsehen(self._transport)
        stand = self.bestand.stand
        if (stand.get("paket"), stand.get("fassung")) == (fassung.fassung, bestand.FASSUNG):
            return {"fassung": fassung.fassung, "neu": False, "sets": len(self.bestand.sets), "symbole": int(stand["symbole"])}
        ordner = self.geruest.daten / "symbolpaket"
        archiv, neu = ordner / "paket.tgz", ordner / "neu.sqlite"

        async def melden(fertig: int, gesamt: int) -> None:
            await k.pruefen()
            await k.fortschritt(ANTEIL_HOLEN * fertig / gesamt if gesamt else None, f"{fertig // 10**6} von {gesamt // 10**6} MB")

        if not await asyncio.to_thread(paket.stimmt, archiv, fassung):     # nach einem Neustart liegt es vielleicht schon da
            await paket.holen(fassung, archiv, melden, self._transport)
        await k.fortschritt(ANTEIL_HOLEN, "Sets einlesen", phase="einlesen")
        sets, symbole = await self._im_faden(k, archiv, neu, fassung.fassung)
        await self.bestand.ersetzen(neu)
        self.suche.vergessen()
        await asyncio.to_thread(paket.aufraeumen, archiv)
        return {"fassung": fassung.fassung, "neu": True, "sets": sets, "symbole": symbole}

    async def _im_faden(self, k: Kontext, archiv: Path, neu: Path, fassung: str) -> tuple[int, int]:
        schleife, halt = asyncio.get_running_loop(), threading.Event()

        def gemeldet() -> Iterator[paket.Rohset]:
            for i, roh in enumerate(paket.sets(archiv, self.ordnung), start=1):
                if halt.is_set() or k.abbruch_gewuenscht:
                    raise AuftragAbgebrochen
                anteil = ANTEIL_HOLEN + (1 - ANTEIL_HOLEN) * min(0.99, i / SETS_ETWA)
                asyncio.run_coroutine_threadsafe(k.fortschritt(anteil, f"{i} Sets, zuletzt {roh.satz.name}"), schleife)
                yield roh
        try:
            return await asyncio.to_thread(bestand.schreiben, neu, gemeldet(), self.ordnung, fassung)
        finally:
            halt.set()

    # --- Auskunft -----------------------------------------------------------------------------------------------------

    def stand(self) -> Paketstand:
        s = self.bestand.stand
        return Paketstand(fassung=s.get("paket", ""), sets=len(self.bestand.sets), symbole=int(s.get("symbole", 0)))

    def sets(self) -> list[SetSicht]:
        return [SetSicht(**s.model_dump(), an=s.kennung not in self.suche.aus) for s in self.bestand.sets.values()]

    def satz(self, kennung: str) -> Symbolset:
        nummer = self.bestand.nummern.get(kennung)
        if nummer is None:
            raise SymbolUnbekannt(f"Das Set {kennung} gibt es nicht.")
        return self.bestand.sets[nummer]

    async def schalten(self, kennung: str, an: bool) -> None:
        """Nimmt ein Set aus der gemeinsamen Suche oder wieder hinein."""
        self.satz(kennung)
        await self.eigenes.set_schalten(kennung, an)
        self.suche.aus = await self.eigenes.ausgeschaltete_sets()

    async def symbol(self, satz: str, name: str) -> Symbol:
        self.satz(satz)
        if (s := await self.bestand.symbol(satz, name)) is None:
            raise SymbolUnbekannt(f"Das Symbol {name} gibt es in {satz} nicht.")
        return s

    async def ersatz(self, name: str, lizenzen: set[str], anzahl: int) -> list[Symbol]:
        """Gleichnamige Symbole unter einer der Lizenzen, aus eingeschalteten Sets."""
        return [s for s in await self.bestand.gleichnamige(name)
                if self.satz(s.satz).lizenz in lizenzen and s.satz not in self.suche.aus][:anzahl]
