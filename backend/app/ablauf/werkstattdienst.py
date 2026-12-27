"""Die Werkstatt im Betrieb: Schriftsätze zusammenstellen, Symbole bearbeiten, prüfen, bauen."""

from __future__ import annotations

import asyncio
import hashlib
from collections import OrderedDict

from pydantic import BaseModel

from app.modell.lizenz import lizenzen
from app.modell.symbol import Bearbeitung, Schriftsatz, Symbol, Zeichen, kennname
from app.werkstatt import lizenzpruefung, pakete, schriftbau
from app.werkstatt.bearbeitung import bearbeiten
from app.werkstatt.lizenzpruefung import Konflikt, Pruefung
from app.werkstatt.umriss import SvgFehler

from .schriftsaetze import SatzFehler, Schriftsaetze
from .symboldienst import Symboldienst

BAUTEN_GEMERKT = 8
ERSATZ_JE_ZEICHEN = 3


class ZeichenSicht(BaseModel):
    id: str
    name: str
    zeichen: int
    suchworte: str
    quelle: str
    satz_name: str
    urheber: str
    lizenz: str
    lizenz_name: str
    bearbeitung: Bearbeitung
    bild: str                                # fertiges SVG, genau wie es in die Schrift kommt
    linie: float                             # Linienbreite des Originals; 0: Flächen
    bunt: bool
    verlauf: bool
    einbindung: str
    fehler: str = ""


class SatzKurz(BaseModel):
    id: str
    name: str
    vorsilbe: str
    geaendert: str
    anzahl: int
    quellen: list[str] = []                  # welche Symbole schon darin sind, für die Markierung im Raster


class SatzSicht(BaseModel):
    id: str
    name: str
    vorsilbe: str
    geaendert: str
    zeichen: list[ZeichenSicht]
    pruefung: Pruefung
    css: str                                 # Adresse zum Einbinden im eigenen Netz


class Ersatz(BaseModel):
    zeichen: str
    vorschlaege: list[Symbol]


