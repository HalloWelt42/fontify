"""Was sich in der Sammlung geändert hat und noch nicht übernommen ist."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Art = Literal["neu", "geaendert", "entfaellt"]


class Neuerung(BaseModel):
    kennung: str
    name: str
    art: Art
    schriftdateien: bool = True              # False: nur Beschreibung, Angaben oder Lizenztext
    schnitte: int = 0
    variabel: bool = False


class Neuerungsstand(BaseModel):
    """Ergebnis des letzten Nachsehens."""
    nachgesehen: str = ""
    bisher: str = ""                         # Commit der Sammlung, mit dem verglichen wurde
    neu: str = ""
    datum: str = ""
    dateien: list[str] = []                  # alle Wege, die das Update anfasst
    familien: list[Neuerung] = []
    symbolpaket: str = ""                    # neueste Fassung des Symbolpakets
    fehler: str = ""
    begonnen: str = ""                       # Commit, dessen Übernahme angefangen, aber noch nicht fertig ist


class Unterschied(BaseModel):
    version_alt: str = ""
    version_neu: str = ""
    anders: list[int] = []                   # anders gezeichnet, als Zeichennummern
    breite: list[int] = []                   # anderer Abstand zum nächsten Zeichen: Text kann anders umbrechen
    neu: list[int] = []
    weg: list[int] = []
    staerke: int | None = None               # die Stärke, in der die Änderungen am besten zu sehen sind; None: nicht verstellbar
