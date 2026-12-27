"""Sieht nach, was es in der Quelle der Sammlung Neues gibt, ohne die Sammlung anzufassen: ein kleiner Hilfsklon auf der eigenen
Platte kennt nur die Verzeichnisse beider Stände und holt einzelne Dateien erst, wenn jemand sie ansehen will.

Alles hier ist jederzeit löschbar und entsteht beim nächsten Nachsehen neu."""

from __future__ import annotations

import asyncio
import shutil
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.modell.neuerung import Neuerungsstand

from .festgehalten import NUR_BILD
from .git import GitFehler, git

DATEI = "100"                                # so beginnt die Art gewöhnlicher Dateien im Verzeichnis
OHNE_INHALTE = "--filter=blob:none"
JE_ABRUF = 500


class NeuerungFehler(RuntimeError):
    """Meldung für den Nutzer."""


@dataclass
class Unterschiede:
    commit: str
    datum: str
    dateien: list[tuple[str, str]]           # Art (A, M, D) und Weg


class Neuerungen:
    def __init__(self, ordner: Path) -> None:
        self.ordner, self._klon = ordner, ordner / "verzeichnis.git"
        self._stand = ordner / "stand.json"
        self._sperre = asyncio.Lock()

    def stand(self) -> Neuerungsstand:
        try:
            return Neuerungsstand.model_validate_json(self._stand.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return Neuerungsstand()

    def merken(self, stand: Neuerungsstand) -> None:
        self.ordner.mkdir(parents=True, exist_ok=True)
        halb = self._stand.with_suffix(".halb")
        halb.write_text(stand.model_dump_json(), encoding="utf-8")
        halb.replace(self._stand)

    async def _git(self, *angaben: str, eingabe: bytes = b"") -> bytes:
        return await git(*angaben, ordner=self._klon, eingabe=eingabe)

    async def _abrufen(self, *was: str) -> None:
        await self._git("fetch", "--quiet", "--depth", "1", "--no-tags", OHNE_INHALTE, "origin", *was)

    async def nachsehen(self, quelle: str, bisher: str) -> Unterschiede:
        """Der neueste Stand der Quelle und was ihn von `bisher` unterscheidet."""
        async with self._sperre:
            try:
                if not self._klon.is_dir():
                    self.ordner.mkdir(parents=True, exist_ok=True)
                    await git("init", "--quiet", "--bare", str(self._klon))
                for name, wert in (("url", quelle), ("promisor", "true"), ("partialclonefilter", "blob:none")):
                    await self._git("config", f"remote.origin.{name}", wert)
                await self._abrufen("HEAD")
                neu = (await self._git("rev-parse", "FETCH_HEAD")).decode().strip()
                datum = (await self._git("log", "-1", "--format=%cI", neu)).decode().strip()
                if neu == bisher:
                    return Unterschiede(neu, datum, [])
                await self._abrufen(bisher)
                roh = (await self._git("diff-tree", "-r", "-z", "--no-renames", "--name-status", bisher, neu)).decode().split("\0")
            except GitFehler as f:
                raise NeuerungFehler(f"Die Quelle der Sammlung antwortet nicht wie erwartet: {f}") from f
            return Unterschiede(neu, datum, list(zip(roh[0:-1:2], roh[1::2], strict=True)))

    async def texte(self, commit: str, wege: Sequence[str]) -> dict[str, str]:
        """Inhalt kleiner Textdateien des neuen Standes."""
        gesucht = set(wege)
        try:
            liste = {w: o for w, o in await self._verzeichnis(commit, sorted({str(PurePosixPath(w).parent) + "/" for w in wege})) if w in gesucht}
            await self._inhalte(liste.values())
            return {w: (await self._git("cat-file", "blob", o)).decode(errors="replace") for w, o in liste.items()}
        except GitFehler as f:
            raise NeuerungFehler(f"Die Angaben der neuen Schriften ließen sich nicht laden: {f}") from f

    async def familie(self, commit: str, kennung: str) -> Path:
        """Der Ordner einer Familie, wie er nach dem Update aussieht. Wird beim ersten Ansehen geholt."""
        ziel = self.ordner / commit / kennung
        async with self._sperre:
            if ziel.is_dir():
                return ziel
            halb = self.ordner / f".{uuid.uuid4().hex}"
            try:
                dateien = [(w, o) for w, o in await self._verzeichnis(commit, [f"{kennung}/"]) if not w.lower().endswith(NUR_BILD)]
                if not dateien:
                    raise NeuerungFehler("Diese Schrift gehört nicht mehr zur Sammlung.")
                await self._inhalte(o for _, o in dateien)
                for weg, nummer in dateien:
                    datei = halb / PurePosixPath(weg).relative_to(kennung)
                    datei.parent.mkdir(parents=True, exist_ok=True)
                    datei.write_bytes(await self._git("cat-file", "blob", nummer))
                ziel.parent.mkdir(parents=True, exist_ok=True)
                halb.rename(ziel)
            except GitFehler as f:
                raise NeuerungFehler(f"Die neue Fassung ließ sich nicht laden: {f}") from f
            finally:
                await asyncio.to_thread(shutil.rmtree, halb, ignore_errors=True)
        return ziel

    async def _verzeichnis(self, commit: str, ordner: Sequence[str]) -> list[tuple[str, str]]:
        ergebnis = []
        for i in range(0, len(ordner), JE_ABRUF):
            for zeile in (await self._git("ls-tree", "-r", "-z", commit, "--", *ordner[i:i + JE_ABRUF])).decode().split("\0"):
                if zeile:
                    kopf, weg = zeile.split("\t", 1)
                    art, _, nummer = kopf.split()
                    if art.startswith(DATEI):
                        ergebnis.append((weg, nummer))
        return ergebnis

    async def _inhalte(self, nummern: Iterable[str]) -> None:
        """Holt alles auf einmal; einzeln bräuchte jede Datei einen eigenen Abruf."""
        alle = sorted(set(nummern))
        for i in range(0, len(alle), JE_ABRUF):
            await self._git("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", OHNE_INHALTE, "origin", *alle[i:i + JE_ABRUF])

    async def leeren(self) -> None:
        """Nach einem Update: Verzeichnisse und geholte Dateien sind verbraucht."""
        async with self._sperre:
            for o in [o for o in self.ordner.glob("*") if o.is_dir()]:
                await asyncio.to_thread(shutil.rmtree, o, ignore_errors=True)
