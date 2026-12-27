"""Holt, wie beliebt und wie verbreitet Schriften sind. Zwei öffentliche Quellen, die Verschiedenes messen:

Verbreitung: Abrufe je Familie im letzten Jahr, also wie oft Webseiten sie wirklich laden.
Beliebtheit: Downloads der Schriftpakete im letzten Monat, also was Entwickler gerade für ihre Projekte wählen.

Fällt eine Quelle aus, bleibt ihr bisheriger Stand; geschätzt wird nichts."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

ABRUFE = "https://fonts.google.com/metadata/stats"
DOWNLOADS = "https://api.fontsource.org/v1/stats"
VORSATZ = ")]}'"                             # steht vor der Antwort der Abrufzahlen, gehört nicht zum JSON
MINDESTENS = 500                             # weniger Familien heißt: die Quelle antwortet anders als gewohnt
KEIN_BUCHSTABE = re.compile(r"[^a-z0-9]+")


class NutzungFehler(RuntimeError):
    pass


class _Zeitraum(BaseModel):
    views: int


class _Zeitraeume(BaseModel):
    year: _Zeitraum | None = None


class _Abrufe(BaseModel):
    family: str
    zeitraeume: _Zeitraeume = Field(alias="viewsByDateRange")


class _Summe(BaseModel):
    monat: int = Field(alias="npmDownloadMonthly")


class _Paket(BaseModel):
    total: _Summe


@dataclass(frozen=True)
class Zahlen:
    """Je Schlüssel der Familie eine Zahl; None: Diese Quelle war nicht zu erreichen."""
    beliebtheit: dict[str, int] | None
    verbreitung: dict[str, int] | None
    fehler: list[str]


def schluessel(name: str) -> str:
    """Name einer Familie, wie ihn beide Quellen verstehen: "Noto Sans JP" wird noto-sans-jp."""
    return KEIN_BUCHSTABE.sub("-", name.lower()).strip("-")


def abrufe_lesen(text: str) -> dict[str, int]:
    liste = TypeAdapter(list[_Abrufe]).validate_json(text.removeprefix(VORSATZ))
    return {schluessel(a.family): a.zeitraeume.year.views for a in liste if a.zeitraeume.year}


def downloads_lesen(text: str) -> dict[str, int]:
    """Null heißt dort: Es gibt kein Paket. Das ist keine Zahl und zählt nicht mit."""
    return {k: p.total.monat for k, p in TypeAdapter(dict[str, _Paket]).validate_json(text).items() if p.total.monat}


async def _quelle(client: httpx.AsyncClient, adresse: str, lesen: Callable[[str], dict[str, int]]) -> dict[str, int]:
    antwort = await client.get(adresse)
    antwort.raise_for_status()
    zahlen = lesen(antwort.text)
    if len(zahlen) < MINDESTENS:
        raise ValueError(f"nur {len(zahlen)} Schriften in der Antwort")
    return zahlen


async def holen(transport: httpx.AsyncBaseTransport | None = None) -> Zahlen:
    ergebnis: dict[str, dict[str, int]] = {}
    fehler = []
    async with httpx.AsyncClient(timeout=60, follow_redirects=True, transport=transport) as client:
        for was, adresse, lesen in (("Beliebtheit", DOWNLOADS, downloads_lesen), ("Verbreitung", ABRUFE, abrufe_lesen)):
            try:
                ergebnis[was] = await _quelle(client, adresse, lesen)
            except (httpx.HTTPError, ValidationError, ValueError) as f:
                fehler.append(f"{was} nicht aktualisiert: {type(f).__name__}")
    if not ergebnis:
        raise NutzungFehler("Beliebtheit und Verbreitung ließen sich nicht abrufen. Der bisherige Stand bleibt.")
    return Zahlen(ergebnis.get("Beliebtheit"), ergebnis.get("Verbreitung"), fehler)
