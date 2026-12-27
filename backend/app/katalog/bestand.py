"""Der Suchindex: eine eigene SQLite-Datei, jederzeit aus der Sammlung neu erzeugbar. Nur hier steht SQL.

Neu geschrieben wird in einer einzigen Transaktion: Wer währenddessen sucht, sieht den bisherigen Stand."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from appkern.datenbank import Datenbank

from app.modell.schrift import Einordnung, Familie, Messung, Nutzung, Sprache

SCHEMA = ["""
CREATE TABLE familie (id INTEGER PRIMARY KEY, kennung TEXT NOT NULL UNIQUE, name TEXT NOT NULL, daten TEXT NOT NULL);
CREATE TABLE familie_kategorie (familie INTEGER NOT NULL, kategorie TEXT NOT NULL, wert INTEGER NOT NULL,
  herkunft TEXT NOT NULL, PRIMARY KEY (familie, kategorie)) WITHOUT ROWID;
CREATE TABLE sprache (id INTEGER PRIMARY KEY, kennung TEXT NOT NULL UNIQUE, daten TEXT NOT NULL);
CREATE TABLE familie_sprache (sprache INTEGER NOT NULL, familie INTEGER NOT NULL,
  PRIMARY KEY (sprache, familie)) WITHOUT ROWID;
