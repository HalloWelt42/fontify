"""Eigene Schriften aus der Werkstatt: mischen, zuschneiden, Stärken festlegen, umbenennen, prüfen, bauen. Das Ergebnis steht als
eigene Schrift im Katalog und lässt sich dort benutzen wie jede andere."""

from __future__ import annotations

import asyncio
import hashlib
import io
from collections import OrderedDict
from pathlib import Path

from pydantic import BaseModel

from appkern.app import Geruest
from appkern.auftraege import Art, Auftrag, Kontext, Phase

from app.beschaffung.ablage import UNBEKANNT
from app.einstellungen import AppEinstellungen
from app.modell.lizenz import lizenzen
from app.modell.mischung import Mischung, Plan, Teil
from app.modell.schrift import Eigenangaben, Familie
from app.modell.zeichensaetze import FEHLENDE, GRUPPEN, ZEICHENSAETZE
from app.sammlung.messung import bereiche
from app.werkstatt import beilagen, lizenzpruefung, schriftmischer
from app.werkstatt.lizenzpruefung import Pruefung
from app.werkstatt.schriftmischer import STAERKE, Angaben, MischFehler, Quelle

from .katalogdienst import Katalogdienst, SchriftUnbekannt
from .schriftsaetze import Mischungen, SatzFehler, SatzUnbekannt

BAUEN = "schrift_bauen"
STUFEN = range(100, 1000, 100)
NORMAL = 400
PROBEN_GEMERKT = 24
VORSCHLAEGE = 3
UNBEKANNTE_LIZENZ = lizenzen()[UNBEKANNT]
ANTEIL_BAUEN = 0.95


class Achsensicht(BaseModel):
    name: str
    titel: str
    von: float
    bis: float
    wert: float


class TeilSicht(Teil):
    schriftname: str
    gestalter: str = ""
    lizenz: str = ""
    lizenz_name: str = ""
    achsenwahl: list[Achsensicht] = []
    hat_kursiv: bool = False
    zeichen: list[tuple[int, int]] = []      # was tatsächlich von hier kommt, als Bereiche
    anzahl: int = 0
    wirkt: int = 100                         # tatsächliche Größe in Prozent
    fehler: str = ""                         # warum dieser Teil gerade nicht zu haben ist


class MischungSicht(BaseModel):
    id: str
    name: str
    geaendert: str
    teile: list[TeilSicht]
    staerken: list[int]
    kursiv: bool
    zeichen: list[str]
    moegliche_staerken: list[int]
    kann_variabel: bool
    kann_kursiv: bool
    pruefung: Pruefung
    hindernis: str = ""                      # warum sich die Schrift so nicht bauen lässt
    ergebnis: str = ""                       # Kennung im Katalog, leer: noch nicht gebaut oder dort gelöscht
    aktuell: bool = False                    # die gebaute Schrift entspricht dem Plan
    abdruck: str


class MischungKurz(BaseModel):
    id: str
    name: str
    geaendert: str
    anzahl: int


class Ersatzschrift(BaseModel):
    kennung: str
    name: str
    lizenz_name: str


class ErsatzFuer(BaseModel):
    familie: str
    vorschlaege: list[Ersatzschrift]


class Bauwunsch(BaseModel):
    mischung: str


class _Beitrag(BaseModel):
    """Für die Lizenzprüfung: eine Schrift mit ihrer Lizenz."""
    id: str
    lizenz: str


