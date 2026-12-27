"""Was ein Symbol zeigt, ohne die Angabe, wie es gezeichnet ist: "home-outline" und "home-filled-24" meinen beide "home". So
genügt der semantischen Suche ein Eintrag je Begriff statt je Symbol."""

from __future__ import annotations

import sqlite3
from array import array
from pathlib import Path

from .bestand import namen_lesen
from .ordnung import Ordnung


def kern(name: str, stilworte: frozenset[str]) -> str:
    return " ".join(w for w in name.split("-") if w not in stilworte and not w.isdigit()) or name.replace("-", " ")


def sammeln(datei: Path, saetze: set[int], ordnung: Ordnung) -> dict[str, array]:
    """Je Begriff die Nummern seiner Symbole in der Reihenfolge der Sets (läuft im Faden)."""
    stilworte = frozenset(ordnung.stilworte)
    ergebnis: dict[str, array] = {}
    v = sqlite3.connect(f"file:{datei}?mode=ro", uri=True)
    try:
        for nummer, satz, name in namen_lesen(v):
            if satz in saetze:
                ergebnis.setdefault(kern(name, stilworte), array("q")).append(nummer)
    finally:
        v.close()
    return ergebnis