class Werkstatt:
    def __init__(self, ablage: Schriftsaetze, symbole: Symboldienst) -> None:
        self.ablage, self.symbole = ablage, symbole
        self._bauten: OrderedDict[str, schriftbau.Bau] = OrderedDict()

    async def uebersicht(self) -> list[SatzKurz]:
        return [SatzKurz(id=s.id, name=s.name, vorsilbe=s.vorsilbe, geaendert=s.geaendert, anzahl=len(s.zeichen),
                         quellen=[z.quelle for z in s.zeichen if z.quelle]) for s in await self.ablage.alle()]

    async def ansicht(self, kennung: str) -> SatzSicht:
        satz = await self.ablage.einer(kennung)
        zeichen = await asyncio.to_thread(lambda: [_sicht(satz, z) for z in satz.zeichen])
        return SatzSicht(id=satz.id, name=satz.name, vorsilbe=satz.vorsilbe, geaendert=satz.geaendert, zeichen=zeichen,
                         pruefung=lizenzpruefung.pruefen(satz.zeichen), css=f"/iconfont/{satz.id}/{satz.vorsilbe}.css")

    # --- Zusammenstellen ----------------------------------------------------------------------------------------------

    async def anlegen(self, name: str) -> str:
        return await self.ablage.anlegen(name.strip(), kennname(name, "schriftsatz"))

    async def umbenennen(self, kennung: str, name: str, vorsilbe: str | None) -> None:
        satz = await self.ablage.einer(kennung)
        await self.ablage.umbenennen(kennung, name.strip(), kennname(vorsilbe, satz.vorsilbe) if vorsilbe else satz.vorsilbe)

    async def uebernehmen(self, kennung: str, symbole: list[str]) -> list[str]:
        """Nimmt Symbole aus dem Symbolpaket auf, je `set:name`. Was schon darin ist, kommt nicht doppelt."""
        vorhanden = {z.quelle for z in (await self.ablage.einer(kennung)).zeichen}
        neue = []
        for quelle in dict.fromkeys(symbole):
            if quelle in vorhanden:
                continue
            satz, _, name = quelle.partition(":")
            symbol, angaben = await self.symbole.symbol(satz, name), self.symbole.satz(satz)
            neue.append(await self._geprueft(Zeichen(
                id="", name=kennname(name), zeichen=0, quelle=quelle, suchworte=name.replace("-", " "), satz_name=angaben.name,
                urheber=angaben.urheber, urheber_adresse=angaben.urheber_adresse, lizenz=angaben.lizenz, svg=symbol.svg)))
        return await self.ablage.aufnehmen(kennung, neue) if neue else []

    async def hochladen(self, kennung: str, name: str, svg: str, lizenz: str, urheber: str) -> str:
        if lizenz not in lizenzen():
            raise SatzFehler("Diese Lizenz kennt Fontify nicht.")
        z = await self._geprueft(Zeichen(id="", name=kennname(name), zeichen=0, suchworte=name, urheber=urheber.strip(), lizenz=lizenz, svg=svg))
        return (await self.ablage.aufnehmen(kennung, [z]))[0]

    async def _geprueft(self, z: Zeichen) -> Zeichen:
        try:
            await asyncio.to_thread(bearbeiten, z.svg, z.bearbeitung)
        except SvgFehler as f:
            raise SatzFehler(f"{z.name}: {f}") from f
        return z

    # --- Bearbeiten ---------------------------------------------------------------------------------------------------

    async def bearbeiten(self, kennung: str, zeichen: str, name: str | None, suchworte: str | None, bearbeitung: Bearbeitung | None) -> None:
        aenderung: dict[str, object] = {}
        if name is not None:
            aenderung["name"] = kennname(name)
        if suchworte is not None:
            aenderung["suchworte"] = suchworte.strip()
        if bearbeitung is not None:
            z = next((z for z in (await self.ablage.einer(kennung)).zeichen if z.id == zeichen), None)
            if z:
                await self._geprueft(z.model_copy(update={"bearbeitung": bearbeitung}))
            aenderung["bearbeitung"] = bearbeitung
        await self.ablage.aendern(kennung, zeichen, aenderung)

    async def ersatz(self, kennung: str) -> list[Ersatz]:
        """Zu jedem Zeichen mit unpassender Lizenz gleichnamige Symbole, die passen."""
        satz = await self.ablage.einer(kennung)
        p, nach_id = lizenzpruefung.pruefen(satz.zeichen), {z.id: z for z in satz.zeichen}
        konflikte: list[Konflikt] = p.konflikte
        passend = lizenzpruefung.vertraeglich(p.lizenz) if p.lizenz else set()
        ergebnis = []
        for z in (nach_id[i] for k in konflikte for i in k.zeichen):
            name = z.quelle.partition(":")[2] or z.name
            ergebnis.append(Ersatz(zeichen=z.id, vorschlaege=await self.symbole.ersatz(name, passend, ERSATZ_JE_ZEICHEN)))
        return ergebnis

    async def ersetzen(self, kennung: str, zeichen: str, quelle: str) -> None:
        """Tauscht das Bild eines Zeichens aus; Name, Stelle und Bearbeitung bleiben."""
        satz, _, name = quelle.partition(":")
        symbol, angaben = await self.symbole.symbol(satz, name), self.symbole.satz(satz)
        await self.ablage.aendern(kennung, zeichen, {
            "quelle": quelle, "satz_name": angaben.name, "urheber": angaben.urheber, "urheber_adresse": angaben.urheber_adresse,
            "lizenz": angaben.lizenz, "svg": symbol.svg, "bearbeitung": Bearbeitung()})

    # --- Bauen --------------------------------------------------------------------------------------------------------

    async def packen(self, kennung: str, art: pakete.Paketart) -> tuple[str, bytes]:
        satz = await self._nicht_leer(kennung)
        return f"{satz.vorsilbe}-{art}.zip", await asyncio.to_thread(pakete.packen, satz, art)

    async def css(self, kennung: str) -> str:
        satz = await self._nicht_leer(kennung)
        return schriftbau.css(satz, f"/iconfont/{satz.id}/{abdruck(satz)}/{satz.vorsilbe}.woff2")

    async def webschrift(self, kennung: str) -> tuple[str, bytes]:
        """Abdruck und Schrift des heutigen Stands."""
        satz = await self._nicht_leer(kennung)
        schluessel = abdruck(satz)
        if schluessel not in self._bauten:
            self._bauten[schluessel] = await asyncio.to_thread(schriftbau.bauen, satz)
            if len(self._bauten) > BAUTEN_GEMERKT:
                self._bauten.popitem(last=False)
        self._bauten.move_to_end(schluessel)
        return schluessel, self._bauten[schluessel].woff2

    async def _nicht_leer(self, kennung: str) -> Schriftsatz:
        satz = await self.ablage.einer(kennung)
        if not satz.zeichen:
            raise SatzFehler("Der Schriftsatz ist noch leer. Nimm zuerst ein Symbol auf.")
        return satz


def abdruck(satz: Schriftsatz) -> str:
    return hashlib.sha256(satz.model_dump_json(exclude={"geaendert"}).encode()).hexdigest()[:16]


def _sicht(satz: Schriftsatz, z: Zeichen) -> ZeichenSicht:
    gemeinsam = z.model_dump(exclude={"svg", "urheber_adresse"})
    lizenz_name, einbindung = lizenzen()[z.lizenz].name, schriftbau.einbindung(satz, z)
    try:
        f = bearbeiten(z.svg, z.bearbeitung)
    except SvgFehler as fehler:
        return ZeichenSicht(**gemeinsam, lizenz_name=lizenz_name, einbindung=einbindung, bild="", linie=0, bunt=False, verlauf=False,
                            fehler=str(fehler))
    return ZeichenSicht(**gemeinsam, lizenz_name=lizenz_name, einbindung=einbindung, bild=f.svg(), linie=round(f.linie, 3), bunt=f.bunt,
                        verlauf=f.verlauf)