CREATE INDEX familie_sprache_familie ON familie_sprache (familie);
CREATE TABLE schriftsystem (kuerzel TEXT PRIMARY KEY, de TEXT NOT NULL, en TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE zeichenbereich (familie INTEGER NOT NULL, von INTEGER NOT NULL, bis INTEGER NOT NULL,
  PRIMARY KEY (von, bis, familie)) WITHOUT ROWID;
CREATE VIRTUAL TABLE suchtext USING fts5 (gestalter, beschreibung, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE stand (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE messung (datei TEXT PRIMARY KEY, groesse INTEGER NOT NULL, geaendert INTEGER NOT NULL,
  daten TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE nutzung (schluessel TEXT PRIMARY KEY, beliebtheit INTEGER, verbreitung INTEGER) WITHOUT ROWID;
""", """
CREATE TABLE sprachbedarf (kennung TEXT PRIMARY KEY, zeichen TEXT NOT NULL) WITHOUT ROWID;
"""]
GESTALTER, BESCHREIBUNG = "gestalter", "beschreibung"
INDEX = ("familie", "familie_kategorie", "sprache", "familie_sprache", "schriftsystem", "zeichenbereich", "suchtext", "stand", "sprachbedarf")


@dataclass
class Eintrag:
    """Eine Familie mit allem, was der Index über sie weiß."""
    familie: Familie
    einordnung: list[Einordnung]
    sprachen: list[str]
    bereiche: list[tuple[int, int]]


@dataclass
class Neubau:
    eintraege: list[Eintrag]
    sprachen: list[Sprache]
    systeme: dict[str, tuple[str, str]]
    stand: dict[str, str]
    messungen: dict[str, tuple[int, int, Messung]] = field(default_factory=dict)   # neu gemessene Dateien
    bedarf: dict[str, str] = field(default_factory=dict)     # je Sprache die Zeichen, die sie braucht


class Bestand:
    def __init__(self, datei: Path) -> None:
        self.db = Datenbank(datei)

    async def oeffnen(self) -> None:
        await self.db.oeffnen()
        await self.db.einrichten("katalog", SCHEMA)

    async def schliessen(self) -> None:
        await self.db.schliessen()

    # --- Schreiben ----------------------------------------------------------------------------------------------------

    async def ersetzen(self, neu: Neubau) -> None:
        await self.db.transaktion(lambda v: _ersetzen(v, neu))

    async def aufnehmen(self, eintraege: Sequence[Eintrag]) -> None:
        """Fügt einzelne Familien hinzu, ohne den Rest anzufassen; gibt es eine schon, wird sie ersetzt."""
        def arbeit(v: sqlite3.Connection) -> None:
            nummern = {z[0]: z[1] for z in v.execute("SELECT kennung, id FROM sprache")}
            for e in eintraege:
                _entfernen(v, e.familie.kennung)
                naechste = v.execute("SELECT coalesce(max(id), 0) + 1 FROM familie").fetchone()[0]
                _familie_schreiben(v, naechste, e, nummern)
        await self.db.transaktion(arbeit)

    async def entfernen(self, kennung: str) -> None:
        await self.db.transaktion(lambda v: _entfernen(v, kennung))

    async def einordnung_ersetzen(self, einordnungen: Mapping[int, Sequence[Einordnung]]) -> None:
        def arbeit(v: sqlite3.Connection) -> None:
            for nummer, einordnung in einordnungen.items():
                v.execute("DELETE FROM familie_kategorie WHERE familie=?", (nummer,))
                _einordnung_schreiben(v, nummer, einordnung)
        await self.db.transaktion(arbeit)

    async def nutzung_setzen(self, beliebtheit: Mapping[str, int] | None, verbreitung: Mapping[str, int] | None) -> None:
        """Ersetzt die Zahlen je Quelle ganz; None lässt den bisherigen Stand dieser Quelle stehen."""
        def arbeit(v: sqlite3.Connection) -> None:
            for spalte, zahlen in (("beliebtheit", beliebtheit), ("verbreitung", verbreitung)):
                if zahlen is None:
                    continue
                v.execute(f"UPDATE nutzung SET {spalte}=NULL")
                v.executemany(f"INSERT INTO nutzung (schluessel, {spalte}) VALUES (?, ?) "
                              f"ON CONFLICT(schluessel) DO UPDATE SET {spalte}=excluded.{spalte}", zahlen.items())
        await self.db.transaktion(arbeit)

    # --- Lesen --------------------------------------------------------------------------------------------------------

    async def stand(self) -> dict[str, str]:
        return {z["schluessel"]: z["wert"] for z in await self.db.zeilen("SELECT schluessel, wert FROM stand")}

    async def familien(self) -> dict[int, Familie]:
        """Alle Familien ohne die langen Beschreibungen."""
        return {z["id"]: Familie.model_validate_json(z["daten"])
                for z in await self.db.zeilen("SELECT id, daten FROM familie ORDER BY id")}

    async def beschreibung(self, nummer: int) -> str:
        z = await self.db.zeile("SELECT beschreibung FROM suchtext WHERE rowid=?", (nummer,))
        return z["beschreibung"] if z else ""

    async def einordnungen(self) -> dict[int, list[Einordnung]]:
        ergebnis: dict[int, list[Einordnung]] = {}
        for z in await self.db.zeilen("SELECT * FROM familie_kategorie ORDER BY wert DESC, kategorie"):
            ergebnis.setdefault(z.pop("familie"), []).append(Einordnung(**z))
        return ergebnis

    async def sprachen(self) -> list[tuple[Sprache, int]]:
        """Alle Sprachen mit der Zahl der Schriften, die sie schreiben."""
        return [(Sprache.model_validate_json(z["daten"]), z["anzahl"]) for z in await self.db.zeilen(
            "SELECT s.daten, (SELECT count(*) FROM familie_sprache f WHERE f.sprache=s.id) AS anzahl FROM sprache s")]

    async def bedarf(self) -> dict[str, str]:
        return {z["kennung"]: z["zeichen"] for z in await self.db.zeilen("SELECT * FROM sprachbedarf")}

    async def systeme(self) -> dict[str, tuple[str, str]]:
        return {z["kuerzel"]: (z["de"], z["en"]) for z in await self.db.zeilen("SELECT * FROM schriftsystem")}

    async def sprachen_von(self, nummer: int) -> list[Sprache]:
        return [Sprache.model_validate_json(z["daten"]) for z in await self.db.zeilen(
            "SELECT s.daten FROM sprache s JOIN familie_sprache f ON f.sprache=s.id WHERE f.familie=?", (nummer,))]

    async def mit_sprachen(self, kennungen: Sequence[str]) -> set[int]:
        """Familien, die mindestens eine dieser Sprachen schreiben."""
        return await self._nummern("SELECT DISTINCT f.familie FROM familie_sprache f JOIN sprache s ON s.id=f.sprache "
                                   "WHERE s.kennung IN (SELECT value FROM json_each(?))", (json.dumps(list(kennungen)),))

    async def mit_zeichen(self, zeichen: int) -> set[int]:
        return await self._nummern("SELECT familie FROM zeichenbereich WHERE von<=? AND bis>=?", (zeichen, zeichen))

    async def zeichen_von(self, nummer: int) -> list[tuple[int, int]]:
        return [(z["von"], z["bis"]) for z in await self.db.zeilen(
            "SELECT von, bis FROM zeichenbereich WHERE familie=? ORDER BY von", (nummer,))]

    async def im_text(self, wort: str, spalte: str) -> set[int]:
        """Familien, in deren Gestalter oder Beschreibung ein Wort so beginnt."""
        ausdruck = f'{spalte}: "{wort.replace(chr(34), "")}"*'
        return await self._nummern("SELECT rowid AS familie FROM suchtext WHERE suchtext MATCH ?", (ausdruck,))

    async def _nummern(self, sql: str, werte: Sequence[object]) -> set[int]:
        return {z["familie"] for z in await self.db.zeilen(sql, werte)}

    async def nutzung(self) -> dict[str, Nutzung]:
        """Je Schlüssel einer Familie (sammlung.nutzung.schluessel) ihre Zahlen."""
        return {z["schluessel"]: Nutzung(beliebtheit=z["beliebtheit"], verbreitung=z["verbreitung"])
                for z in await self.db.zeilen("SELECT * FROM nutzung")}

    async def messungen(self) -> dict[str, tuple[int, int, Messung]]:
        """Frühere Messungen je Datei: Größe, Änderungszeit, Ergebnis. Unveränderte Dateien misst niemand zweimal."""
        return {z["datei"]: (z["groesse"], z["geaendert"], Messung.model_validate_json(z["daten"]))
                for z in await self.db.zeilen("SELECT * FROM messung")}


def _einordnung_schreiben(v: sqlite3.Connection, nummer: int, einordnung: Iterable[Einordnung]) -> None:
    v.executemany("INSERT INTO familie_kategorie (familie, kategorie, wert, herkunft) VALUES (?, ?, ?, ?)",
                  [(nummer, e.kategorie, e.wert, e.herkunft) for e in einordnung])


def _familie_schreiben(v: sqlite3.Connection, nummer: int, e: Eintrag, sprachen: Mapping[str, int]) -> None:
    f = e.familie
    v.execute("INSERT INTO familie VALUES (?, ?, ?, ?)", (nummer, f.kennung, f.name, f.model_dump_json(exclude={"beschreibung"})))
    v.execute("INSERT INTO suchtext (rowid, gestalter, beschreibung) VALUES (?, ?, ?)", (nummer, f.gestalter, f.beschreibung))
    _einordnung_schreiben(v, nummer, e.einordnung)
    v.executemany("INSERT INTO familie_sprache VALUES (?, ?)", [(sprachen[s], nummer) for s in e.sprachen if s in sprachen])
    v.executemany("INSERT INTO zeichenbereich VALUES (?, ?, ?)", [(nummer, von, bis) for von, bis in e.bereiche])


def _entfernen(v: sqlite3.Connection, kennung: str) -> None:
    for (nummer,) in v.execute("SELECT id FROM familie WHERE kennung=?", (kennung,)).fetchall():
        for tabelle in ("familie_kategorie", "familie_sprache", "zeichenbereich"):
            v.execute(f"DELETE FROM {tabelle} WHERE familie=?", (nummer,))
        v.execute("DELETE FROM suchtext WHERE rowid=?", (nummer,))
        v.execute("DELETE FROM familie WHERE id=?", (nummer,))


def _ersetzen(v: sqlite3.Connection, neu: Neubau) -> None:
    for tabelle in INDEX:
        v.execute(f"DELETE FROM {tabelle}")
    nummern = {s.kennung: i for i, s in enumerate(neu.sprachen, start=1)}
    v.executemany("INSERT INTO sprache VALUES (?, ?, ?)", [(nummern[s.kennung], s.kennung, s.model_dump_json()) for s in neu.sprachen])
    v.executemany("INSERT INTO schriftsystem VALUES (?, ?, ?)", [(k, de, en) for k, (de, en) in neu.systeme.items()])
    v.executemany("INSERT INTO stand VALUES (?, ?)", neu.stand.items())
    v.executemany("INSERT INTO sprachbedarf VALUES (?, ?)", neu.bedarf.items())
    for nummer, e in enumerate(neu.eintraege, start=1):
        _familie_schreiben(v, nummer, e, nummern)
    v.executemany("INSERT INTO messung VALUES (?, ?, ?, ?) ON CONFLICT(datei) DO UPDATE SET groesse=excluded.groesse, "
                  "geaendert=excluded.geaendert, daten=excluded.daten",
                  [(d, g, z, m.model_dump_json()) for d, (g, z, m) in neu.messungen.items()])
