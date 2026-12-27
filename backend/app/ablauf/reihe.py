"""Aufträge, die einer nach dem anderen laufen. Embeddings rechnen dauert lange und wartet meist auf einen Mac; es hat deshalb
einen eigenen Platz neben dieser Reihe, damit Einlesen und Updates nicht darauf warten."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import replace

from appkern.auftraege import Art, Kontext

PLAETZE = 2                                  # einer für die Reihe, einer für Embeddings


def nacheinander(arten: Iterable[Art]) -> list[Art]:
    sperre = asyncio.Lock()

    def gereiht(art: Art) -> Art:
        async def arbeit(k: Kontext) -> object:
            while True:
                try:
                    await asyncio.wait_for(sperre.acquire(), 1)
                    break
                except TimeoutError:
                    await k.pruefen()
                    await k.fortschritt(None, "Wartet auf den laufenden Auftrag")
            try:
                return await art.arbeit(k)
            finally:
                sperre.release()
        return replace(art, arbeit=arbeit)
    return [gereiht(a) for a in arten]
