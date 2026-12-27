"""Die Ablage der semantischen Suche: Embeddings von Schriften und Symbolbegriffen, dazu gemerkte Suchanfragen. Eine eigene
SQLite-Datei, jederzeit neu berechenbar. Nur hier steht ihr SQL.

Ein Raum ("schrift", "symbol") hält gleichartige Einträge; der Prüfwert zeigt, ob sich der Text dahinter geändert hat."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np

from appkern.datenbank import Datenbank

from .naehe import Raum

SCHEMA = ["""
CREATE TABLE vektor (raum TEXT NOT NULL, schluessel TEXT NOT NULL, pruefwert TEXT NOT NULL, daten BLOB NOT NULL,
  PRIMARY KEY (raum, schluessel));
CREATE TABLE gemerkt (id INTEGER PRIMARY KEY, art TEXT NOT NULL, eingabe TEXT NOT NULL, wert BLOB NOT NULL, UNIQUE (art, eingabe));
CREATE TABLE stand (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL) WITHOUT ROWID;
"""]
GEMERKT_HOECHSTENS = 5_000


class Sinnablage:
    def __init__(self, datei: Path) -> None:
        self.datei, self.db = datei, Datenbank(datei)

    async def oeffnen(self) -> None:
        await self.db.oeffnen()
        await self.db.einrichten("sinn", SCHEMA)

    async def schliessen(self) -> None:
        await self.db.schliessen()

    # --- Stand --------------------------------------------------------------------------------------------------------

    async def stand(self) -> dict[str, str]:
        return {z["schluessel"]: z["wert"] for z in await self.db.zeilen("SELECT schluessel, wert FROM stand")}

    async def stand_setzen(self, schluessel: str, wert: str) -> None:
        await self.db.ausfuehren("INSERT INTO stand VALUES (?, ?) ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert", (schluessel, wert))

    async def neues_modell(self, modell: str, vektorart: str) -> None:
        """Embeddings verschiedener Modelle lassen sich nicht vergleichen: Alles beginnt von vorn."""
        def arbeit(v: sqlite3.Connection) -> None:
            v.execute("DELETE FROM vektor")
            v.execute("DELETE FROM gemerkt WHERE art=?", (vektorart,))
            v.execute("DELETE FROM stand")
            v.execute("INSERT INTO stand VALUES ('modell', ?)", (modell,))
        await self.db.transaktion(arbeit)

    # --- Embeddings ---------------------------------------------------------------------------------------------------

    async def pruefwerte(self, raum: str) -> dict[str, str]:
        return {z["schluessel"]: z["pruefwert"] for z in await self.db.zeilen("SELECT schluessel, pruefwert FROM vektor WHERE raum=?", (raum,))}

    async def zahlen(self) -> dict[str, int]:
        return {z["raum"]: z["n"] for z in await self.db.zeilen("SELECT raum, count(*) AS n FROM vektor GROUP BY raum")}

    async def setzen(self, raum: str, eintraege: Iterable[tuple[str, str, bytes]]) -> None:
        werte = [(raum, *e) for e in eintraege]

        def arbeit(v: sqlite3.Connection) -> None:
            v.executemany("INSERT INTO vektor VALUES (?, ?, ?, ?) ON CONFLICT(raum, schluessel) DO UPDATE SET "
                          "pruefwert=excluded.pruefwert, daten=excluded.daten", werte)
        await self.db.transaktion(arbeit)

    async def entfernen(self, raum: str, schluessel: Sequence[str]) -> None:
        await self.db.ausfuehren("DELETE FROM vektor WHERE raum=? AND schluessel IN (SELECT value FROM json_each(?))",
                                 (raum, json.dumps(list(schluessel))))

    def raum_lesen(self, raum: str) -> Raum:
        """Liest einen Raum Zeile für Zeile in eine Tabelle, damit nichts doppelt im Speicher liegt (läuft im Faden)."""
        v = sqlite3.connect(f"file:{self.datei}?mode=ro", uri=True, isolation_level=None)
        try:
            v.execute("BEGIN")               # Zahl und Zeilen aus demselben Stand
            anzahl, laenge = v.execute("SELECT count(*), coalesce(max(length(daten)), 0) FROM vektor WHERE raum=?", (raum,)).fetchone()
            tabelle, schluessel = np.empty((anzahl, laenge), dtype=np.int8), []
            for i, (k, daten) in enumerate(v.execute("SELECT schluessel, daten FROM vektor WHERE raum=?", (raum,))):
                tabelle[i] = np.frombuffer(daten, dtype=np.int8)
                schluessel.append(k)
            return Raum(schluessel, tabelle)
        finally:
            v.close()

    # --- Gemerkte Anfragen --------------------------------------------------------------------------------------------

    async def gemerkt(self, art: str, eingabe: str) -> bytes | None:
        z = await self.db.zeile("SELECT wert FROM gemerkt WHERE art=? AND eingabe=?", (art, eingabe))
        return z["wert"] if z else None

    async def merken(self, art: str, eingabe: str, wert: bytes) -> None:
        def arbeit(v: sqlite3.Connection) -> None:
            v.execute("INSERT OR REPLACE INTO gemerkt (art, eingabe, wert) VALUES (?, ?, ?)", (art, eingabe, wert))
            v.execute("DELETE FROM gemerkt WHERE id <= (SELECT max(id) FROM gemerkt) - ?", (GEMERKT_HOECHSTENS,))
        await self.db.transaktion(arbeit)
