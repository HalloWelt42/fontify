"""Ordnet jede Familie ein: beliebig viele Kategorien, nach den Regeln in regeln.toml.

Reihenfolge der Quellen für die Stimmung: eigene Stichwörter, dann die der verwandten Familie ("Signika SC" nimmt die
von "Signika"), dann unser eigener Nachtrag in nachtrag.toml für Schriften, zu denen die Sammlung nichts sagt."""

from __future__ import annotations

import hashlib
import re
import tomllib
from collections.abc import Mapping
from functools import cached_property
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.modell.schrift import Einordnung, Familie, Messung

HIER = Path(__file__).parent
REGELN, NACHTRAG = HIER / "regeln.toml", HIER / "nachtrag.toml"
STIMMUNGEN = "/Expressive/"                  # nur Stimmungen gehen an Verwandte über, Formen und Arten nicht
STAERKSTE = 1000

Stichworte = Mapping[str, float]


class Bedingung(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stichwort: str = ""
    ab: float = 50
    art: str = ""
    nicht_art: str = ""
    klasse: str = ""
    strich: str = ""
    name: str = ""
    breite_bis: float = 0
    breite_ab: float = 0
    staerke_bis: int = 0
    staerke_ab: int = 0
    einzige_ab: int = 0
    dabei: int = 0                           # diese Stärke gibt es
    nicht_dabei: int = 0                     # diese Stärke gibt es nicht
    schnitte_ab: int = 0
    wert: int = Field(80, ge=1, le=100)


class Kategorie(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    gruppe: str
    de: str
    en: str
    worte: list[str] = []
    wenn: list[Bedingung] = []
    rang_ab: int = Field(0, ge=0)            # Platz in der Rangliste, nach der die Gruppe heißt; 0: kein Rang
    rang_bis: int = Field(0, ge=0)           # 0: bis zum letzten Platz
    rang_wert: int = Field(80, ge=1, le=100)


class Gruppe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    de: str
    en: str
    auffangen_ab: float = 0


class Regelwerk(BaseModel):
    gruppe: list[Gruppe]
    kategorie: list[Kategorie]

    @cached_property
    def nach_id(self) -> dict[str, Kategorie]:
        return {k.id: k for k in self.kategorie}


def regelwerk() -> Regelwerk:
    werk = Regelwerk.model_validate(tomllib.loads(REGELN.read_text(encoding="utf-8")))
    gruppen = {g.id for g in werk.gruppe}
    if fremd := {k.gruppe for k in werk.kategorie} - gruppen:
        raise ValueError(f"unbekannte Gruppen in {REGELN.name}: {fremd}")
    if len(werk.nach_id) != len(werk.kategorie):
        raise ValueError(f"doppelte Kategorien in {REGELN.name}")
    return werk


def nachtrag() -> dict[str, list[str]]:
    return tomllib.loads(NACHTRAG.read_text(encoding="utf-8"))["familien"]


def abdruck() -> str:
    """Ändert sich, sobald sich die Regeln ändern; dann ist der Suchindex neu zu bauen."""
    return hashlib.sha256(REGELN.read_bytes() + NACHTRAG.read_bytes()).hexdigest()[:12]


def staerken(familie: Familie) -> tuple[int, int, int]:
    """Dünnste und fetteste Stärke, dazu die Zahl der Stärken (stufenlos zählt als beliebig viele)."""
    for a in familie.achsen:
        if a.name == "wght":
            return int(a.von), int(a.bis), STAERKSTE
    werte = {s.staerke for s in familie.schnitte}
    return min(werte), max(werte), len(werte)


class Einordner:
    def __init__(self, werk: Regelwerk, stichworte: Mapping[str, Stichworte], nachtraege: Mapping[str, list[str]]) -> None:
        self.werk = werk
        self.stichworte = stichworte
        self.nachtraege = nachtraege

    def einordnen(self, familie: Familie, messung: Messung) -> list[Einordnung]:
        eigene = self.stichworte.get(familie.name, {})
        gefunden: dict[str, Einordnung] = {}
        for k in self.werk.kategorie:
            if e := self._beste(k, familie, messung, eigene):
                gefunden[k.id] = e
        for kennung in self.nachtraege.get(familie.kennung, []):
            gefunden.setdefault(kennung, Einordnung(kategorie=kennung, wert=70, herkunft="angabe"))
        for g in self.werk.gruppe:
            if g.auffangen_ab and not self._belegt(g.id, gefunden):
                for e in self._auffangen(g, familie, messung, eigene):
                    gefunden[e.kategorie] = e
        return sorted(gefunden.values(), key=lambda e: -e.wert)

    def _belegt(self, gruppe: str, gefunden: Mapping[str, Einordnung]) -> bool:
        return any(self.werk.nach_id[k].gruppe == gruppe for k in gefunden)

    def _beste(self, kategorie: Kategorie, familie: Familie, messung: Messung, worte: Stichworte) -> Einordnung | None:
        treffer = [e for b in kategorie.wenn if (e := pruefen(kategorie.id, b, familie, messung, worte))]
        return max(treffer, key=lambda e: e.wert, default=None)

    def _auffangen(self, gruppe: Gruppe, familie: Familie, messung: Messung, eigene: Stichworte) -> list[Einordnung]:
        """Erst das stärkste eigene Stichwort unter der Schwelle, sonst die Einordnung der verwandten Familie."""
        if e := self._staerkstes(gruppe, eigene):
            return [e]
        geerbt = {w: x for w, x in self._verwandte(familie.name).items() if w.startswith(STIMMUNGEN)}
        kategorien = [k for k in self.werk.kategorie if k.gruppe == gruppe.id]
        treffer = [e for k in kategorien if (e := self._beste(k, familie, messung, geerbt))]
        if not treffer and (e := self._staerkstes(gruppe, geerbt)):
            treffer = [e]
        return [t.model_copy(update={"herkunft": "verwandt"}) for t in treffer]

    def _staerkstes(self, gruppe: Gruppe, worte: Stichworte) -> Einordnung | None:
        werte = {k.id: worte.get(b.stichwort, 0) for k in self.werk.kategorie if k.gruppe == gruppe.id
                 for b in k.wenn if b.stichwort}
        beste = max(werte, key=lambda k: werte[k], default="")
        if not beste or werte[beste] < gruppe.auffangen_ab:
            return None
        return Einordnung(kategorie=beste, wert=_grenze(werte[beste]), herkunft="stichwort")

    def _verwandte(self, name: str) -> Stichworte:
        """Stichwörter der längsten Familie, deren Name am Anfang dieses Namens steht."""
        teile = name.split()
        for laenge in range(len(teile) - 1, 0, -1):
            if werte := self.stichworte.get(" ".join(teile[:laenge])):
                return werte
        return {}


def _grenze(wert: float) -> int:
    return max(1, min(100, round(wert)))


def pruefen(kategorie: str, b: Bedingung, familie: Familie, messung: Messung, worte: Stichworte) -> Einordnung | None:
    duennste, fetteste, anzahl = staerken(familie)
    breite = messung.breite
    zutreffend = (
        (not b.stichwort or worte.get(b.stichwort, 0) >= b.ab)
        and (not b.art or b.art in familie.arten)
        and (not b.nicht_art or b.nicht_art not in familie.arten)
        and (not b.klasse or b.klasse in familie.klassen)
        and (not b.strich or b.strich == familie.strich)
        and (not b.name or re.search(b.name, familie.name) is not None)
        and (not b.breite_bis or (breite is not None and breite <= b.breite_bis))
        and (not b.breite_ab or (breite is not None and breite >= b.breite_ab))
        and (not b.staerke_bis or duennste <= b.staerke_bis)
        and (not b.staerke_ab or fetteste >= b.staerke_ab)
        and (not b.einzige_ab or duennste >= b.einzige_ab)
        and (not b.dabei or duennste <= b.dabei <= fetteste)
        and (not b.nicht_dabei or not duennste <= b.nicht_dabei <= fetteste)
        and (not b.schnitte_ab or anzahl >= b.schnitte_ab))
    if not zutreffend:
        return None
    if b.stichwort:
        return Einordnung(kategorie=kategorie, wert=_grenze(worte[b.stichwort]), herkunft="stichwort")
    gemessen = b.breite_ab or b.breite_bis or b.staerke_ab or b.staerke_bis or b.einzige_ab
    return Einordnung(kategorie=kategorie, wert=b.wert, herkunft="messung" if gemessen else "angabe")
