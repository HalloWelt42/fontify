"""Versteht Suchwörter: ordnet sie Kategorien und Sprachen zu, auf Deutsch und Englisch, gebeugt und zusammengesetzt."""

from __future__ import annotations

import re
import tomllib
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import get_close_matches
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.einordnung.ordner import Regelwerk
from app.modell.schrift import Sprache

DATEI = Path(__file__).with_name("suche.toml")
WORT = re.compile(r"[^\W_]+", re.UNICODE)


class Punkte(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ganzer_name: int
    name_beginnt: int
    wort_im_namen: int
    sprache: int
    gestalter: int
    kategorie: int
    beschreibung: int


class Suchregeln(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fuellworte: list[str]
    anhaengsel: list[str]
    endungen: list[str]
    stamm_mindestens: int
    teilwort_mindestens: int
    punkte: Punkte


def suchregeln() -> Suchregeln:
    return Suchregeln.model_validate(tomllib.loads(DATEI.read_text(encoding="utf-8")))


def worte(text: str) -> list[str]:
    """Kleingeschriebene Wörter ohne Zeichen über den Buchstaben (ä wird a, é wird e), wie im Volltext."""
    zerlegt = unicodedata.normalize("NFKD", text.casefold())
    return WORT.findall("".join(c for c in zerlegt if not unicodedata.combining(c)))


@dataclass
class Bedeutung:
    kategorien: set[str] = field(default_factory=set)
    sprachen: set[str] = field(default_factory=set)

    def dazu(self, andere: Bedeutung) -> None:
        self.kategorien |= andere.kategorien
        self.sprachen |= andere.sprachen

    def __bool__(self) -> bool:
        return bool(self.kategorien or self.sprachen)


@dataclass
class Begriff:
    """Ein Suchbegriff: ein Wort oder mehrere, die zusammen etwas bedeuten ("feste breite")."""
    text: str
    bedeutung: Bedeutung


class Wortschatz:
    def __init__(self, werk: Regelwerk, sprachen: Iterable[Sprache], systeme: dict[str, tuple[str, str]], regeln: Suchregeln) -> None:
        self.regeln = regeln
        self._bedeutung: dict[tuple[str, ...], Bedeutung] = {}
        self._volle: dict[str, Bedeutung] = {}     # einzelne Wörter ungekürzt, für Zusammensetzungen
        self._fuell = {w for f in regeln.fuellworte for w in worte(f)}
        for k in werk.kategorie:
            for wort in (k.de, k.en, *k.worte):
                self._lernen(wort, Bedeutung(kategorien={k.id}))
        je_system: dict[str, set[str]] = {}
        for s in sprachen:
            je_system.setdefault(s.system, set()).add(s.kennung)
            for name in {s.name_de, s.name_en, s.eigenname} - {""}:
                self._lernen(name, Bedeutung(sprachen={s.kennung}))
        for kuerzel, namen in systeme.items():
            for name in namen:
                if kuerzel in je_system:
                    self._lernen(name, Bedeutung(sprachen=je_system[kuerzel]))
        self._laengste = max(map(len, self._bedeutung))

    def _lernen(self, text: str, bedeutung: Bedeutung) -> None:
        teile = worte(text)
        if not teile:
            return
        self._bedeutung.setdefault(tuple(map(self.stamm, teile)), Bedeutung()).dazu(bedeutung)
        if len(teile) == 1 and bedeutung.kategorien:
            self._volle.setdefault(teile[0], Bedeutung()).dazu(bedeutung)

    def stamm(self, wort: str) -> str:
        for e in self.regeln.endungen:
            if wort.endswith(e) and len(wort) - len(e) >= self.regeln.stamm_mindestens:
                return wort[:-len(e)]
        return wort

    def verstehen(self, eingabe: str) -> list[Begriff]:
        """Zerlegt die Eingabe; die längste bekannte Wortfolge gewinnt."""
        teile = worte(eingabe)
        staemme = [self.stamm(t) for t in teile]
        begriffe, i = [], 0
        while i < len(teile):
            for laenge in range(min(self._laengste, len(teile) - i), 1, -1):
                if bekannt := self._bedeutung.get(tuple(staemme[i:i + laenge])):
                    begriffe.append(Begriff(" ".join(teile[i:i + laenge]), bekannt))
                    i += laenge
                    break
            else:
                begriffe.append(Begriff(teile[i], self._einzeln(teile[i], staemme[i])))
                i += 1
        # Füllwörter fallen weg, außer die Eingabe besteht nur aus ihnen
        return [b for b in begriffe if b.text not in self._fuell] or begriffe

    def _einzeln(self, wort: str, stamm: str) -> Bedeutung:
        if bekannt := self._bedeutung.get((stamm,)):
            return bekannt
        for ende in self.regeln.anhaengsel:
            kern = wort.removesuffix(ende)
            if kern != wort and (bekannt := self._bedeutung.get((self.stamm(kern),))):
                return bekannt
        ergebnis = Bedeutung()
        for teil, bedeutung in self._volle.items():
            if len(teil) >= self.regeln.teilwort_mindestens and (wort.startswith(teil) or wort.endswith(teil)):
                ergebnis.dazu(bedeutung)
        return ergebnis

    def aehnliche(self, eingabe: str, namen: Iterable[str]) -> list[str]:
        """Vorschläge bei einem Tippfehler: ähnlich geschriebene Schriftnamen und Suchwörter."""
        auswahl = {" ".join(worte(n)): n for n in [*self._volle, *namen]}
        return [auswahl[t] for t in get_close_matches(" ".join(worte(eingabe)), auswahl, n=5, cutoff=0.75)]