class Mischdienst:
    def __init__(self, geruest: Geruest[AppEinstellungen], katalog: Katalogdienst, ablage: Mischungen) -> None:
        self.geruest, self.katalog, self.ablage = geruest, katalog, ablage
        self._proben: OrderedDict[tuple[object, ...], bytes] = OrderedDict()
        self._probe_sperre = asyncio.Lock()  # beim Ziehen am Regler kommen viele Proben; eine nach der anderen genügt

    def arten(self) -> list[Art]:
        return [Art(BAUEN, "Schrift bauen", self._bauen, eingabe=Bauwunsch, gegenstand=lambda e: Bauwunsch.model_validate(e).mischung,
                    phasen=[Phase(schluessel="bauen", titel="Schnitte bauen", symbol="hammer"),
                            Phase(schluessel="aufnehmen", titel="In den Katalog aufnehmen", symbol="font")])]

    # --- Zusammenstellen ----------------------------------------------------------------------------------------------

    async def uebersicht(self) -> list[MischungKurz]:
        return [MischungKurz(id=m.id, name=m.name, geaendert=m.geaendert, anzahl=len(m.teile)) for m in await self.ablage.alle()]

    async def anlegen(self, name: str, familie: str) -> MischungSicht:
        plan = self._stimmig(Plan(name=name, teile=[Teil(familie=familie)]))
        return await self._sicht(await self.ablage.anlegen(plan))

    async def ansicht(self, kennung: str) -> MischungSicht:
        return await self._sicht(await self.ablage.eine(kennung))

    async def aendern(self, kennung: str, aenderung: dict[str, object]) -> MischungSicht:
        bisher = await self.ablage.eine(kennung)
        plan = Plan.model_validate({**bisher.model_dump(include=set(Plan.model_fields)), **aenderung})
        if "teile" in aenderung:
            bekannt = {t.familie for t in bisher.teile}
            for t in plan.teile:
                if t.familie not in bekannt:
                    self.katalog.nummer(t.familie)
        if aenderung.keys() & {"teile", "staerken", "kursiv"}:
            plan = self._stimmig(plan)
        return await self._sicht(await self.ablage.aendern(kennung, {k: getattr(plan, k) for k in Plan.model_fields}))

    def _stimmig(self, plan: Plan) -> Plan:
        """Nur Stärken, die es gibt; variabel bleibt eine Schrift nur für sich allein, denn verschiedene Achsen lassen sich nicht mischen."""
        try:
            f = self.katalog.familie(plan.teile[0].familie)
        except SchriftUnbekannt:
            return plan                      # die Grundschrift fehlt gerade; ihre Wahl bleibt stehen, bis sie wieder da ist
        moeglich, wunsch = _staerken(f), sorted(set(plan.staerken))
        if wunsch or not _kann_variabel(plan, f):
            wunsch = [s for s in wunsch if s in moeglich] or [min(moeglich, key=lambda s: abs(s - NORMAL))]
        return plan.model_copy(update={"staerken": wunsch, "kursiv": plan.kursiv and _hat_kursiv(f)})

    async def loeschen(self, kennung: str) -> None:
        """Löscht nur den Plan; die gebaute Schrift bleibt im Katalog."""
        await self.ablage.loeschen(kennung)

    # --- Quellen ------------------------------------------------------------------------------------------------------

    def _quelle(self, t: Teil, staerke: int, kursiv: bool) -> Quelle:
        f = self.katalog.familie(t.familie)
        try:
            datei = self.katalog.griffbereit(f.kennung, f.schnitt_zu(staerke, kursiv or t.kursiv).datei)
        except OSError as e:
            raise MischFehler(f"Die Datei von {f.name} ist gerade nicht erreichbar.") from e
        return Quelle(datei, achsen={**t.achsen, STAERKE: float(staerke)}, groesse=t.groesse / 100 if t.groesse else None)

    def _quellen(self, plan: Plan, staerke: int, kursiv: bool) -> list[Quelle]:
        """Je Teil die Datei und die Zeichen, die er beiträgt. Der Zuschnitt des Ganzen gilt auch
        für ihre Gruppen, es sei denn, eine liegt ganz außerhalb: Griechisch in einer deutschen Schrift ist gewollt."""
        quellen = [self._quelle(t, staerke, kursiv) for t in plan.teile]
        satz = frozenset(ord(c) for z in plan.zeichen for c in ZEICHENSAETZE[z][1]) if plan.zeichen else None
        belegt = [schriftmischer.befund(q.datei).zeichen for q in quellen]
        grund = belegt[0] if satz is None else belegt[0] & (satz | _einzeln(plan.teile[0]))
        vergeben, zeichen = set(belegt[0]), [grund]
        gewaehlt = [frozenset(c for g in t.gruppen for c in _gruppe(g, satz)) | _einzeln(t) for t in plan.teile[1:]]
        for wahl, da in zip(gewaehlt, belegt[1:], strict=True):
            vergeben |= wahl & da
        for t, wahl, da in zip(plan.teile[1:], gewaehlt, belegt[1:], strict=True):
            eigene = wahl & da
            if FEHLENDE in t.gruppen:
                eigene |= frozenset((da if satz is None else da & satz) - vergeben)
                vergeben |= eigene
            zeichen.append(eigene)
        return [Quelle(q.datei, z, q.achsen, q.groesse) for q, z in zip(quellen, zeichen, strict=True)]

    # --- Ansicht ------------------------------------------------------------------------------------------------------

    async def _sicht(self, m: Mischung) -> MischungSicht:
        familien = [self._familie_oder_nichts(t) for t in m.teile]
        teile, fehler = await asyncio.to_thread(self._teile, m, familien)
        grund = familien[0]
        pruefung = lizenzpruefung.pruefen(self._beitraege(m))
        ergebnis = m.ergebnis if m.ergebnis in self.katalog.suche.nummern else ""
        hindernis = fehler or next((t.fehler for t in teile if t.fehler), "") or await asyncio.to_thread(self._hindernis, m, pruefung)
        return MischungSicht(
            id=m.id, name=m.name, geaendert=m.geaendert, teile=teile, staerken=m.staerken, kursiv=m.kursiv, zeichen=m.zeichen,
            moegliche_staerken=_staerken(grund) if grund else m.staerken, kann_variabel=grund is not None and _kann_variabel(m, grund),
            kann_kursiv=grund is not None and _hat_kursiv(grund), pruefung=pruefung, hindernis=hindernis, ergebnis=ergebnis,
            aktuell=bool(ergebnis) and m.gebaut == abdruck(m), abdruck=abdruck(m))

    def _familie_oder_nichts(self, t: Teil) -> Familie | None:
        try:
            return self.katalog.familie(t.familie)
        except SchriftUnbekannt:
            return None

    def _beitraege(self, plan: Plan) -> list[_Beitrag]:
        return [_Beitrag(id=f.kennung, lizenz=f.lizenz if f.lizenz in lizenzen() else UNBEKANNT)
                for f in {t.familie: self._familie_oder_nichts(t) for t in plan.teile}.values() if f]

    def _teile(self, m: Mischung, familien: list[Familie | None]) -> tuple[list[TeilSicht], str]:
        staerke, fehler = _vertreter(m), ""
        try:
            quellen: list[Quelle] | None = self._quellen(m, staerke, False)
        except (MischFehler, SchriftUnbekannt) as f:
            quellen, fehler = None, str(f)
        vergeben, eigene = set[int](), [frozenset[int]()] * len(m.teile)
        for i in reversed(range(len(m.teile))) if quellen else ():
            assert quellen is not None and quellen[i].zeichen is not None
            eigene[i] = quellen[i].zeichen - vergeben
            vergeben |= eigene[i]
        sichten = []
        for i, (t, f) in enumerate(zip(m.teile, familien, strict=True)):
            if f is None:
                sichten.append(TeilSicht(**t.model_dump(), schriftname=t.familie, fehler=f"Die Schrift {t.familie} steht nicht mehr im Katalog."))
                continue
            s = TeilSicht(**t.model_dump(), schriftname=f.name, gestalter=f.gestalter, lizenz=f.lizenz,
                          lizenz_name=lizenzen().get(f.lizenz, UNBEKANNTE_LIZENZ).name, hat_kursiv=_hat_kursiv(f))
            if quellen:
                q = quellen[i]
                s.achsenwahl = [Achsensicht(name=a.name, titel=a.titel, von=a.von, bis=a.bis, wert=t.achsen.get(a.name, a.vorgabe))
                                for a in schriftmischer.befund(q.datei).achsen if a.name != STAERKE]
                s.zeichen, s.anzahl = bereiche(eigene[i]), len(eigene[i])
                s.wirkt = round(100 * (q.groesse or (schriftmischer.angleichung(quellen[0], q) if i else 1)))
            sichten.append(s)
        return sichten, fehler

    def _hindernis(self, m: Mischung, p: Pruefung) -> str:
        if p.konflikte:
            return p.konflikte[0].grund
        gleich = [f for f in self.katalog.suche.familien.values() if f.name.casefold() == m.name.casefold() and f.kennung != m.ergebnis]
        if gleich:
            return f"{m.name} heißt schon eine Schrift im Katalog. Gib deiner einen anderen Namen."
        for t in m.teile:
            f = self.katalog.familie(t.familie)
            if n := next((n for n in sorted(self._reserviert(f)) if beilagen.traegt(m.name, n)), None):
                return f"{n} ist ein geschützter Name von {f.name}. Gib deiner Schrift einen anderen Namen."
        return ""

    def _reserviert(self, f: Familie) -> set[str]:
        """Aus dem Vermerk in der Datei und dem Lizenztext daneben. Die Ubuntu-Lizenz schützt den Namen immer."""
        datei = self.katalog.griffbereit(f.kennung, f.grundschnitt.datei)
        texte = [schriftmischer.befund(datei).urheber] + [d.read_text(encoding="utf-8", errors="replace").split("-----")[0]
                                                          for n in ("OFL.txt", "LIZENZ.txt") if (d := datei.with_name(n)).is_file()]
        return {n for t in texte for n in beilagen.reservierte_namen(t)} | ({f.name} if f.lizenz == "ufl" else set())

    async def ersatz(self, kennung: str) -> list[ErsatzFuer]:
        """Zu jeder Schrift mit unpassender Lizenz ähnliche, die passen: nach gemeinsamen Kategorien, dann nach Beliebtheit."""
        m = await self.ablage.eine(kennung)
        p, suche = lizenzpruefung.pruefen(self._beitraege(m)), self.katalog.suche
        passend, drin = lizenzpruefung.vertraeglich(p.lizenz) if p.lizenz else set(), {t.familie for t in m.teile}

        def vorschlaege(familie: str) -> list[Ersatzschrift]:
            merkmale = {e.kategorie: e.wert for e in suche.einordnungen.get(self.katalog.nummer(familie), [])}

            def naehe(nummer: int) -> int:
                return sum(min(e.wert, merkmale.get(e.kategorie, 0)) for e in suche.einordnungen.get(nummer, []))
            wahl = [(n, f) for n, f in suche.familien.items() if f.lizenz in passend and f.kennung not in drin | suche.ausgeblendet]
            wahl.sort(key=lambda x: (-naehe(x[0]), getattr(suche.raenge.get(x[1].kennung), "beliebtheit", None) or len(suche.familien)))
            return [Ersatzschrift(kennung=f.kennung, name=f.name, lizenz_name=lizenzen()[f.lizenz].name) for _, f in wahl[:VORSCHLAEGE]]
        return await asyncio.to_thread(lambda: [ErsatzFuer(familie=k, vorschlaege=vorschlaege(k)) for c in p.konflikte for k in c.zeichen])

    # --- Probe --------------------------------------------------------------------------------------------------------

    async def probe(self, kennung: str, staerke: int, kursiv: bool, text: str) -> bytes:
        """Die Schrift, wie sie gebaut würde, aber nur mit den Zeichen von `text`. So ist jede Änderung sofort zu sehen."""
        m = await self.ablage.eine(kennung)
        zeichen = frozenset(map(ord, text))
        schluessel = (abdruck(m), staerke, kursiv, zeichen)
        async with self._probe_sperre:
            if schluessel not in self._proben:
                self._proben[schluessel] = await asyncio.to_thread(self._probe, m, staerke, kursiv, zeichen)
                if len(self._proben) > PROBEN_GEMERKT:
                    self._proben.popitem(last=False)
            self._proben.move_to_end(schluessel)
            return self._proben[schluessel]

    def _probe(self, m: Mischung, staerke: int, kursiv: bool, zeichen: frozenset[int]) -> bytes:
        grund, *teile = [Quelle(q.datei, (q.zeichen or frozenset()) & zeichen, q.achsen, q.groesse) for q in self._quellen(m, staerke, kursiv)]
        f, ziel = schriftmischer.bauen(grund, teile, Angaben(m.name, staerke, kursiv, [], "", "", "", "")), io.BytesIO()
        f.flavor = "woff2"
        f.save(ziel)
        return ziel.getvalue()

    # --- Bauen --------------------------------------------------------------------------------------------------------

    async def bauen_beginnen(self, kennung: str, von: str) -> Auftrag:
        m = await self.ablage.eine(kennung)
        if hindernis := (await self._sicht(m)).hindernis:
            raise SatzFehler(hindernis)
        return await self.geruest.auftraege.einreihen(BAUEN, Bauwunsch(mischung=kennung), titel=f"{m.name} bauen", von=von)

    async def _bauen(self, k: Kontext) -> dict[str, object]:
        m = await self.ablage.eine(Bauwunsch.model_validate(k.eingabe).mischung)
        sicht = await self._sicht(m)
        if sicht.hindernis:
            raise SatzFehler(sicht.hindernis)
        lizenz = lizenzen()[lizenzpruefung.fuer_ein_werk(sicht.pruefung)]
        schnitte = [(s, kursiv) for s in m.staerken or [0] for kursiv in ((False, True) if m.kursiv else (False,))]
        arbeit = await asyncio.to_thread(self.katalog.ablage.arbeitsordner)
        try:
            dateien = []
            for i, (staerke, kursiv) in enumerate(schnitte):
                await k.pruefen()
                await k.fortschritt(ANTEIL_BAUEN * i / len(schnitte), f"{i + 1} von {len(schnitte)}", phase="bauen")
                dateien.append(await asyncio.to_thread(self._schnitt, m, sicht, staerke, kursiv, arbeit))
            await k.pruefen()
            await k.fortschritt(ANTEIL_BAUEN, "In den Katalog aufnehmen", phase="aufnehmen")
            familien = [self.katalog.familie(t.familie) for t in m.teile]
            angaben = [(f.name, _urheber(f), lizenzen().get(f.lizenz, UNBEKANNTE_LIZENZ)) for f in familien]
            dateien.append(await asyncio.to_thread(beilagen.lizenzbeilage, arbeit, lizenz, angaben))
            # Ist die frühere Fassung im Katalog gelöscht, entsteht eine neue mit eigener Adresse
            familie = await asyncio.to_thread(self.katalog.ablage.einsetzen, dateien, arbeit, Eigenangaben(art="werkstatt"), lizenz.id,
                                              familien[0], sicht.ergebnis)
            await self.katalog.aufnehmen([familie])
            await self._vermerken(m, familie.kennung)
        finally:
            await asyncio.to_thread(self.katalog.ablage.verwerfen_arbeit, arbeit)
        return {"schrift": familie.kennung, "schnitte": len(schnitte)}

    async def _vermerken(self, m: Mischung, ergebnis: str) -> None:
        try:
            await self.ablage.aendern(m.id, {"ergebnis": ergebnis, "gebaut": abdruck(m)})
        except SatzUnbekannt:                # der Plan wurde während des Baus gelöscht; die fertige Schrift bleibt
            pass

    def _schnitt(self, m: Mischung, sicht: MischungSicht, staerke: int, kursiv: bool, ordner: Path) -> Path:
        """`staerke` 0: variabel."""
        familien = [self.katalog.familie(t.familie) for t in m.teile]
        lizenz = lizenzen()[lizenzpruefung.fuer_ein_werk(sicht.pruefung)]
        angaben = Angaben(familie=m.name, staerke=staerke or NORMAL, kursiv=kursiv, urheber=[_urheber(f) for f in familien],
                          gestalter=", ".join(dict.fromkeys(f.gestalter for f in familien if f.gestalter)), lizenz=lizenz.name, lizenz_adresse=lizenz.adresse,
                          beschreibung="Zusammengestellt aus " + ", ".join(dict.fromkeys(f.name for f in familien)))
        grund, *teile = self._quellen(m, staerke or NORMAL, kursiv)
        try:
            f = schriftmischer.bauen(grund, teile, angaben) if staerke else schriftmischer.verengen(grund, angaben)
            datei = ordner / f"{schriftmischer.dateiname(m.name, staerke or NORMAL, kursiv)}.ttf"
            f.save(datei)
        except MischFehler:
            raise
        except Exception as e:               # fremde Schriften scheitern auf jede erdenkliche Art
            raise MischFehler(f"{schriftmischer.schnittname(staerke or NORMAL, kursiv)} ließ sich aus {', '.join(f.name for f in familien)} nicht bauen: {e}") from e
        return datei

    async def umrisse(self, kennung: str, ziel: Path) -> str:
        """Schreibt die Umrisse der gebauten Schrift als ZIP nach `ziel` und liefert ihren Namen."""
        m = await self.ablage.eine(kennung)
        if m.ergebnis not in self.katalog.suche.nummern:
            raise SatzFehler("Baue die Schrift zuerst, dann gibt es ihre Umrisse.")
        f = self.katalog.familie(m.ergebnis)
        await asyncio.to_thread(beilagen.umrisse, [self.katalog.datei(f.kennung, s.datei) for s in f.schnitte], ziel)
        return f.name


