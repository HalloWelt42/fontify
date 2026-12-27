"""Der Bestand der Symbole: eine eigene SQLite-Datei, jederzeit aus dem Symbolpaket neu erzeugbar. Nur hier steht ihr SQL.

Die Nummern der Symbole folgen der Reihenfolge der Sets. Neu geschrieben wird daneben; erst die fertige Datei ersetzt die alte."""

from __future__ import annotations

import json
import sqlite3
import zlib
from array import array
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

from appkern.datenbank import Datenbank

from app.modell.symbol import Symbol, Symbolset

from .ordnung import Ordnung
from .paket import Rohset

FASSUNG = "2"                                # hochzählen, wenn sich Aufbau oder Suchwörter ändern
TABELLEN = """
CREATE TABLE symbolset (nummer INTEGER PRIMARY KEY, kennung TEXT NOT NULL UNIQUE, daten TEXT NOT NULL);
CREATE TABLE symbol (id INTEGER PRIMARY KEY, satz INTEGER NOT NULL, name TEXT NOT NULL, kasten TEXT NOT NULL, koerper BLOB NOT NULL);
CREATE VIRTUAL TABLE symboltext USING fts5 (worte, content='', prefix='2 3', tokenize='unicode61 remove_diacritics 2');
CREATE TABLE stand (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL) WITHOUT ROWID;
"""
JE_SET = 100_000                             # Nummern eines Sets: Setnummer mal JE_SET plus laufende Nummer


def set_von(nummer: int) -> int:
    return nummer // JE_SET


def schreiben(datei: Path, roh: Iterable[Rohset], ordnung: Ordnung, fassung: str) -> tuple[int, int]:
    """Schreibt einen neuen Bestand in `datei` (läuft im Faden). Liefert Zahl der Sets und der Symbole."""
    datei.unlink(missing_ok=True)
    v = sqlite3.connect(datei)
    try:
        v.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + TABELLEN)
        platz = {k: i for i, k in enumerate(ordnung.zuerst, start=1)}
        naechster = {False: len(platz) + 1, True: 5_000}      # ruhende Sets hinter allen gepflegten
        symbole = anzahl = 0
        for r in roh:
            s = r.satz
            nummer = platz.get(s.kennung) if not s.ruht else None
            if nummer is None:
                nummer = naechster[s.ruht]
                naechster[s.ruht] += 1
            v.execute("INSERT INTO symbolset VALUES (?, ?, ?)", (nummer, s.kennung, s.model_dump_json()))
            basis = nummer * JE_SET
            v.executemany("INSERT INTO symbol VALUES (?, ?, ?, ?, ?)",
                          ((basis + i, nummer, x.name, " ".join(f"{w:g}" for w in x.kasten), zlib.compress(x.koerper.encode(), 6))
                           for i, x in enumerate(r.symbole)))
            v.executemany("INSERT INTO symboltext (rowid, worte) VALUES (?, ?)", ((basis + i, x.worte) for i, x in enumerate(r.symbole)))
            anzahl += 1
            symbole += len(r.symbole)
        v.execute("CREATE UNIQUE INDEX symbol_name ON symbol (name, satz)")
        v.execute("INSERT INTO symboltext (symboltext) VALUES ('optimize')")
        v.executemany("INSERT INTO stand VALUES (?, ?)", [("fassung", FASSUNG), ("paket", fassung), ("symbole", str(symbole))])
        v.commit()
        return anzahl, symbole
    finally:
        v.close()


def namen_lesen(v: sqlite3.Connection) -> Iterator[tuple[int, int, str]]:
    """Nummer, Set und Name aller Symbole, der Reihe nach."""
    yield from v.execute("SELECT id, satz, name FROM symbol ORDER BY id")


class Symbolbestand:
    def __init__(self, datei: Path) -> None:
        self.datei = datei
        self._db: Datenbank | None = None
        self.sets: dict[int, Symbolset] = {}
        self.stand: dict[str, str] = {}

    @property
    def nummern(self) -> dict[str, int]:
        return {s.kennung: n for n, s in self.sets.items()}

    async def oeffnen(self) -> None:
        """Öffnet den Bestand, wenn es einen brauchbaren gibt; sonst bleibt er leer."""
        self.sets, self.stand = {}, {}
        if not self.datei.is_file():
            return
        self._db = Datenbank(self.datei)
        await self._db.oeffnen()
        self.stand = {z["schluessel"]: z["wert"] for z in await self._db.zeilen("SELECT schluessel, wert FROM stand")}
        if self.stand.get("fassung") != FASSUNG:
            self.stand = {}
            await self.schliessen()
            return
        self.sets = {z["nummer"]: Symbolset.model_validate_json(z["daten"])
                     for z in await self._db.zeilen("SELECT nummer, daten FROM symbolset ORDER BY nummer")}

    async def schliessen(self) -> None:
        if self._db:
            await self._db.schliessen()
            self._db = None

    async def ersetzen(self, neu: Path) -> None:
        await self.schliessen()
        for rest in ("-wal", "-shm"):
            self.datei.with_name(self.datei.name + rest).unlink(missing_ok=True)
        neu.replace(self.datei)
        await self.oeffnen()

    # --- Lesen --------------------------------------------------------------------------------------------------------

    async def nummern_zu(self, ausdruck: str) -> array:
        """Alle Symbole, auf die ein Ausdruck der Volltextsuche passt, in der Reihenfolge der Sets."""
        if self._db is None:
            return array("q")
        return array("q", [z["n"] for z in await self._db.zeilen(
            "SELECT rowid AS n FROM symboltext WHERE symboltext MATCH ? ORDER BY rowid", (ausdruck,))])

    async def namen_zu(self, nummern: Sequence[int]) -> dict[int, str]:
        return {z["id"]: z["name"] for z in await self._zeilen("id, name", nummern)}

    async def symbole(self, nummern: Sequence[int]) -> list[Symbol]:
        """Die Symbole in der Reihenfolge der Nummern."""
        gefunden = {z["id"]: self._symbol(z) for z in await self._zeilen("*", nummern)}
        return [gefunden[n] for n in nummern if n in gefunden]

    async def symbol(self, satz: str, name: str) -> Symbol | None:
        nummer = self.nummern.get(satz)
        if self._db is None or nummer is None:
            return None
        z = await self._db.zeile("SELECT * FROM symbol WHERE satz=? AND name=?", (nummer, name))
        return self._symbol(z) if z else None

    async def gleichnamige(self, name: str) -> list[Symbol]:
        """Symbole mit genau diesem Namen aus allen Sets."""
        if self._db is None:
            return []
        zeilen = await self._db.zeilen("SELECT * FROM symbol WHERE name=? AND satz IN (SELECT nummer FROM symbolset) ORDER BY id", (name,))
        return [self._symbol(z) for z in zeilen]

    async def _zeilen(self, spalten: str, nummern: Sequence[int]) -> list[dict]:
        if self._db is None:
            return []
        return await self._db.zeilen(f"SELECT {spalten} FROM symbol WHERE id IN (SELECT value FROM json_each(?))",
                                     (json.dumps(list(nummern)),))

    def _symbol(self, z: dict) -> Symbol:
        links, oben, breite, hoehe = z["kasten"].split()
        koerper = zlib.decompress(z["koerper"]).decode()
        return Symbol(satz=self.sets[z["satz"]].kennung, name=z["name"],
                      svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{links} {oben} {breite} {hoehe}">{koerper}</svg>')
