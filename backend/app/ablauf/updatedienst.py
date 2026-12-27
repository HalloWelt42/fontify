"""Updates der Sammlung: regelmäßig nachsehen, zeigen, was sich ändert, und auf Wunsch übernehmen. Von selbst wird nie etwas
übernommen. Einzelne Schriften lassen sich festhalten; für sie gilt dann weiter die bisherige Fassung."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path, PurePosixPath

import httpx
from pydantic import BaseModel

from appkern.app import Geruest
from appkern.app.begleiter import Begleiter
from appkern.auftraege import Art, Auftrag, Kontext, Phase

from app.beschaffung import klon
from app.beschaffung.neuerungen import NeuerungFehler, Neuerungen
from app.einstellungen import AppEinstellungen
from app.modell.neuerung import Neuerung, Neuerungsstand, Unterschied
from app.modell.schrift import Familie, Schnitt
from app.sammlung import angaben, git_sammlung, unterschied
from app.sammlung.messung import messen
from app.symbole import paket

from .katalogdienst import Katalogdienst, SchriftUnbekannt
from .schriftsaetze import Mischungen
from .symboldienst import Symboldienst

logger = logging.getLogger("fontify.updates")
NACHSEHEN, UPDATE, PROBEN = "updates_nachsehen", "update", "proben"
TAKT = {"taeglich": timedelta(days=1), "woechentlich": timedelta(days=7), "monatlich": timedelta(days=30)}
NACH_START_S, BLICK_S = 120, 1800            # erster Blick auf die Uhr nach dem Start, danach alle halbe Stunde
NACH_FEHLER = timedelta(hours=6)
VON_SELBST = "Zeitplan"
SCHRIFTENDUNGEN = (".ttf", ".otf")
NICHTS_NEUES = "Bei dieser Schrift gibt es nichts Neues."

Probe = Callable[[Path], Awaitable[object]]


class Nutzer(BaseModel):
    """Wo eine Schrift vorkommt."""
    art: str                                 # favorit, thema, mischung
    id: str = ""
    name: str = ""


class NeuerungSicht(Neuerung):
    benutzt: list[Nutzer] = []
    festgehalten: bool = False
    uebernommen: bool = False                # die Sammlung hat die neue Fassung schon, nur diese Schrift ist festgehalten


class Updates(BaseModel):
    nachgesehen: str = ""
    moeglich: bool = False                   # die Sammlung ist ein Klon, Fontify kann sie erneuern
    meldung: str = ""
    wartet: bool = False                     # es gibt einen neueren Stand der Sammlung
    datum: str = ""
    familien: list[NeuerungSicht] = []
    symbole_hier: str = ""
    symbole_neu: str = ""                    # leer: nichts Neues
    anzahl: int = 0                          # für die Zahl am Zahnrad


class Schnittvergleich(BaseModel):
    staerke: int
    kursiv: bool
    neu: bool = False                        # diesen Schnitt gab es bisher nicht
    unterschied: Unterschied = Unterschied()


class Neuerungsblick(BaseModel):
    neuerung: NeuerungSicht
    gestalter: str = ""
    lizenz_alt: str = ""
    lizenz_neu: str = ""
    beschreibung: str = ""
    schnitte: list[Schnittvergleich] = []
    zeichen: list[tuple[int, int]] = []       # bei einer neuen Schrift ihre Zeichen als Bereiche
    entfallen: list[str] = []                # Schnitte, die es nicht mehr gibt


@lru_cache(maxsize=64)
def _vergleich(alt: Path, _a: int, neu: Path, _n: int) -> Unterschied:
    return unterschied.vergleichen(alt, neu)


class Updatedienst(Begleiter):
    def __init__(self, geruest: Geruest[AppEinstellungen], katalog: Katalogdienst, symbole: Symboldienst, mischungen: Mischungen, probe: Probe,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.geruest, self.katalog, self.symbole, self.mischungen = geruest, katalog, symbole, mischungen
        self._probe, self._transport = probe, transport
        self.neuerungen = Neuerungen(geruest.daten / "neuerungen")
        self._uhr: asyncio.Task | None = None
        self._stand = Neuerungsstand()

    def arten(self) -> list[Art]:
        return [Art(NACHSEHEN, "Nach Updates sehen", self._nachsehen, gegenstand=lambda _e: NACHSEHEN,
                    phasen=[Phase(schluessel="fragen", titel="Quellen fragen", symbol="magnifying-glass")]),
                Art(UPDATE, "Update übernehmen", self._uebernehmen, nach_neustart="fortsetzen", gegenstand=lambda _e: UPDATE,
                    phasen=[Phase(schluessel="holen", titel="Sammlung erneuern", symbol="download")]),
                Art(PROBEN, "Vorschauen vorbereiten", self._proben, nach_neustart="fortsetzen",
                    phasen=[Phase(schluessel="bauen", titel="Vorschauen", symbol="font")])]

    # --- Lebenszyklus -------------------------------------------------------------------------------------------------

    async def starten(self) -> None:
        self._stand = await asyncio.to_thread(self.neuerungen.stand)
        self._uhr = asyncio.create_task(self._regelmaessig(), name="updates")

    async def stoppen(self) -> None:
        if self._uhr:
            self._uhr.cancel()
            await asyncio.gather(self._uhr, return_exceptions=True)

    async def _regelmaessig(self) -> None:
        await asyncio.sleep(NACH_START_S)
        while True:
            try:
                if self.faellig(datetime.now(UTC)):
                    await self.nachsehen_beginnen(VON_SELBST)
            except Exception:  # noqa: BLE001 - die Uhr läuft weiter, auch wenn ein Blick scheitert
                logger.exception("Nach Updates sehen")
            await asyncio.sleep(BLICK_S)

    def faellig(self, jetzt: datetime) -> bool:
        takt = TAKT.get(self.geruest.einstellungen.stand.updates_nachsehen)
        if takt is None or (self.katalog.wurzel is None and not self.symbole.stand().fassung):
            return False
        zuletzt = self._stand.nachgesehen
        return not zuletzt or jetzt - datetime.fromisoformat(zuletzt) >= (NACH_FEHLER if self._stand.fehler else takt)

    def _merken(self, stand: Neuerungsstand) -> None:
        self._stand = stand
        self.neuerungen.merken(stand)

    # --- Nachsehen ----------------------------------------------------------------------------------------------------

    async def nachsehen_beginnen(self, von: str) -> Auftrag:
        return await self.geruest.auftraege.einreihen(NACHSEHEN, {"von_selbst": von == VON_SELBST}, titel="Nach Updates sehen", von=von)

    async def _nachsehen(self, k: Kontext) -> dict[str, object]:
        await k.fortschritt(None, "Fragt die Quelle der Sammlung", phase="fragen")
        stand = self._stand.model_copy(update={"nachgesehen": datetime.now(UTC).isoformat(timespec="seconds"), "fehler": ""})
        fehler = []
        try:
            stand = stand.model_copy(update=await self._schriften())
        except (NeuerungFehler, git_sammlung.SammlungFehler) as f:
            fehler.append(str(f))
        await k.fortschritt(None, "Fragt nach dem Symbolpaket", phase="fragen")
        if self.symbole.stand().fassung:
            try:
                stand.symbolpaket = (await paket.nachsehen(self._transport)).fassung
            except paket.PaketFehler as f:
                fehler.append(str(f))
        stand.fehler = " ".join(fehler)
        await asyncio.to_thread(self._merken, stand)
        if fehler and not k.eingabe.get("von_selbst"):
            raise NeuerungFehler(stand.fehler)        # wer selbst nachsieht, soll es gleich erfahren
        return {"familien": len(stand.familien), "symbolpaket": stand.symbolpaket, "fehler": stand.fehler}

    async def _schriften(self) -> dict[str, object]:
        wurzel = self.katalog.wurzel
        if wurzel is None or not (bisher := await asyncio.to_thread(git_sammlung.stand, wurzel)):
            return {"bisher": "", "neu": "", "dateien": [], "familien": []}
        gefunden = await self.neuerungen.nachsehen(self.geruest.einstellungen.stand.sammlung_quelle, bisher)
        return {"bisher": bisher, "neu": gefunden.commit, "datum": gefunden.datum, "dateien": [w for _, w in gefunden.dateien],
                "familien": await self._familien(gefunden.commit, gefunden.dateien)}

    async def _familien(self, commit: str, dateien: list[tuple[str, str]]) -> list[Neuerung]:
        je: dict[str, list[tuple[str, str]]] = {}
        for art, weg in dateien:
            teile = PurePosixPath(weg).parts
            if len(teile) > 2 and teile[0] in git_sammlung.LIZENZORDNER:
                je.setdefault("/".join(teile[:2]), []).append((art, weg))
        texte = await self.neuerungen.texte(commit, [f"{k}/{git_sammlung.ANGABEN}" for k in je])
        ergebnis = []
        for kennung, liste in je.items():
            schriften = {art for art, weg in liste if weg.lower().endswith(SCHRIFTENDUNGEN)}
            bekannt = self.katalog.suche.nummern.get(kennung)
            text = texte.get(f"{kennung}/{git_sammlung.ANGABEN}")
            if text is None and bekannt is None:
                continue                      # ein Ordner ohne Angaben, den es hier noch nie gab
            a = angaben.lesen(text) if text else {}
            alt = self.katalog.suche.familien[bekannt] if bekannt is not None else None
            entfaellt = text is None and schriften == {"D"}
            ergebnis.append(Neuerung(
                kennung=kennung, name=angaben.text(a, "name", alt.name if alt else kennung), art="entfaellt" if entfaellt else "geaendert" if alt else "neu",
                schriftdateien=bool(schriften), schnitte=len(angaben.bloecke(a, "fonts")) or (len(alt.schnitte) if alt else 0),
                variabel=bool(angaben.bloecke(a, "axes"))))
        return sorted(ergebnis, key=lambda n: n.name.casefold())

    # --- Ansehen ------------------------------------------------------------------------------------------------------

    async def sicht(self) -> Updates:
        stand, hier = self._stand, self.symbole.stand().fassung
        commit = (await self.katalog.bestand.stand()).get("commit", "")
        wartet = bool(stand.neu) and stand.neu != stand.bisher and (stand.bisher == commit or bool(stand.begonnen))
        fest, benutzt = self.katalog.festgehalten.alle(), await self._benutzt()
        liste = [NeuerungSicht(**n.model_dump(), benutzt=benutzt.get(n.kennung, []), festgehalten=n.kennung in fest) for n in stand.familien] if wartet else []
        uebrig = sorted(fest.keys() - {n.kennung for n in liste})
        fehlt = await asyncio.to_thread(self._fehlt_in_sammlung, uebrig)
        for kennung in uebrig:
            if kennung in self.katalog.suche.nummern:
                f = self.katalog.familie(kennung)
                liste.append(NeuerungSicht(kennung=kennung, name=f.name, art="entfaellt" if kennung in fehlt else "geaendert", schnitte=len(f.schnitte), variabel=bool(f.achsen),
                                           benutzt=benutzt.get(kennung, []), festgehalten=True, uebernommen=True))
        symbole_neu = stand.symbolpaket if hier and stand.symbolpaket != hier else ""
        return Updates(nachgesehen=stand.nachgesehen, moeglich=bool(commit),
                       meldung=stand.fehler or ("" if commit or self.katalog.wurzel is None else "Der Ordner der Sammlung ist kein Git-Klon. Fontify kann ihn deshalb nicht erneuern."),
                       wartet=wartet, datum=stand.datum if wartet else "", familien=liste, symbole_hier=hier, symbole_neu=symbole_neu,
                       anzahl=sum(not n.uebernommen for n in liste) + bool(symbole_neu))

    def _fehlt_in_sammlung(self, kennungen: list[str]) -> set[str]:
        wurzel = self.katalog.wurzel
        if not kennungen or wurzel is None or not wurzel.is_dir():
            return set()                      # ein Laufwerk, das gerade fehlt, sagt nichts über seine Schriften
        return {k for k in kennungen if not (wurzel / k).is_dir()}

    async def _benutzt(self) -> dict[str, list[Nutzer]]:
        ergebnis: dict[str, list[Nutzer]] = {}
        for f in await self.katalog.eigenes.favoriten():
            ergebnis.setdefault(f, []).append(Nutzer(art="favorit"))
        for t in await self.katalog.eigenes.themen():
            for f in {r.familie for r in t.rollen}:
                ergebnis.setdefault(f, []).append(Nutzer(art="thema", id=t.id, name=t.name))
        for m in await self.mischungen.alle():
            for f in {x.familie for x in m.teile}:
                ergebnis.setdefault(f, []).append(Nutzer(art="mischung", id=m.id, name=m.name))
        return ergebnis

    async def _eine(self, kennung: str) -> NeuerungSicht:
        if n := next((n for n in (await self.sicht()).familien if n.kennung == kennung), None):
            return n
        raise SchriftUnbekannt(NICHTS_NEUES)

    async def _neuer_ordner(self, n: NeuerungSicht) -> Path:
        if not n.uebernommen:
            return await self.neuerungen.familie(self._stand.neu, n.kennung)
        if self.katalog.wurzel is None:
            raise SchriftUnbekannt("Der Ordner der Sammlung ist noch nicht eingestellt.")
        return self.katalog.wurzel / n.kennung

    async def _neue_familie(self, n: NeuerungSicht) -> tuple[Path, Familie]:
        ordner = await self._neuer_ordner(n)
        return ordner, await asyncio.to_thread(git_sammlung.familie_lesen, ordner, messen)

    async def neue_datei(self, kennung: str, staerke: int, kursiv: bool) -> Path:
        ordner, familie = await self._neue_familie(await self._eine(kennung))
        return ordner / familie.schnitt_zu(staerke, kursiv).datei

    async def blick(self, kennung: str) -> Neuerungsblick:
        """Alt neben neu. Die neue Fassung wird dafür einmal geladen."""
        n = await self._eine(kennung)
        alt = self.katalog.familie(kennung) if n.art != "neu" else None
        if n.art == "entfaellt":
            return Neuerungsblick(neuerung=n, gestalter=alt.gestalter, lizenz_alt=alt.lizenz)
        ordner, neu = await self._neue_familie(n)
        schnitte = []
        for s in _verschiedene(neu):
            frueher = next((a for a in alt.schnitte if (a.stil, a.staerke) == (s.stil, s.staerke)), None) if alt else None
            v = Schnittvergleich(staerke=s.staerke, kursiv=s.stil == "italic", neu=frueher is None)
            if frueher and n.schriftdateien:
                v.unterschied = await asyncio.to_thread(self._gemessen, self.katalog.griffbereit(kennung, frueher.datei), ordner / s.datei)
            schnitte.append(v)
        zeichen = (await asyncio.to_thread(messen, ordner / neu.grundschnitt.datei)).bereiche if alt is None else []
        geblieben = {(s.stil, s.staerke) for s in neu.schnitte}
        return Neuerungsblick(neuerung=n, gestalter=neu.gestalter, lizenz_alt=alt.lizenz if alt else "", lizenz_neu=neu.lizenz, beschreibung=neu.beschreibung,
                              schnitte=schnitte, zeichen=zeichen, entfallen=[a.voller_name or a.datei for a in (alt.schnitte if alt else []) if (a.stil, a.staerke) not in geblieben])

    @staticmethod
    def _gemessen(alt: Path, neu: Path) -> Unterschied:
        return _vergleich(alt, alt.stat().st_mtime_ns, neu, neu.stat().st_mtime_ns)

    # --- Festhalten ---------------------------------------------------------------------------------------------------

    async def festhalten(self, kennung: str) -> None:
        await self._eine(kennung)
        if kennung in self.katalog.suche.nummern:
            await asyncio.to_thread(self.katalog.festgehalten.halten, kennung, self.katalog.ordner(kennung))

    async def loesen(self, kennung: str, von: str) -> Auftrag | None:
        """Die Schrift folgt wieder der Sammlung. Hat die schon eine neuere Fassung, wird neu eingelesen."""
        fest, wurzel = self.katalog.festgehalten, self.katalog.wurzel
        if not fest.ordner(kennung):
            return None
        anders = wurzel is not None and await asyncio.to_thread(fest.unterscheidet_sich, kennung, wurzel / kennung)
        await asyncio.to_thread(fest.loesen, kennung)
        return await self.katalog.einlesen_beginnen(von) if anders else None

    # --- Übernehmen ---------------------------------------------------------------------------------------------------

    async def uebernehmen_beginnen(self, von: str) -> Auftrag:
        if not (await self.sicht()).wartet:
            raise NeuerungFehler("Es gibt gerade nichts zu übernehmen.")
        return await self.geruest.auftraege.einreihen(UPDATE, titel="Update übernehmen", von=von)

    async def _uebernehmen(self, k: Kontext) -> dict[str, object]:
        stand, wurzel = self._stand, self.katalog.wurzel
        if wurzel is None or not stand.neu or stand.neu == stand.bisher:
            return {"familien": 0}

        async def melden(anteil: float, meldung: str) -> None:
            await k.pruefen()
            await k.fortschritt(anteil, meldung, phase="holen")

        async def schreibt() -> None:
            await asyncio.to_thread(self._merken, stand.model_copy(update={"begonnen": stand.neu}))

        await melden(0, "Beginnt")
        await klon.erneuern(wurzel, self.geruest.einstellungen.stand.sammlung_quelle, stand.neu, stand.dateien, melden, schreibt,
                             fortsetzen=bool(stand.begonnen))
        fest = self.katalog.festgehalten.alle()
        neue = [n.kennung for n in stand.familien if n.art != "entfaellt" and n.schriftdateien and n.kennung not in fest]
        await asyncio.to_thread(self._merken, Neuerungsstand(nachgesehen=stand.nachgesehen, bisher=stand.neu, neu=stand.neu, symbolpaket=stand.symbolpaket))
        await self.neuerungen.leeren()
        await self.katalog.einlesen_beginnen(von="Update")
        if neue:
            await self.geruest.auftraege.einreihen(PROBEN, {"kennungen": neue}, titel="Vorschauen vorbereiten", von="Update")
        return {"familien": len(stand.familien)}

    async def _proben(self, k: Kontext) -> dict[str, object]:
        """Baut die kleinen Vorschauen im Voraus, damit der Katalog auch bei neuen Schriften sofort etwas zeigt."""
        kennungen = [n for n in k.eingabe["kennungen"] if n in self.katalog.suche.nummern]
        gebaut = 0
        for i, kennung in enumerate(kennungen):
            await k.pruefen()
            await k.fortschritt(i / len(kennungen), f"{i} von {len(kennungen)}", phase="bauen")
            try:
                await self._probe(self.katalog.datei(kennung, self.katalog.familie(kennung).grundschnitt.datei))
                gebaut += 1
            except Exception as f:  # noqa: BLE001 - eine Schrift ohne Vorschau hält die übrigen nicht auf
                logger.warning("Vorschau von %s: %s", kennung, f)
        return {"vorschauen": gebaut}


def _verschiedene(familie: Familie) -> list[Schnitt]:
    """Je Richtung und Stärke einer; das ist auch das, was der Katalog zeigt."""
    je: dict[tuple[str, int], Schnitt] = {}
    for s in familie.schnitte:
        je.setdefault((s.stil, s.staerke), s)
    return sorted(je.values(), key=lambda s: (s.stil == "italic", s.staerke))
