"""Was dem Nutzer gehört und nie neu erzeugt werden kann: Einordnungen von Hand, ausgeblendete
Schriften und ausgeschaltete Symbolsets. Liegt in der Datenbank der App, getrennt vom Suchindex, und wird mitgesichert.
Die Schriftsätze der Werkstatt haben ihre eigene Ablage (schriftsaetze.py)."""

from __future__ import annotations

from appkern.datenbank import Datenbank

SCHEMA = ["""
CREATE TABLE einordnung_eigen (familie TEXT NOT NULL, kategorie TEXT NOT NULL, wert INTEGER,
  PRIMARY KEY (familie, kategorie)) WITHOUT ROWID;
CREATE TABLE ausgeblendet (familie TEXT PRIMARY KEY) WITHOUT ROWID;
""", """
CREATE TABLE symbolset_aus (satz TEXT PRIMARY KEY) WITHOUT ROWID;
"""]


class Eigenes:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def einrichten(self) -> None:
        await self.db.einrichten("fontify", SCHEMA)

    async def einordnungen(self) -> dict[str, dict[str, int | None]]:
        """Familie zu Kategorie zu Wert; None heißt: von Hand entfernt."""
        ergebnis: dict[str, dict[str, int | None]] = {}
        for z in await self.db.zeilen("SELECT familie, kategorie, wert FROM einordnung_eigen"):
            ergebnis.setdefault(z["familie"], {})[z["kategorie"]] = z["wert"]
        return ergebnis

    async def einordnen(self, familie: str, kategorie: str, wert: int | None) -> None:
        await self.db.ausfuehren("INSERT INTO einordnung_eigen (familie, kategorie, wert) VALUES (?, ?, ?) "
                                 "ON CONFLICT(familie, kategorie) DO UPDATE SET wert=excluded.wert", (familie, kategorie, wert))

    async def ausgeblendete(self) -> set[str]:
        return {z["familie"] for z in await self.db.zeilen("SELECT familie FROM ausgeblendet")}

    async def ausblenden(self, familie: str) -> None:
        await self.db.ausfuehren("INSERT INTO ausgeblendet (familie) VALUES (?) ON CONFLICT DO NOTHING", (familie,))

    async def einblenden(self, familie: str) -> None:
        await self.db.ausfuehren("DELETE FROM ausgeblendet WHERE familie=?", (familie,))

    async def ausgeschaltete_sets(self) -> set[str]:
        return {z["satz"] for z in await self.db.zeilen("SELECT satz FROM symbolset_aus")}

    async def set_schalten(self, satz: str, an: bool) -> None:
        if an:
            await self.db.ausfuehren("DELETE FROM symbolset_aus WHERE satz=?", (satz,))
        else:
            await self.db.ausfuehren("INSERT INTO symbolset_aus (satz) VALUES (?) ON CONFLICT DO NOTHING", (satz,))
