"""Liest symbole.toml: Reihenfolge der Sets, Bereiche und die deutschen Suchwörter."""

from __future__ import annotations

import tomllib
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

DATEI = Path(__file__).with_name("symbole.toml")
ANDERE, ARCHIV = "andere", "archiv"


class Ordnung(BaseModel):
    model_config = ConfigDict(extra="forbid")

    zuerst: list[str]
    bereiche: dict[str, str]
    gruppen: dict[str, str]
    deutsch: dict[str, list[str]]
    stilworte: list[str]                     # Namensteile, die nur die Zeichenweise nennen
    ohne_bedeutung: list[str]                # Gruppen, die die semantische Suche auslässt

    def rang(self, kennung: str, ruht: bool) -> tuple[bool, int, str]:
        platz = self.zuerst.index(kennung) if kennung in self.zuerst else len(self.zuerst)
        return ruht, platz, kennung


@cache
def ordnung() -> Ordnung:
    return Ordnung.model_validate(tomllib.loads(DATEI.read_text(encoding="utf-8")))
