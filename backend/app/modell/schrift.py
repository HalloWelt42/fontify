"""Die Begriffe von Fontify: Familie, Schnitt, Achse, Einordnung. Kennt nichts außer sich selbst."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Stil = Literal["normal", "italic"]
Herkunft = Literal["angabe", "stichwort", "messung", "verwandt", "zahl", "hand"]


class Achse(BaseModel):
    """Verstellbare Achse einer variablen Schrift, etwa wght von 400 bis 700."""
    name: str
    von: float
    bis: float


class Schnitt(BaseModel):
    datei: str
    stil: Stil = "normal"
    staerke: int = 400
    voller_name: str = ""
    urheber: str = ""
    groesse: int = 0


class Einordnung(BaseModel):
    """Eine Kategorie einer Familie. `wert` 1 bis 100: wie stark sie zutrifft; `herkunft`: worauf sie beruht."""
    kategorie: str
    wert: int = Field(ge=1, le=100)
    herkunft: Herkunft


class Nutzung(BaseModel):
    """Echte Zahlen aus öffentlichen Quellen; None, wo es keine gibt."""
    beliebtheit: int | None = None           # Downloads der Schriftpakete im letzten Monat
    verbreitung: int | None = None           # Abrufe durch Webseiten im letzten Jahr


class Rang(BaseModel):
    """Platz unter den Schriften der Sammlung, 1 ist ganz oben."""
    beliebtheit: int | None = None
    verbreitung: int | None = None


class Messung(BaseModel):
    """Was sich nur in der Schriftdatei selbst nachsehen lässt."""
    name: str = ""
    urheber: str = ""
    staerke: int = 400
    kursiv: bool = False
    achsen: list[Achse] = []
    bereiche: list[tuple[int, int]] = []     # belegte Zeichen als Bereiche, beide Enden eingeschlossen
    breite: float | None = None              # mittlere Breite lateinischer Kleinbuchstaben im Verhältnis zur x-Höhe

    def zeichen(self) -> set[int]:
        return {c for von, bis in self.bereiche for c in range(von, bis + 1)}


class Eigenangaben(BaseModel):
    """Woher eine eigene Schrift stammt."""
    art: Literal["datei", "github", "werkstatt"] = "datei"
    projekt: str = ""                        # bei GitHub etwa JetBrains/JetBrainsMono
    version: str = ""
    seit: str = ""
    lizenz_aus: Literal["", "datei", "github", "hand"] = ""   # worauf die Angabe der Lizenz beruht


class Familie(BaseModel):
    kennung: str                             # Weg in der Quelle, etwa ofl/caveat
    name: str
    gestalter: str = ""
    lizenz: str = ""                         # Schlüssel aus lizenzen.toml
    hinzugefuegt: str = ""
    arten: list[str] = []                    # Angabe der Sammlung: SANS_SERIF, SERIF, DISPLAY, HANDWRITING, MONOSPACE
    klassen: list[str] = []
    strich: str = ""
    hauptsystem: str = ""                    # Schriftsystem nach ISO 15924, etwa Deva
    schnitte: list[Schnitt] = []
    achsen: list[Achse] = []
    quelle: str = ""
    beschreibung: str = ""
    eigen: Eigenangaben | None = None        # None: aus der Sammlung
    mit_angaben: bool = True                 # False: ohne Angabendatei, alles aus den Schriftdateien gelesen

    @property
    def grundschnitt(self) -> Schnitt:
        """Der Schnitt, der die Familie vertritt: aufrecht und so nah wie möglich an 400."""
        return self.schnitt_zu(400, False)

    def schnitt_zu(self, staerke: int, kursiv: bool) -> Schnitt:
        """Der Schnitt, der dem Wunsch am nächsten kommt; die Richtung geht vor der Stärke."""
        stil = "italic" if kursiv else "normal"
        return min(self.schnitte, key=lambda s: (s.stil != stil, abs(s.staerke - staerke)))


class Rolle(BaseModel):
    """Eine Aufgabe in einem Thema und die Schrift, die sie übernimmt."""
    name: str = Field(min_length=1, max_length=40, pattern=r"\S")
    familie: str
    staerke: int = Field(400, ge=1, le=1000)


class Thema(BaseModel):
    id: str
    name: str
    geaendert: str
    rollen: list[Rolle] = []


class Sprache(BaseModel):
    kennung: str                             # etwa de_Latn
    code: str
    system: str
    name_de: str
    name_en: str
    eigenname: str = ""
    sprecher: int = 0
