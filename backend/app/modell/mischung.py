"""Eine eigene Schrift aus der Werkstatt: aus welchen Schriften sie besteht und was sie daraus nimmt."""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from .zeichensaetze import ALLE, GRUPPEN, ZEICHENSAETZE

TEILE_HOECHSTENS = 6
STAERKEN_HOECHSTENS = 9
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=r"\w")]
Staerke = Annotated[int, Field(ge=1, le=1000)]


def _gruppen(gruppen: list[str]) -> list[str]:
    if falsch := [g for g in gruppen if g not in GRUPPEN]:
        raise ValueError(f"Die Zeichengruppe {falsch[0]} gibt es nicht.")
    return gruppen


def _saetze(zeichen: list[str]) -> list[str]:
    if falsch := [z for z in zeichen if z != ALLE and z not in ZEICHENSAETZE]:
        raise ValueError(f"Den Zeichensatz {falsch[0]} gibt es nicht.")
    return [] if ALLE in zeichen else zeichen


Gruppen = Annotated[list[str], AfterValidator(_gruppen)]
Zeichensaetze = Annotated[list[str], AfterValidator(_saetze)]   # leer: alle Zeichen


class Teil(BaseModel):
    """Der erste Teil ist die Grundschrift; bei ihr stehen in `einzeln` Zeichen, die trotz Zuschnitt bleiben."""
    familie: str
    gruppen: Gruppen = []
    einzeln: str = Field("", max_length=500)
    groesse: int | None = Field(None, ge=30, le=300)   # in Prozent; None: an die Grundschrift angleichen
    kursiv: bool = False                     # auch im aufrechten Schnitt die Kursive nehmen
    achsen: dict[str, float] = {}            # feste Werte, außer der Stärke


class Plan(BaseModel):
    """Alles, was am Ergebnis etwas ändert."""
    name: Name
    teile: list[Teil] = Field(min_length=1, max_length=TEILE_HOECHSTENS)
    staerken: list[Staerke] = Field([400], max_length=STAERKEN_HOECHSTENS)   # leer: die Schrift bleibt variabel
    kursiv: bool = False                     # zu jeder Stärke auch die Kursive bauen
    zeichen: Zeichensaetze = []


class Mischung(Plan):
    id: str
    geaendert: str
    ergebnis: str = ""                       # Kennung der gebauten Schrift im Katalog
    gebaut: str = ""                         # Abdruck des Plans, aus dem sie entstand
