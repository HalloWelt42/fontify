"""Die Lizenzen mit ihrer kurzen Erklärung auf Deutsch und Englisch (lizenzen.toml)."""

from __future__ import annotations

import tomllib
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

DATEI = Path(__file__).with_name("lizenzen.toml")
TEXTE = Path(__file__).with_name("lizenztexte")


class Erklaerung(BaseModel):
    model_config = ConfigDict(extra="forbid")

    erlaubt: list[str]
    bedingungen: list[str]
    verboten: list[str]


class Lizenz(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    spdx: str
    adresse: str
    kommerziell: bool
    spdx_auch: list[str] = []
    text: str = ""                           # Datei in lizenztexte/, ohne Endung
    gleiche_weitergabe: bool = False
    vorrang: int = 0
    vertraegt: list[str] = []
    de: Erklaerung
    en: Erklaerung


    def volltext(self) -> str:
        """Der Originaltext der Lizenz; leer, wenn keiner beiliegt."""
        return (TEXTE / f"{self.text}.txt").read_text(encoding="utf-8") if self.text else ""


@cache
def lizenzen() -> dict[str, Lizenz]:
    daten = tomllib.loads(DATEI.read_text(encoding="utf-8"))
    return {k: Lizenz(id=k, **v) for k, v in daten.items()}


@cache
def _nach_spdx() -> dict[str, str]:
    return {s: k for k, lizenz in lizenzen().items() for s in (lizenz.spdx, *lizenz.spdx_auch)}


def aus_spdx(spdx: str) -> str | None:
    """Unser Schlüssel zu einer SPDX-Angabe; None, wenn wir die Lizenz nicht kennen."""
    return _nach_spdx().get(spdx)
