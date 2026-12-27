"""Holt die Schriftensammlung als Git-Klon, ohne ihre Vorgeschichte. Der Klon bleibt danach unverändert."""

from __future__ import annotations

import asyncio
import re
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path

ANTEILE = {"Receiving objects": (0.0, 0.85), "Resolving deltas": (0.85, 0.9), "Updating files": (0.9, 1.0)}
ZEILE = re.compile(r"([A-Z][a-z]+ [a-z]+):\s+(\d+)%(?:.*?,\s*([\d.]+ [KMG]iB))?")


class KlonFehler(RuntimeError):
    pass


async def holen(quelle: str, ziel: Path, melden: Callable[[float, str], Awaitable[None]]) -> None:
    """Klont nach `ziel`; der Ordner steht erst da, wenn er vollständig ist. Ein Abbruch in `melden` beendet auch Git."""
    if shutil.which("git") is None:
        raise KlonFehler("Zum Holen der Sammlung fehlt das Programm git.")
    halb = ziel.with_name(f".{ziel.name}-neu")
    await asyncio.to_thread(shutil.rmtree, halb, ignore_errors=True)
    halb.parent.mkdir(parents=True, exist_ok=True)
    ablauf = await asyncio.create_subprocess_exec(
        "git", "clone", "--progress", "--depth", "1", "--single-branch", "--", quelle, str(halb),
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": "/tmp", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
    letzte = ""
    try:
        assert ablauf.stderr is not None
        while stueck := await ablauf.stderr.read(4096):
            for zeile in re.split(r"[\r\n]+", stueck.decode(errors="replace")):
                letzte = zeile.strip() or letzte
                if (m := ZEILE.search(zeile)) and m[1] in ANTEILE:
                    von, bis = ANTEILE[m[1]]
                    await melden(von + (bis - von) * int(m[2]) / 100, m[3].replace("iB", "B") if m[3] else f"{m[2]} %")
        if await ablauf.wait():
            raise KlonFehler(f"Die Sammlung ließ sich nicht holen: {letzte}")
        halb.rename(ziel)
    finally:
        if ablauf.returncode is None:
            ablauf.kill()
            await ablauf.wait()
        await asyncio.to_thread(shutil.rmtree, halb, ignore_errors=True)
