"""Der Katalog im Betrieb: öffnet den Index, liest die Sammlung als Auftrag ein, hält die Suche aktuell."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterable
from pathlib import Path

import httpx
from pydantic import BaseModel

from appkern.app import Geruest
from appkern.app.begleiter import Begleiter
from appkern.auftraege import Art, Auftrag, AuftragAbgebrochen, Kontext, Phase

from app.beschaffung import klon
from app.beschaffung.ablage import EIGEN, Eigenablage, NichtDa
from app.beschaffung.festgehalten import Festgehalten
from app.beschaffung.handlager import Handlager
from app.einordnung import stufen
from app.einordnung.ordner import Regelwerk, regelwerk
from app.einstellungen import AppEinstellungen
from app.katalog.bestand import Bestand
from app.katalog.suche import Suche
from app.katalog.wortschatz import suchregeln
from app.modell.schrift import Einordnung, Familie, Nutzung, Rolle, Thema
from app.sammlung import git_sammlung, nutzung

from .eigenes import Eigenes
from .einlesen import Fund, abdruck, eigene_lesen, einlesen

EINLESEN, NUTZUNG, SAMMLUNG = "einlesen", "nutzung", "sammlung"
EIGENER_KLON = "sammlung"                    # Ordner im Datenordner, wenn Fontify die Sammlung selbst geholt hat
ANTEIL_LESEN = 0.85                          # Anteil des Lesens am Fortschritt, der Rest ist das Schreiben des Index


class SchriftUnbekannt(LookupError):
    pass


class Bestandsangaben(BaseModel):
    familien: int
    ausgeblendet: int
    eigene: int
    dateien: int
    groesse: int
    ordner: str
    ordner_meldung: str = ""                 # warum der eingestellte Ordner nicht taugt, sonst leer
    commit: str = ""
    eingelesen: str = ""
    veraltet: bool = False                   # die Regeln haben sich seit dem Einlesen geändert


def zusammenfuehren(regeln: Iterable[Einordnung], zahlen: Iterable[Einordnung], von_hand: dict[str, int | None]) -> list[Einordnung]:
    """Was die Regeln und die Zahlen sagen, darüber die Hand; None heißt: von Hand entfernt."""
    alle = {e.kategorie: e for e in (*regeln, *zahlen) if e.kategorie not in von_hand}
    eigene = [Einordnung(kategorie=k, wert=w, herkunft="hand") for k, w in von_hand.items() if w is not None]
    return sorted([*alle.values(), *eigene], key=lambda e: -e.wert)


class Katalogdienst(Begleiter):
    def __init__(self, geruest: Geruest[AppEinstellungen], transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.geruest, self._transport = geruest, transport
        self.werk: Regelwerk = regelwerk()
        self.bestand = Bestand(geruest.daten / "katalog.sqlite")
        self.eigenes = Eigenes(geruest.db)
        self.ablage = Eigenablage(geruest.daten)
        self.handlager = Handlager(geruest.daten / "handlager", lambda: geruest.einstellungen.stand.zwischenspeicher_mb)
        self.festgehalten = Festgehalten(geruest.daten / "festgehalten")
        self.suche = Suche(self.bestand, self.werk, suchregeln())
        geruest.einstellungen.bei_aenderung(self._einstellungen_geaendert)
        self._schreiben = asyncio.Lock()     # Einlesen, Zahlen und Hand ändern die Einordnung nie zugleich

    @property
    def wurzel(self) -> Path | None:
        ordner = self.geruest.einstellungen.stand.sammlung_ordner.strip()
        if ordner:
            return Path(ordner).expanduser()
        geholt = self.geruest.daten / EIGENER_KLON
        return geholt if geholt.is_dir() else None

    def arten(self) -> list[Art]:
        return [Art(EINLESEN, "Schriften einlesen", self._einlesen, nach_neustart="fortsetzen", gegenstand=lambda _e: EINLESEN,
                    phasen=[Phase(schluessel="lesen", titel="Lesen und einordnen", symbol="folder-open"),
                            Phase(schluessel="schreiben", titel="Index schreiben", symbol="database")]),
                Art(SAMMLUNG, "Sammlung holen", self._sammlung_holen, gegenstand=lambda _e: SAMMLUNG,
                    phasen=[Phase(schluessel="holen", titel="Sammlung laden", symbol="download")]),
                Art(NUTZUNG, "Beliebtheit und Verbreitung abrufen", self._nutzung_holen, gegenstand=lambda _e: NUTZUNG,
                    phasen=[Phase(schluessel="holen", titel="Zahlen abrufen", symbol="chart-line")])]

    # --- Lebenszyklus -------------------------------------------------------------------------------------------------

    async def starten(self) -> None:
        await self.bestand.oeffnen()
        await self.eigenes.einrichten()
        self.suche.ausgeblendet, self.suche.favoriten = await self.eigenes.ausgeblendete(), await self.eigenes.favoriten()
        await asyncio.to_thread(self.ablage.eingang_leeren)
        await self.suche.laden()
        await self._handlager_erneuern()
        await self._eigene_nachtragen()
        self.suche.raenge = stufen.raenge(await self._zahlen(self.suche.familien.values()))

    async def stoppen(self) -> None:
        await self.bestand.schliessen()

    async def _einstellungen_geaendert(self, _stand: AppEinstellungen, felder: set[str]) -> None:
        if felder & {"sammlung_ordner", "nutzung_abrufen"}:
            await self.bei_bedarf_einlesen()

    async def bei_bedarf_einlesen(self) -> None:
        """Nach dem Start und nach geänderten Einstellungen: fehlt der Index oder passt er nicht mehr zu Regeln oder Ordner, entsteht er von selbst neu. Die
        Nutzungszahlen kommen einmal von selbst, danach auf Wunsch."""
        if self.geruest.einstellungen.stand.nutzung_abrufen and not await self.bestand.nutzung():
            await self.nutzung_beginnen(von="Fontify")
        if self.wurzel is None or self._ordner_meldung():
            return
        stand = await self.bestand.stand()
        if (stand.get("abdruck"), stand.get("ordner")) != (abdruck(), str(self.wurzel)):
            await self.einlesen_beginnen(von="Fontify")

    async def einlesen_beginnen(self, von: str) -> Auftrag:
        return await self.geruest.auftraege.einreihen(EINLESEN, titel="Schriften einlesen", von=von)

    async def sammlung_beginnen(self, von: str) -> Auftrag:
        return await self.geruest.auftraege.einreihen(SAMMLUNG, titel="Sammlung holen", von=von)

    async def _sammlung_holen(self, k: Kontext) -> dict[str, object]:
        """Für die Einrichtung ohne vorhandenen Ordner. Ein schon geholter Klon bleibt, wie er ist."""
        ziel = self.geruest.daten / EIGENER_KLON

        async def melden(anteil: float, meldung: str) -> None:
            await k.pruefen()
            await k.fortschritt(anteil, meldung, phase="holen")

        neu = not ziel.is_dir()
        if neu:
            await melden(0, "Beginnt")
            await klon.holen(self.geruest.einstellungen.stand.sammlung_quelle, ziel, melden)
        await self.einlesen_beginnen(von="Fontify")
        return {"neu": neu}

    async def nutzung_beginnen(self, von: str) -> Auftrag:
        return await self.geruest.auftraege.einreihen(NUTZUNG, titel="Beliebtheit und Verbreitung abrufen", von=von)

    # --- Einlesen -----------------------------------------------------------------------------------------------------

    async def _einlesen(self, k: Kontext) -> dict[str, object]:
        wurzel = self.wurzel
        if wurzel is None:
            raise git_sammlung.SammlungFehler("Der Ordner der Sammlung ist noch nicht eingestellt.")
        await k.fortschritt(0, "Beginnt", phase="lesen")
        fund = await self._im_faden(k, wurzel)
        await k.pruefen()
        await k.fortschritt(ANTEIL_LESEN, "Index schreiben", phase="schreiben")
        async with self._schreiben:
            von_hand = await self.eigenes.einordnungen()
            raenge = stufen.raenge(await self._zahlen(e.familie for e in fund.neubau.eintraege))
            for e in fund.neubau.eintraege:
                kennung = e.familie.kennung
                e.einordnung = zusammenfuehren(e.einordnung, stufen.einordnen(self.werk, raenge[kennung]), von_hand.get(kennung, {}))
            await self.bestand.ersetzen(fund.neubau)
            await self.suche.laden()
            await self._handlager_erneuern()
            self.suche.raenge = raenge
        return {"familien": len(fund.neubau.eintraege), "gemessen": fund.gemessen, "fehler": fund.fehler,
                "dauer_s": round(fund.dauer_s, 1)}

    async def _handlager_erneuern(self) -> None:
        self.handlager.stand = (await self.bestand.stand()).get("eingelesen", "")

    async def _im_faden(self, k: Kontext, wurzel: Path) -> Fund:
        schleife, halt = asyncio.get_running_loop(), threading.Event()

        def melden(fertig: int, gesamt: int) -> None:
            if halt.is_set() or k.abbruch_gewuenscht:
                raise AuftragAbgebrochen
            asyncio.run_coroutine_threadsafe(
                k.fortschritt(ANTEIL_LESEN * fertig / max(1, gesamt), f"{fertig} von {gesamt} Schriften"), schleife)

        try:
            return await asyncio.to_thread(einlesen, wurzel, self._eigene_mit_ordner(), await self.bestand.messungen(), melden, self.festgehalten.alle())
        finally:
            halt.set()                       # beendet auch den Faden, wenn die App stoppt

    # --- Eigene Schriften ---------------------------------------------------------------------------------------------

    def _eigene_mit_ordner(self) -> list[tuple[Familie, Path]]:
        return [(f, self.ablage.ordner(f.kennung)) for f in self.ablage.bestand()]

    async def _eigene_nachtragen(self) -> None:
        """Fehlt eine eigene Schrift im Index (neu entstanden oder ohne Sammlung), kommt sie von selbst dazu."""
        fehlend = [f for f, _ in await asyncio.to_thread(self._eigene_mit_ordner) if f.kennung not in self.suche.nummern]
        if fehlend:
            await self.aufnehmen(fehlend)

    async def aufnehmen(self, familien: list[Familie]) -> None:
        """Eigene Schriften aus der Ablage in Index und Suche bringen oder dort erneuern."""
        async with self._schreiben:
            wurzel = self.wurzel if self.wurzel and self.wurzel.is_dir() else None
            eintraege = await asyncio.to_thread(eigene_lesen, [(f, self.ablage.ordner(f.kennung)) for f in familien], wurzel,
                                                list(self.suche.familien.values()), await self.bestand.bedarf())
            von_hand = await self.eigenes.einordnungen()
            for e in eintraege:
                e.einordnung = zusammenfuehren(e.einordnung, [], von_hand.get(e.familie.kennung, {}))
            await self.bestand.aufnehmen(eintraege)
            await self.suche.laden()
            await self._stufen_erneuern()

    async def eigene_loeschen(self, kennung: str) -> None:
        """Löscht Dateien, Eintrag und jede Merkung."""
        async with self._schreiben:
            await asyncio.to_thread(self.ablage.loeschen, kennung)
            await self.bestand.entfernen(kennung)
            await self.eigenes.vergessen(kennung)
            self.suche.ausgeblendet, self.suche.favoriten = await self.eigenes.ausgeblendete(), await self.eigenes.favoriten()
            await self.suche.laden()

    # --- Beliebtheit und Verbreitung ----------------------------------------------------------------------------------

    async def _zahlen(self, familien: Iterable[Familie]) -> dict[str, Nutzung]:
        zahlen = await self.bestand.nutzung()
        return {f.kennung: zahlen.get(nutzung.schluessel(f.name)) or Nutzung() for f in familien}

    async def _nutzung_holen(self, k: Kontext) -> dict[str, object]:
        await k.fortschritt(0, "Fragt die Quellen", phase="holen")
        zahlen = await nutzung.holen(self._transport)
        async with self._schreiben:
            await self.bestand.nutzung_setzen(zahlen.beliebtheit, zahlen.verbreitung)
            await self._stufen_erneuern()
        return {"beliebtheit": len(zahlen.beliebtheit or {}), "verbreitung": len(zahlen.verbreitung or {}),
                "fehler": zahlen.fehler}

    async def _stufen_erneuern(self) -> None:
        raenge = stufen.raenge(await self._zahlen(self.suche.familien.values()))
        eigene, von_hand = stufen.kategorien(self.werk), await self.eigenes.einordnungen()
        neu = {}
        for nummer, f in self.suche.familien.items():
            bisher = [e for e in self.suche.einordnungen.get(nummer, []) if e.kategorie not in eigene]
            neu[nummer] = zusammenfuehren(bisher, stufen.einordnen(self.werk, raenge[f.kennung]), von_hand.get(f.kennung, {}))
        await self.bestand.einordnung_ersetzen(neu)
        await self.suche.einordnung_neu_laden()
        self.suche.raenge = raenge

    async def nutzung_von(self, familie: Familie) -> Nutzung:
        return (await self._zahlen([familie]))[familie.kennung]

    # --- Auskunft -----------------------------------------------------------------------------------------------------

    def _ordner_meldung(self) -> str:
        if self.wurzel is None:
            return "Der Ordner der Sammlung ist noch nicht eingestellt."
        try:
            git_sammlung.pruefen(self.wurzel)
        except git_sammlung.SammlungFehler as f:
            return str(f)
        return ""

    async def angaben(self) -> Bestandsangaben:
        stand = await self.bestand.stand()
        return Bestandsangaben(
            familien=len(self.suche.familien), ausgeblendet=len(self.suche.ausgeblendet & self.suche.nummern.keys()),
            dateien=sum(len(f.schnitte) for f in self.suche.familien.values()),
            groesse=sum(s.groesse for f in self.suche.familien.values() for s in f.schnitte),
            eigene=sum(f.eigen is not None for f in self.suche.familien.values()),
            ordner=str(self.wurzel or ""), ordner_meldung=await asyncio.to_thread(self._ordner_meldung),
            commit=stand.get("commit", ""), eingelesen=stand.get("eingelesen", ""),
            veraltet=bool(stand) and stand.get("abdruck") != abdruck())

    def nummer(self, kennung: str) -> int:
        if kennung not in self.suche.nummern:
            raise SchriftUnbekannt(f"Die Schrift {kennung} gibt es nicht.")
        return self.suche.nummern[kennung]

    def familie(self, kennung: str) -> Familie:
        return self.suche.familien[self.nummer(kennung)]

    def datei(self, kennung: str, name: str) -> Path:
        """Weg einer Schriftdatei; nur Dateien, die der Index kennt."""
        if name not in {s.datei for s in self.familie(kennung).schnitte}:
            raise SchriftUnbekannt(f"Die Datei {name} gehört nicht zu {kennung}.")
        if kennung.startswith(f"{EIGEN}/"):
            try:
                return self.ablage.ordner(kennung) / name
            except NichtDa as f:
                raise SchriftUnbekannt(str(f)) from f
        return self.ordner(kennung) / name

    def ordner(self, kennung: str) -> Path:
        """Der Ordner einer Schrift aus der Sammlung, bei einer festgehaltenen der aufgehobene."""
        if fest := self.festgehalten.ordner(kennung):
            return fest
        if self.wurzel is None:
            raise SchriftUnbekannt("Der Ordner der Sammlung ist noch nicht eingestellt.")
        return self.wurzel / kennung

    def griffbereit(self, kennung: str, name: str) -> Path:
        """Wie `datei`, aber von der eigenen Platte; aus der Sammlung wird sie dafür einmal geholt."""
        datei = self.datei(kennung, name)
        if kennung.startswith(f"{EIGEN}/") or self.festgehalten.ordner(kennung):
            return datei
        return self.handlager.holen(datei, next(s.groesse for s in self.familie(kennung).schnitte if s.datei == name))

    def nach_name(self, name: str) -> Familie | None:
        """Wie Webseiten Schriften nennen. Bei gleichem Namen geht die Sammlung vor, damit eingebundene Seiten bleiben, wie sie sind."""
        gesucht = " ".join(name.split()).casefold()
        passend = [f for f in self.suche.familien.values() if f.name.casefold() == gesucht]
        return min(passend, key=lambda f: f.eigen is not None, default=None)

    def besetzung(self, thema: Thema) -> list[tuple[Rolle, Familie]]:
        """Rollen mit ihrer Schrift; eine Schrift, die gerade nicht im Katalog steht, fehlt."""
        return [(r, self.familie(r.familie)) for r in thema.rollen if r.familie in self.suche.nummern]

    # --- Favoriten ----------------------------------------------------------------------------------------------------

    async def merken(self, kennung: str, an: bool) -> None:
        self.nummer(kennung)
        await self.eigenes.merken(kennung, an)
        self.suche.favoriten = await self.eigenes.favoriten()

    # --- Ausblenden ---------------------------------------------------------------------------------------------------

    async def ausblenden(self, kennung: str, aus: bool) -> None:
        """Nimmt eine Schrift aus Katalog und Suche oder zeigt sie wieder. Eingebundene Seiten bekommen sie weiter."""
        self.nummer(kennung)
        await (self.eigenes.ausblenden(kennung) if aus else self.eigenes.einblenden(kennung))
        self.suche.ausgeblendet = await self.eigenes.ausgeblendete()

    # --- Einordnung von Hand ------------------------------------------------------------------------------------------

    async def einordnen(self, kennung: str, kategorie: str, wert: int | None) -> list[Einordnung]:
        """`wert` None entfernt die Kategorie, auch wenn die Regeln sie vergeben."""
        nummer = self.nummer(kennung)
        if kategorie not in self.werk.nach_id:
            raise SchriftUnbekannt(f"Die Kategorie {kategorie} gibt es nicht.")
        async with self._schreiben:
            await self.eigenes.einordnen(kennung, kategorie, wert)
            neu = zusammenfuehren(self.suche.einordnungen.get(nummer, []), [], {kategorie: wert})
            await self.bestand.einordnung_ersetzen({nummer: neu})
            await self.suche.einordnung_neu_laden()
        return neu