def abdruck(plan: Plan) -> str:
    return hashlib.sha256(plan.model_dump_json(include=set(Plan.model_fields)).encode()).hexdigest()[:16]


def _einzeln(t: Teil) -> frozenset[int]:
    return frozenset(ord(c) for c in t.einzeln if not c.isspace())


def _gruppe(gruppe: str, satz: frozenset[int] | None) -> frozenset[int]:
    alle = frozenset(map(ord, GRUPPEN[gruppe][1]))
    return alle if satz is None else alle & satz or alle


def _urheber(f: Familie) -> str:
    return next((s.urheber for s in f.schnitte if s.urheber), "")


def _achse(f: Familie) -> tuple[float, float] | None:
    return next(((a.von, a.bis) for a in f.achsen if a.name == STAERKE), None)


def _staerken(f: Familie) -> list[int]:
    if a := _achse(f):
        return [s for s in STUFEN if a[0] <= s <= a[1]] or [round(a[0])]
    aufrecht = {s.staerke for s in f.schnitte if s.stil == "normal"}
    return sorted(aufrecht or {s.staerke for s in f.schnitte})


def _kann_variabel(plan: Plan, f: Familie) -> bool:
    return len(plan.teile) == 1 and _achse(f) is not None


def _hat_kursiv(f: Familie) -> bool:
    return {s.stil for s in f.schnitte} == {"normal", "italic"}


def _vertreter(plan: Plan) -> int:
    """Die Stärke, an der Zeichen und Größe gemessen werden."""
    return min(plan.staerken, key=lambda s: abs(s - NORMAL)) if plan.staerken else NORMAL


