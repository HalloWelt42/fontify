"""Macht aus Nutzungszahlen Ränge und aus Rängen Kategorien ("Sehr beliebt", "Selten"). Die Grenzen stehen in regeln.toml.

Gezählt wird nur unter den Schriften der eigenen Sammlung. Ohne Zahl gibt es weder Rang noch Kategorie."""

from __future__ import annotations

from collections.abc import Mapping

from app.modell.schrift import Einordnung, Nutzung, Rang

from .ordner import Regelwerk

ZAHLEN = ("beliebtheit", "verbreitung")


def raenge(nutzung: Mapping[str, Nutzung]) -> dict[str, Rang]:
    """Rang je Kennung, 1 ist die höchste Zahl. Gleiche Zahlen teilen sich einen Rang."""
    ergebnis = {k: Rang() for k in nutzung}
    for zahl in ZAHLEN:
        werte = {k: w for k, n in nutzung.items() if (w := getattr(n, zahl)) is not None}
        erster: dict[int, int] = {}
        for platz, wert in enumerate(sorted(werte.values(), reverse=True), start=1):
            erster.setdefault(wert, platz)
        for k, wert in werte.items():
            setattr(ergebnis[k], zahl, erster[wert])
    return ergebnis


def kategorien(werk: Regelwerk) -> set[str]:
    return {k.id for k in werk.kategorie if k.rang_ab}


def einordnen(werk: Regelwerk, rang: Rang) -> list[Einordnung]:
    return [Einordnung(kategorie=k.id, wert=k.rang_wert, herkunft="zahl") for k in werk.kategorie
            if k.rang_ab and (r := getattr(rang, k.gruppe)) is not None
            and r >= k.rang_ab and (not k.rang_bis or r <= k.rang_bis)]
