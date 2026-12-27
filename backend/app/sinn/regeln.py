"""Liest sinn.toml: Grenzen der semantischen Suche und die Anweisungen an das Sprachmodell."""

from __future__ import annotations

import tomllib
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

DATEI = Path(__file__).with_name("sinn.toml")


class Schwelle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbole: float
    symbole_ki: float
    schriften: float


class Anweisung(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbole: str
    schriften: str
    uebersetzen: str


class Sinnregeln(BaseModel):
    model_config = ConfigDict(extra="forbid")

    genug: int
    je_begriff: int
    hoechstens: int
    begriffe: int
    schriften: int
    schwelle: Schwelle
    anweisung: Anweisung


@cache
def sinnregeln() -> Sinnregeln:
    return Sinnregeln.model_validate(tomllib.loads(DATEI.read_text(encoding="utf-8")))
