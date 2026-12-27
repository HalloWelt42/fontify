"""Holt die Schriftensammlung als Git-Klon, ohne ihre Vorgeschichte, und bringt ihn auf einen neuen Stand. Er bleibt dabei ein
unveränderter Klon. Nur diese Stelle schreibt in den Ordner der Sammlung."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path

from .git import GitFehler, Melden, git

# Auf Netzlaufwerken und nach einem Umzug stimmen nur Größe und Zeit der Dateien, nicht Rechte und Verwaltungsnummern
NACHSICHTIG = ("-c", "core.trustctime=false", "-c", "core.checkStat=minimal", "-c", "core.fileMode=false")
ANTEIL_HOLEN = 0.5                           # danach folgt das Schreiben der Dateien


class KlonFehler(RuntimeError):
    pass


async def holen(quelle: str, ziel: Path, melden: Melden) -> None:
    """Klont nach `ziel`; der Ordner steht erst da, wenn er vollständig ist. Ein Abbruch in `melden` beendet auch Git."""
    halb = ziel.with_name(f".{ziel.name}-neu")
    await asyncio.to_thread(shutil.rmtree, halb, ignore_errors=True)
    halb.parent.mkdir(parents=True, exist_ok=True)
    try:
        await git("clone", "--progress", "--depth", "1", "--single-branch", "--", quelle, str(halb), melden=melden)
        halb.rename(ziel)
    except GitFehler as f:
        raise KlonFehler(f"Die Sammlung ließ sich nicht holen: {f}") from f
    finally:
        await asyncio.to_thread(shutil.rmtree, halb, ignore_errors=True)


async def erneuern(wurzel: Path, quelle: str, commit: str, pfade: Iterable[str], melden: Melden,
                   schreibt: Callable[[], Awaitable[None]], *, fortsetzen: bool = False) -> None:
    """Bringt den Klon auf `commit`; `pfade` sind die Dateien, die sich dabei ändern. Hat jemand eine davon selbst verändert, bleibt
    alles, wie es ist. `schreibt` wird gerufen, bevor sich die erste Datei ändert; `fortsetzen` nach einem Abbruch mittendrin: dann stammt das Halbfertige von Fontify und wird ersetzt."""
    async def geholt(anteil: float, meldung: str) -> None:
        await melden(ANTEIL_HOLEN * anteil, meldung)

    async def geschrieben(anteil: float, meldung: str) -> None:
        await melden(ANTEIL_HOLEN + (1 - ANTEIL_HOLEN) * anteil, "Dateien schreiben")

    try:
        await git("-c", "fetch.unpackLimit=1", "fetch", "--progress", "--depth", "1", "--no-tags", "--", quelle, commit, ordner=wurzel, melden=geholt)
        if fortsetzen:
            await git(*NACHSICHTIG, "read-tree", "--reset", "-u", "-v", commit, ordner=wurzel, melden=geschrieben)
        else:
            liste = b"".join(p.encode() + b"\0" for p in pfade)
            await git(*NACHSICHTIG, "update-index", "--add", "--remove", "-z", "--stdin", ordner=wurzel, eingabe=liste)
            await git(*NACHSICHTIG, "read-tree", "-m", "-u", "-n", "HEAD", commit, ordner=wurzel)      # nur prüfen
            await schreibt()
            await git(*NACHSICHTIG, "read-tree", "-m", "-u", "-v", "HEAD", commit, ordner=wurzel, melden=geschrieben)
        await git("update-ref", "HEAD", commit, ordner=wurzel)
    except GitFehler as f:
        raise KlonFehler(f"Die Sammlung ließ sich nicht erneuern: {f}") from f
