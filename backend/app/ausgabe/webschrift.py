"""Macht aus den Originaldateien Web-Schriften (WOFF2): ganz, in Stücken oder als kleine Vorschau.

Ergebnisse liegen im Zwischenspeicher. Er ist jederzeit löschbar und bleibt unter seiner Grenze. Name, Urheber und
Lizenz stehen auch in jedem Stück: Das verlangen die Lizenzen der Schriften."""

from __future__ import annotations

import asyncio
import hashlib
import os
import uuid
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

from app.sammlung.messung import messen

from .aufteilung import GANZ, Teil, teilen

GLEICHZEITIG = 2                             # so viele Schriften entstehen nebeneinander
PRUEFEN_ALLE = 50                            # nach so vielen neuen Dateien die Grenze prüfen
FASSUNG = "1"                                # erhöhen, wenn sich ändert, wie Web-Schriften entstehen
GRUNDZEICHEN = "".join(map(chr, range(0x20, 0x7F))) + "ÄÖÜäöüßẞ§€\u00a0"


def abdruck(datei: Path) -> str:
    """Ändert sich mit der Datei; steht in jeder Adresse, damit Browser Web-Schriften für immer behalten dürfen."""
    s = datei.stat()
    return hashlib.sha256(f"{FASSUNG}:{datei.name}:{s.st_size}:{s.st_mtime_ns}".encode()).hexdigest()[:10]


@lru_cache(maxsize=512)
def _teile(datei: Path, _abdruck: str) -> list[Teil]:
    return teilen(messen(datei).zeichen())


def teile(datei: Path) -> list[Teil]:
    return _teile(datei, abdruck(datei))


def umwandeln(datei: Path, ziel: Path, zeichen: tuple[int, ...] | None, staerke: tuple[float, float] | None = None) -> None:
    """`zeichen` None: alle; `staerke` engt eine variable Schrift ein, gleiche Werte stellen sie fest. Ohne beides bleibt die
    Schrift unverändert bis auf das Format."""
    with TTFont(datei, lazy=staerke is None) as schrift:
        if staerke is not None:
            instancer.instantiateVariableFont(schrift, {"wght": staerke[0] if staerke[0] == staerke[1] else staerke}, inplace=True)
        if zeichen is not None:
            o = subset.Options(layout_features=["*"], name_IDs=["*"], name_languages=["*"], notdef_outline=True,
                               ignore_missing_unicodes=True)
            schneider = subset.Subsetter(options=o)
            schneider.populate(unicodes=zeichen)
            schneider.subset(schrift)
        schrift.flavor = "woff2"
        schrift.save(ziel)


class Webschriften:
    def __init__(self, ordner: Path, grenze_mb: Callable[[], int]) -> None:
        self.ordner, self._grenze_mb = ordner, grenze_mb
        self._plaetze = asyncio.Semaphore(GLEICHZEITIG)
        self._sperren: dict[str, asyncio.Lock] = {}
        self._neue = 0

    async def teil(self, datei: Path, name: str) -> Path | None:
        """Ein Stück der Schrift; None, wenn es dieses Stück nicht gibt."""
        passend = next((t for t in await asyncio.to_thread(teile, datei) if t.name == name), None)
        if passend is None:
            return None
        return await self._holen(datei, name, None if name == GANZ else passend.zeichen)

    async def vorschau(self, datei: Path, text: str) -> Path:
        """Nur die Grundzeichen und die des Textes; hat die Schrift davon keines, einige ihrer eigenen."""
        gewuenscht = {ord(c) for c in GRUNDZEICHEN + text}
        belegt = await asyncio.to_thread(lambda: messen(datei).zeichen())
        zeichen = tuple(sorted(gewuenscht & belegt)) or tuple(sorted(belegt)[:len(GRUNDZEICHEN)])
        kurz = hashlib.sha256(repr(zeichen).encode()).hexdigest()[:16]
        return await self._holen(datei, f"vorschau-{kurz}", zeichen)

    async def zuschnitt(self, datei: Path, staerke: tuple[float, float] | None, zeichen: frozenset[int] | None) -> Path:
        """Eine Datei für ein Paket. Ohne Zuschnitt ist es dieselbe wie beim Einbinden."""
        if staerke is None and zeichen is None:
            return await self._holen(datei, GANZ, None)
        belegt = await asyncio.to_thread(lambda: messen(datei).zeichen())
        wahl = None if zeichen is None else tuple(sorted(zeichen & belegt)) or tuple(sorted(belegt))
        kurz = hashlib.sha256(repr((staerke, wahl)).encode()).hexdigest()[:16]
        return await self._holen(datei, f"zuschnitt-{kurz}", wahl, staerke)

    async def _holen(self, datei: Path, name: str, zeichen: tuple[int, ...] | None, staerke: tuple[float, float] | None = None) -> Path:
        ordnername = hashlib.sha256(str(datei).encode()).hexdigest()[:16]
        ziel = self.ordner / ordnername / f"{abdruck(datei)}-{name}.woff2"
        sperre = self._sperren.setdefault(str(ziel), asyncio.Lock())
        try:
            async with sperre:                   # dieselbe Datei entsteht nie zweimal zugleich
                if not ziel.is_file():
                    async with self._plaetze:
                        await asyncio.to_thread(self._bauen, datei, ziel, zeichen, staerke)
                    await self._aufraeumen_bei_bedarf()
                else:
                    os.utime(ziel)               # zuletzt genutzt: jetzt
        finally:
            if not sperre.locked():
                self._sperren.pop(str(ziel), None)
        return ziel

    @staticmethod
    def _bauen(datei: Path, ziel: Path, zeichen: tuple[int, ...] | None, staerke: tuple[float, float] | None) -> None:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        halb = ziel.with_name(f".{uuid.uuid4().hex}")
        try:
            umwandeln(datei, halb, zeichen, staerke)
            halb.replace(ziel)                   # fertig oder gar nicht
        finally:
            halb.unlink(missing_ok=True)

    async def _aufraeumen_bei_bedarf(self) -> None:
        self._neue += 1
        if self._neue >= PRUEFEN_ALLE:
            self._neue = 0
            await asyncio.to_thread(self.aufraeumen)

    def aufraeumen(self) -> int:
        """Hält die Grenze ein, die am längsten nicht genutzten zuerst. Liefert die Zahl entfernter Dateien."""
        dateien = sorted(((d.stat().st_mtime, d.stat().st_size, d) for d in self.ordner.glob("*/*.woff2")), key=lambda x: x[0])
        belegt, entfernt = sum(g for _, g, _ in dateien), 0
        for _, groesse, datei in dateien:
            if belegt <= self._grenze_mb() * 1_000_000:
                break
            datei.unlink(missing_ok=True)
            belegt, entfernt = belegt - groesse, entfernt + 1
        return entfernt
