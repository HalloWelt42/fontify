"""Ruft Git auf: ohne Rückfragen, ohne fremde Einstellungen und ohne Haken aus dem Ordner."""

from __future__ import annotations

import asyncio
import re
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path

UMGEBUNG = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": "/tmp", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1"}
STETS = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "gc.auto=0", "-c", "maintenance.auto=false")
ANTEILE = {"Receiving objects": (0.0, 0.85), "Resolving deltas": (0.85, 0.9), "Updating files": (0.9, 1.0)}
ZEILE = re.compile(r"([A-Z][a-z]+ [a-z]+):\s+(\d+)%(?:.*?,\s*([\d.]+ [KMG]iB))?")

Melden = Callable[[float, str], Awaitable[None]]


class GitFehler(RuntimeError):
    pass


async def git(*angaben: str, ordner: Path | None = None, eingabe: bytes = b"", melden: Melden | None = None,
              umgebung: dict[str, str] | None = None) -> bytes:
    """Liefert die Ausgabe. Ein Abbruch, auch einer in `melden`, beendet Git."""
    if shutil.which("git", path=UMGEBUNG["PATH"]) is None:
        raise GitFehler("Zum Holen der Sammlung fehlt das Programm git.")
    wo = ("-c", f"safe.directory={ordner}", "-C", str(ordner)) if ordner else ()
    ablauf = await asyncio.create_subprocess_exec(
        "git", *STETS, *wo, *angaben, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        env={**UMGEBUNG, **(umgebung or {})})
    lesen = asyncio.gather(_fuettern(ablauf, eingabe), ablauf.stdout.read(), _mitlesen(ablauf.stderr, melden))
    try:
        _, ausgabe, letzte = await lesen
        if await ablauf.wait():
            raise GitFehler(letzte or f"Git endet mit {ablauf.returncode}.")
        return ausgabe
    finally:
        if ablauf.returncode is None:
            ablauf.kill()
            await asyncio.gather(lesen, return_exceptions=True)
            await ablauf.wait()


async def _fuettern(ablauf: asyncio.subprocess.Process, eingabe: bytes) -> None:
    try:
        ablauf.stdin.write(eingabe)
        await ablauf.stdin.drain()
    except (BrokenPipeError, ConnectionResetError):
        pass                                 # Git hat schon aufgehört und sagt in seiner Meldung, warum
    finally:
        ablauf.stdin.close()


async def _mitlesen(strom: asyncio.StreamReader, melden: Melden | None) -> str:
    letzte = ""
    while stueck := await strom.read(4096):
        for zeile in re.split(r"[\r\n]+", stueck.decode(errors="replace")):
            letzte = zeile.strip() or letzte
            if melden and (m := ZEILE.search(zeile)) and m[1] in ANTEILE:
                von, bis = ANTEILE[m[1]]
                await melden(von + (bis - von) * int(m[2]) / 100, m[3].replace("iB", "B") if m[3] else f"{m[2]} %")
    return letzte
