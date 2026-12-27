"""Ablage der eigenen Schriftsätze (Icon-Fonts) und der gemischten Schriften. Sie gehören dem Nutzer, liegen in der Datenbank der App und werden mitgesichert.

Jedes Zeichen trägt sein Original samt Urheber und Lizenz bei sich. So bleibt ein Schriftsatz vollständig, auch wenn das
Symbolpaket sich ändert oder fehlt."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime
from uuid import uuid4

from appkern.datenbank import Datenbank

from app.modell.mischung import Mischung, Plan
from app.modell.symbol import Schriftsatz, Zeichen

SCHEMA = ["""
CREATE TABLE schriftsatz (id TEXT PRIMARY KEY, name TEXT NOT NULL, vorsilbe TEXT NOT NULL UNIQUE, geaendert TEXT NOT NULL,
  naechstes INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE zeichen (id TEXT PRIMARY KEY, schriftsatz TEXT NOT NULL REFERENCES schriftsatz (id) ON DELETE CASCADE,
  stelle INTEGER NOT NULL, daten TEXT NOT NULL, UNIQUE (schriftsatz, stelle)) WITHOUT ROWID;
""", """
CREATE TABLE mischung (id TEXT PRIMARY KEY, geaendert TEXT NOT NULL, daten TEXT NOT NULL) WITHOUT ROWID;
"""]
ERSTES, LETZTES = 0xE001, 0xF8FF             # privater Bereich von Unicode


class SatzFehler(ValueError):
    """Meldung für den Nutzer."""


class SatzUnbekannt(LookupError):
    pass


def _jetzt() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Schriftsaetze:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def einrichten(self) -> None:
        await self.db.einrichten("werkstatt", SCHEMA)

    async def alle(self) -> list[Schriftsatz]:
        """Alle Schriftsätze mit ihren Zeichen, der zuletzt geänderte zuerst."""
        zeichen: dict[str, list[Zeichen]] = {}
        for z in await self.db.zeilen("SELECT schriftsatz, daten FROM zeichen ORDER BY schriftsatz, stelle"):
            zeichen.setdefault(z["schriftsatz"], []).append(Zeichen.model_validate_json(z["daten"]))
        return [Schriftsatz(id=s["id"], name=s["name"], vorsilbe=s["vorsilbe"], geaendert=s["geaendert"], zeichen=zeichen.get(s["id"], []))
                for s in await self.db.zeilen("SELECT * FROM schriftsatz ORDER BY geaendert DESC")]

    async def einer(self, kennung: str) -> Schriftsatz:
        s = await self.db.zeile("SELECT * FROM schriftsatz WHERE id=?", (kennung,))
        if s is None:
            raise SatzUnbekannt("Diesen Schriftsatz gibt es nicht.")
        zeilen = await self.db.zeilen("SELECT daten FROM zeichen WHERE schriftsatz=? ORDER BY stelle", (kennung,))
        return Schriftsatz(id=s["id"], name=s["name"], vorsilbe=s["vorsilbe"], geaendert=s["geaendert"],
                           zeichen=[Zeichen.model_validate_json(z["daten"]) for z in zeilen])

    async def anlegen(self, name: str, vorsilbe: str) -> str:
        """`vorsilbe` wird bei Bedarf mit einer Zahl eindeutig."""
        kennung = str(uuid4())

        def arbeit(v: sqlite3.Connection) -> None:
            vergeben = {z[0] for z in v.execute("SELECT vorsilbe FROM schriftsatz")}
            v.execute("INSERT INTO schriftsatz VALUES (?, ?, ?, ?, ?)", (kennung, name, _frei(vorsilbe, vergeben), _jetzt(), ERSTES))
        await self.db.transaktion(arbeit)
        return kennung

    async def umbenennen(self, kennung: str, name: str, vorsilbe: str) -> None:
        def arbeit(v: sqlite3.Connection) -> None:
            if v.execute("SELECT 1 FROM schriftsatz WHERE vorsilbe=? AND id<>?", (vorsilbe, kennung)).fetchone():
                raise SatzFehler(f"Den Klassennamen {vorsilbe} trägt schon ein anderer Schriftsatz.")
            if not v.execute("UPDATE schriftsatz SET name=?, vorsilbe=?, geaendert=? WHERE id=?",
                             (name, vorsilbe, _jetzt(), kennung)).rowcount:
                raise SatzUnbekannt("Diesen Schriftsatz gibt es nicht.")
        await self.db.transaktion(arbeit)

    async def loeschen(self, kennung: str) -> None:
        def arbeit(v: sqlite3.Connection) -> None:
            v.execute("DELETE FROM zeichen WHERE schriftsatz=?", (kennung,))
            v.execute("DELETE FROM schriftsatz WHERE id=?", (kennung,))
        await self.db.transaktion(arbeit)

    # --- Zeichen ------------------------------------------------------------------------------------------------------

    async def aufnehmen(self, kennung: str, neue: Iterable[Zeichen]) -> list[str]:
        """Hängt Zeichen an. Eine einmal vergebene Stelle bekommt nie ein anderes Symbol, sonst zeigten eingebundene Seiten
        nach dem Löschen plötzlich etwas Falsches."""
        def arbeit(v: sqlite3.Connection) -> list[str]:
            satz = v.execute("SELECT naechstes FROM schriftsatz WHERE id=?", (kennung,)).fetchone()
            if satz is None:
                raise SatzUnbekannt("Diesen Schriftsatz gibt es nicht.")
            stelle, namen, ids = satz[0], _namen(v, kennung), []
            for z in neue:
                if stelle > LETZTES:
                    raise SatzFehler("Der Schriftsatz ist voll. Mehr Zeichen passen nicht in den privaten Bereich einer Schrift.")
                z = z.model_copy(update={"id": str(uuid4()), "zeichen": stelle, "name": _frei(z.name, namen)})
                namen.add(z.name)
                v.execute("INSERT INTO zeichen VALUES (?, ?, ?, ?)", (z.id, kennung, stelle, z.model_dump_json()))
                ids.append(z.id)
                stelle += 1
            v.execute("UPDATE schriftsatz SET naechstes=?, geaendert=? WHERE id=?", (stelle, _jetzt(), kennung))
            return ids
        return await self.db.transaktion(arbeit)

    async def aendern(self, kennung: str, zeichen: str, aenderung: dict[str, object]) -> None:
        def arbeit(v: sqlite3.Connection) -> None:
            zeile = v.execute("SELECT daten FROM zeichen WHERE id=? AND schriftsatz=?", (zeichen, kennung)).fetchone()
            if zeile is None:
                raise SatzUnbekannt("Dieses Zeichen gibt es nicht.")
            z = Zeichen.model_validate_json(zeile[0])
            if aenderung.get("name", z.name) != z.name and aenderung["name"] in _namen(v, kennung):
                raise SatzFehler(f"Den Namen {aenderung['name']} gibt es in diesem Schriftsatz schon.")
            v.execute("UPDATE zeichen SET daten=? WHERE id=?", (z.model_copy(update=aenderung).model_dump_json(), zeichen))
            v.execute("UPDATE schriftsatz SET geaendert=? WHERE id=?", (_jetzt(), kennung))
        await self.db.transaktion(arbeit)

    async def entfernen(self, kennung: str, zeichen: str) -> None:
        def arbeit(v: sqlite3.Connection) -> None:
            v.execute("DELETE FROM zeichen WHERE id=? AND schriftsatz=?", (zeichen, kennung))
            v.execute("UPDATE schriftsatz SET geaendert=? WHERE id=?", (_jetzt(), kennung))
        await self.db.transaktion(arbeit)


class Mischungen:
    """Die Pläne der gemischten Schriften. Die gebaute Schrift selbst liegt bei den eigenen Schriften im Katalog."""

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> list[Mischung]:
        """Die zuletzt geänderte zuerst."""
        return [Mischung.model_validate_json(z["daten"]) for z in await self.db.zeilen("SELECT daten FROM mischung ORDER BY geaendert DESC")]

    async def eine(self, kennung: str) -> Mischung:
        zeile = await self.db.zeile("SELECT daten FROM mischung WHERE id=?", (kennung,))
        if zeile is None:
            raise SatzUnbekannt("Diese Schrift gibt es in der Werkstatt nicht.")
        return Mischung.model_validate_json(zeile["daten"])

    async def anlegen(self, plan: Plan) -> Mischung:
        neu = Mischung(**plan.model_dump(), id=str(uuid4()), geaendert=_jetzt())

        def arbeit(v: sqlite3.Connection) -> None:
            v.execute("INSERT INTO mischung VALUES (?, ?, ?)", (neu.id, neu.geaendert, neu.model_dump_json()))
        await self.db.transaktion(arbeit)
        return neu

    async def aendern(self, kennung: str, aenderung: dict[str, object]) -> Mischung:
        """Ändert nur die genannten Felder, damit Bau und Bedienung sich nicht überschreiben."""
        def arbeit(v: sqlite3.Connection) -> Mischung:
            zeile = v.execute("SELECT daten FROM mischung WHERE id=?", (kennung,)).fetchone()
            if zeile is None:
                raise SatzUnbekannt("Diese Schrift gibt es in der Werkstatt nicht.")
            neu = Mischung.model_validate_json(zeile[0]).model_copy(update={**aenderung, "geaendert": _jetzt()})
            v.execute("UPDATE mischung SET geaendert=?, daten=? WHERE id=?", (neu.geaendert, neu.model_dump_json(), kennung))
            return neu
        return await self.db.transaktion(arbeit)

    async def loeschen(self, kennung: str) -> None:
        def arbeit(v: sqlite3.Connection) -> None:
            v.execute("DELETE FROM mischung WHERE id=?", (kennung,))
        await self.db.transaktion(arbeit)


def _namen(v: sqlite3.Connection, kennung: str) -> set[str]:
    return {Zeichen.model_validate_json(z[0]).name for z in v.execute("SELECT daten FROM zeichen WHERE schriftsatz=?", (kennung,))}


def _frei(name: str, vergeben: set[str]) -> str:
    kandidat, i = name, 2
    while kandidat in vergeben:
        kandidat, i = f"{name}-{i}", i + 1
    return kandidat
