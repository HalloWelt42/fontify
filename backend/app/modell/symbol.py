"""Die Begriffe der Symbole: Set, Symbol, Bearbeitung, Schriftsatz. Kennt nichts außer sich selbst."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Stil = Literal["linie", "flaeche", "bunt"]
Drehung = Literal[0, 90, 180, 270]
RASTER = 24                                  # alle Symbole werden auf ein Feld von 24 mal 24 gebracht
NAME = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
TEXTFARBE, ORIGINAL = "text", "original"


class Symbolset(BaseModel):
    """Ein Set des Symbolpakets, etwa Lucide."""
    kennung: str
    name: str
    anzahl: int
    urheber: str = ""
    urheber_adresse: str = ""
    lizenz: str                              # Schlüssel aus lizenzen.toml
    lizenz_adresse: str = ""
    fassung: str = ""
    gruppe: str = ""                         # Schlüssel aus symbole.toml
    stil: Stil = "flaeche"
    raster: int = 0                          # Höhe, für die gezeichnet wurde; 0: unbekannt
    ruht: bool = False                       # wird vom Urheber nicht mehr gepflegt


class Symbol(BaseModel):
    satz: str
    name: str
    svg: str

    @property
    def kennung(self) -> str:
        return f"{self.satz}:{self.name}"


class Bearbeitung(BaseModel):
    """Was in der Werkstatt an einem Symbol geändert wurde. Das Original bleibt daneben unverändert liegen."""
    model_config = ConfigDict(extra="forbid")

    linie: float | None = Field(None, ge=-3, le=6)   # Linien: Breite im Raster 24; Flächen: um so viel dicker oder dünner
    groesse: float = Field(RASTER, ge=6, le=36)      # Kantenlänge, auf die das Symbol gebracht wird
    drehung: Drehung = 0
    gespiegelt: bool = False
    mittig: bool = False
    farbe: str = Field(ORIGINAL, pattern=r"^(original|text|#[0-9a-f]{6})$")


class Zeichen(BaseModel):
    """Ein Symbol in einem eigenen Schriftsatz."""
    id: str
    name: str
    zeichen: int                             # Stelle im privaten Bereich, ab U+E001
    suchworte: str = ""
    quelle: str = ""                         # set:name aus dem Symbolpaket, leer bei eigenem SVG
    satz_name: str = ""
    urheber: str = ""
    urheber_adresse: str = ""
    lizenz: str = "eigen"
    svg: str                                 # das unveränderte Original
    bearbeitung: Bearbeitung = Bearbeitung()


class Schriftsatz(BaseModel):
    """Eine eigene Icon-Font in Arbeit."""
    id: str
    name: str
    vorsilbe: str                            # Klassen heißen <vorsilbe>-<name>
    geaendert: str = ""
    zeichen: list[Zeichen] = []


UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def kennname(text: str, ersatz: str = "symbol") -> str:
    """Macht aus einem Namen einen für CSS-Klassen und Dateien: klein, ohne Umlaute, mit Bindestrichen."""
    return re.sub(r"[^a-z0-9]+", "-", text.strip().lower().translate(UMLAUTE)).strip("-")[:60].strip("-") or ersatz
