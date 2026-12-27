"""Liest die Sammlung ein: Angaben lesen, Dateien messen, nach den Regeln einordnen.

Läuft in einem Faden; dazwischen meldet `melden` den Stand und darf abbrechen, indem es wirft."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.einordnung import ordner
from app.katalog.bestand import Eintrag, Neubau
from app.modell.schrift import Familie, Messung
from app.sammlung import git_sammlung, sprachen
from app.sammlung.messung import messen

logger = logging.getLogger("fontify.einlesen")
INDEXFASSUNG = "2"                           # erhöhen, wenn sich ändert, was im Index steht oder wie gemessen wird
EIGEN = "eigen"                              # unter diesem Namen stehen Messungen eigener Dateien
MELDEN_ALLE = 20                             # Familien

Messungen = dict[str, tuple[int, int, Messung]]
Eigene = Sequence[tuple[Familie, Path]]      # eigene Schriften mit ihrem Ordner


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

    def __init__(self, wurzel: Path | None, bekannt: Messungen) -> None:
        self.wurzel, self.bekannt, self.neue = wurzel, bekannt, {}

    def __call__(self, datei: Path) -> Messung:
        drin = self.wurzel is not None and datei.is_relative_to(self.wurzel)
        schluessel, s = str(datei.relative_to(self.wurzel) if drin else Path(EIGEN, datei.parent.name, datei.name)), datei.stat()
        if (alt := self.bekannt.get(schluessel)) and alt[:2] == (s.st_size, s.st_mtime_ns):
            return alt[2]
        m = messen(datei)
        self.neue[schluessel] = self.bekannt[schluessel] = (s.st_size, s.st_mtime_ns, m)
        return m


def _eigene_lesen(eigene: Eigene, vorbilder: Mapping[str, Familie], messwerk: _Messwerk, einordner: ordner.Einordner,
                  moegliche: Callable[[set[int]], list[str]]) -> list[Eintrag]:
    """Gibt es in der Sammlung eine gleichnamige Schrift, gelten ihre Angaben zur Art; geschätzt wird nur, was niemand weiß."""
    eintraege = []
    for familie, wo in eigene:
        if vorbild := vorbilder.get(familie.name.casefold()):
            familie = familie.model_copy(update={"arten": vorbild.arten, "klassen": vorbild.klassen, "strich": vorbild.strich,
                                                 "gestalter": familie.gestalter or vorbild.gestalter})
        messung = messwerk(wo / familie.grundschnitt.datei)
        eintraege.append(Eintrag(familie, einordner.einordnen(familie, messung), moegliche(messung.zeichen()), messung.bereiche))
    return eintraege


def eigene_lesen(eigene: Eigene, wurzel: Path | None, sammlung: Sequence[Familie],
                 bedarf: Mapping[str, str]) -> list[Eintrag]:
    """Nur eigene Schriften, ohne die Sammlung neu zu lesen."""
    def moegliche(zeichen: set[int]) -> list[str]:
        belegt = {chr(c) for c in zeichen}
        return [k for k, noetig in bedarf.items() if belegt.issuperset(noetig)]
    einordner = ordner.Einordner(ordner.regelwerk(), git_sammlung.stichworte(wurzel) if wurzel else {}, ordner.nachtrag())
    return _eigene_lesen(eigene, _vorbilder(sammlung), _Messwerk(wurzel, {}), einordner, moegliche)


def _vorbilder(familien: Sequence[Familie]) -> dict[str, Familie]:
    return {f.name.casefold(): f for f in familien if f.eigen is None}


def einlesen(wurzel: Path, eigene: Eigene, bekannt: Messungen, melden: Callable[[int, int], None], festgehalten: Mapping[str, Path] | None = None) -> Fund:
    """`festgehalten`: Familien, für die statt der Sammlung eine aufgehobene Fassung gilt."""
    beginn = time.monotonic()
    git_sammlung.pruefen(wurzel)
    messwerk = _Messwerk(wurzel, bekannt)
    bedarf = sprachen.laden(wurzel)
    einordner = ordner.Einordner(ordner.regelwerk(), git_sammlung.stichworte(wurzel), ordner.nachtrag())
    eintraege, fehler = [], []
    je_kennung = {f"{o.parent.name}/{o.name}": o for o in git_sammlung.familienordner(wurzel)} | dict(festgehalten or {})
    familienordner = list(je_kennung.values())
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
    eintraege += _eigene_lesen(eigene, _vorbilder([e.familie for e in eintraege]), messwerk, einordner,
                               lambda zeichen: sprachen.moegliche(bedarf, zeichen))
    stand = {"abdruck": abdruck(), "ordner": str(wurzel), "commit": git_sammlung.stand(wurzel),
             "eingelesen": datetime.now(UTC).isoformat(timespec="seconds")}
    return Fund(Neubau(eintraege, [b.sprache for b in bedarf], sprachen.systemnamen(wurzel), stand, messwerk.neue,
                       {b.sprache.kennung: "".join(map(chr, sorted(b.zeichen))) for b in bedarf}),
                fehler, len(messwerk.neue), time.monotonic() - beginn)
