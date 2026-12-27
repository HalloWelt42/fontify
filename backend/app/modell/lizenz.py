"""Die Lizenzen mit ihrer kurzen Erklärung auf Deutsch und Englisch (lizenzen.toml)."""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict

DATEI = Path(__file__).with_name("lizenzen.toml")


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
    de: Erklaerung
    en: Erklaerung


def lizenzen() -> dict[str, Lizenz]:
    daten = tomllib.loads(DATEI.read_text(encoding="utf-8"))
    return {k: Lizenz(id=k, **v) for k, v in daten.items()}
