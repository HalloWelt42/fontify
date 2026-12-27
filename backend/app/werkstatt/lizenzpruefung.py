"""Prüft, ob sich die Lizenzen der Teile eines Werks vertragen, und unter welcher es steht: die Symbole einer Icon-Font oder
die Schriften einer gemischten Schrift.

Die Regeln stehen in lizenzen.toml. Das Ergebnis hilft beim Auswählen und ersetzt keine Rechtsberatung."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Protocol

from pydantic import BaseModel

from app.modell.lizenz import lizenzen


class Teilwerk(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def lizenz(self) -> str: ...


class Lizenzanteil(BaseModel):
    lizenz: str
    name: str
    anzahl: int


class Konflikt(BaseModel):
    zeichen: list[str]                       # Kennungen der Teile, die nicht passen
    lizenz: str
    grund: str


class Pruefung(BaseModel):
    lizenz: str = ""                         # unter dieser Lizenz steht das Ganze; leer: jeder Teil behält seine eigene
    name: str = ""
    anteile: list[Lizenzanteil] = []
    kommerziell: bool = True
    bedingungen: list[str] = []
    konflikte: list[Konflikt] = []


def pruefen(zeichen: Iterable[Teilwerk]) -> Pruefung:
    zeichen, alle = list(zeichen), lizenzen()
    zahl = Counter(z.lizenz for z in zeichen)
    ergebnis = Pruefung(
        anteile=[Lizenzanteil(lizenz=k, name=alle[k].name, anzahl=n) for k, n in zahl.most_common()],
        kommerziell=all(alle[k].kommerziell for k in zahl),
        bedingungen=list(dict.fromkeys(b for k in zahl for b in alle[k].de.bedingungen)))
    gleiche = [k for k in zahl if alle[k].gleiche_weitergabe]
    if not gleiche:
        return ergebnis

    def passt(k: str, ganzes: str) -> bool:
        return k == ganzes or k in alle[ganzes].vertraegt

    # die Lizenz, zu der die meisten Teile passen; bei Gleichstand die mit dem höheren Vorrang
    ganzes = max(gleiche, key=lambda g: (sum(n for k, n in zahl.items() if passt(k, g)), alle[g].vorrang))
    ergebnis.lizenz, ergebnis.name = ganzes, alle[ganzes].name
    ergebnis.konflikte = [Konflikt(lizenz=k, zeichen=[z.id for z in zeichen if z.lizenz == k], grund=_grund(k, ganzes))
                          for k in zahl if not passt(k, ganzes)]
    return ergebnis


def fuer_ein_werk(p: Pruefung) -> str:
    """Eine Schriftdatei trägt genau eine Lizenz. Verlangt keine, dass das Ganze unter ihr steht, gilt die mit den meisten Pflichten."""
    return p.lizenz or max((a.lizenz for a in p.anteile), key=lambda k: lizenzen()[k].vorrang, default="")


def vertraeglich(ganzes: str) -> set[str]:
    """Lizenzen, deren Werke statt eines unpassenden infrage kommen."""
    return {ganzes, *lizenzen()[ganzes].vertraegt}


def _grund(k: str, ganzes: str) -> str:
    alle = lizenzen()
    eine, andere = alle[k], alle[ganzes]
    if k == "unbekannt":
        return "Ohne bekannte Lizenz ist offen, was erlaubt ist."
    if not eine.kommerziell:
        return f"{eine.name} verbietet kommerzielle Nutzung, {andere.name} muss sie erlauben."
    if eine.gleiche_weitergabe:
        return f"{eine.name} und {andere.name} verlangen beide, dass das ganze Werk unter ihnen steht."
    return f"{eine.name} stellt Bedingungen, die {andere.name} nicht zulässt."
