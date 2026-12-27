"""Liest die Sammlung ein: Angaben lesen, Dateien messen, nach den Regeln einordnen.

Läuft in einem Faden; dazwischen meldet `melden` den Stand und darf abbrechen, indem es wirft."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.einordnung import ordner
from app.katalog.bestand import Eintrag, Neubau
from app.modell.schrift import Messung
from app.sammlung import git_sammlung, sprachen
from app.sammlung.messung import messen

logger = logging.getLogger("fontify.einlesen")
INDEXFASSUNG = "1"                           # erhöhen, wenn sich ändert, was im Index steht oder wie gemessen wird
MELDEN_ALLE = 20                             # Familien

Messungen = dict[str, tuple[int, int, Messung]]


@dataclass
class Fund:
    neubau: Neubau
    fehler: list[str] = field(default_factory=list)
    gemessen: int = 0
    dauer_s: float = 0


def abdruck() -> str:
    """Passt der Index nicht zu diesem Abdruck, muss er neu gebaut werden."""
    return f"{INDEXFASSUNG}-{ordner.abdruck()}"


class _Messwerk:
    """Misst jede Datei höchstens einmal, solange sie sich nicht ändert."""

    def __init__(self, wurzel: Path, bekannt: Messungen) -> None:
        self.wurzel, self.bekannt, self.neue = wurzel, bekannt, {}

    def __call__(self, datei: Path) -> Messung:
        schluessel, s = str(datei.relative_to(self.wurzel)), datei.stat()
        if (alt := self.bekannt.get(schluessel)) and alt[:2] == (s.st_size, s.st_mtime_ns):
            return alt[2]
        m = messen(datei)
        self.neue[schluessel] = self.bekannt[schluessel] = (s.st_size, s.st_mtime_ns, m)
        return m


def einlesen(wurzel: Path, bekannt: Messungen, melden: Callable[[int, int], None]) -> Fund:
    beginn = time.monotonic()
    git_sammlung.pruefen(wurzel)
    messwerk = _Messwerk(wurzel, bekannt)
    bedarf = sprachen.laden(wurzel)
    einordner = ordner.Einordner(ordner.regelwerk(), git_sammlung.stichworte(wurzel), ordner.nachtrag())
    eintraege, fehler = [], []
    familienordner = git_sammlung.familienordner(wurzel)
    for i, o in enumerate(familienordner):
        if i % MELDEN_ALLE == 0:
            melden(i, len(familienordner))
        try:
            familie = git_sammlung.familie_lesen(o, messwerk)
            messung = messwerk(o / familie.grundschnitt.datei)
        except Exception as f:               # eine kaputte Familie hält die übrigen nicht auf, sie steht im Ergebnis
            logger.warning("%s nicht gelesen: %s", o, f)
            fehler.append(f"{o.parent.name}/{o.name}: {f}")
            continue
        einordnung = einordner.einordnen(familie, messung)
        eintraege.append(Eintrag(familie, einordnung, sprachen.moegliche(bedarf, messung.zeichen()), messung.bereiche))
    if not eintraege:
        raise git_sammlung.SammlungFehler("Keine einzige Schrift ließ sich lesen. Der bisherige Index bleibt.")
    stand = {"abdruck": abdruck(), "ordner": str(wurzel), "commit": git_sammlung.stand(wurzel),
             "eingelesen": datetime.now(UTC).isoformat(timespec="seconds"),
             "dateien": str(sum(len(e.familie.schnitte) for e in eintraege)),
             "groesse": str(sum(s.groesse for e in eintraege for s in e.familie.schnitte))}
    return Fund(Neubau(eintraege, [b.sprache for b in bedarf], sprachen.systemnamen(wurzel), stand, messwerk.neue),
                fehler, len(messwerk.neue), time.monotonic() - beginn)
