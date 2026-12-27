"""Was dem Nutzer gehört und nie neu erzeugt werden kann: Favoriten, Themen, Farben, Einordnungen von Hand, ausgeblendete
Schriften, ausgeschaltete Symbolsets und übersetzte Beschreibungen. Liegt in der Datenbank der App, getrennt vom Suchindex, und wird mitgesichert.
Die Schriftsätze der Werkstatt haben ihre eigene Ablage (schriftsaetze.py)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

from appkern.datenbank import Datenbank

from app.modell.schrift import Rolle, Thema

SCHEMA = ["""
CREATE TABLE einordnung_eigen (familie TEXT NOT NULL, kategorie TEXT NOT NULL, wert INTEGER,
  PRIMARY KEY (familie, kategorie)) WITHOUT ROWID;
CREATE TABLE ausgeblendet (familie TEXT PRIMARY KEY) WITHOUT ROWID;
""", """
CREATE TABLE symbolset_aus (satz TEXT PRIMARY KEY) WITHOUT ROWID;
""", """
CREATE TABLE favorit (familie TEXT PRIMARY KEY, seit TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE thema (id TEXT PRIMARY KEY, name TEXT NOT NULL, geaendert TEXT NOT NULL, rollen TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE farbe (nummer INTEGER PRIMARY KEY, wert TEXT NOT NULL UNIQUE);
INSERT INTO farbe (wert) VALUES ('#f4ae6c'), ('#ef5350'), ('#ffca28'), ('#26a69a'), ('#42a5f5'), ('#5c6bc0'), ('#8d6e63');
""", """
CREATE TABLE uebersetzung (familie TEXT PRIMARY KEY, pruefwert TEXT NOT NULL, text TEXT NOT NULL) WITHOUT ROWID;
"""]


class ThemaUnbekannt(LookupError):
    pass


def _jetzt() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _thema(z: dict) -> Thema:
    return Thema(id=z["id"], name=z["name"], geaendert=z["geaendert"], rollen=json.loads(z["rollen"]))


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

    # --- Favoriten ----------------------------------------------------------------------------------------------------

    async def favoriten(self) -> set[str]:
        return {z["familie"] for z in await self.db.zeilen("SELECT familie FROM favorit")}

    async def merken(self, familie: str, an: bool) -> None:
        if an:
            await self.db.ausfuehren("INSERT INTO favorit (familie, seit) VALUES (?, ?) ON CONFLICT DO NOTHING", (familie, _jetzt()))
        else:
            await self.db.ausfuehren("DELETE FROM favorit WHERE familie=?", (familie,))

    async def vergessen(self, familie: str) -> None:
        """Eine eigene Schrift ist gelöscht: nichts soll mehr auf sie zeigen."""
        for tabelle in ("favorit", "ausgeblendet", "einordnung_eigen", "uebersetzung"):
            await self.db.ausfuehren(f"DELETE FROM {tabelle} WHERE familie=?", (familie,))
        for t in await self.themen():
            if any(r.familie == familie for r in t.rollen):
                await self.thema_aendern(t.id, None, [r for r in t.rollen if r.familie != familie])

    # --- Übersetzte Beschreibungen ------------------------------------------------------------------------------------

    async def uebersetzung(self, familie: str, pruefwert: str) -> str:
        """Leer, wenn es keine gibt oder sie zu einem älteren Original gehört."""
        z = await self.db.zeile("SELECT text FROM uebersetzung WHERE familie=? AND pruefwert=?", (familie, pruefwert))
        return z["text"] if z else ""

    async def uebersetzung_merken(self, familie: str, pruefwert: str, text: str) -> None:
        await self.db.ausfuehren("INSERT INTO uebersetzung (familie, pruefwert, text) VALUES (?, ?, ?) ON CONFLICT(familie) DO UPDATE SET "
                                 "pruefwert=excluded.pruefwert, text=excluded.text", (familie, pruefwert, text))

    # --- Farben für Symbole -------------------------------------------------------------------------------------------

    async def farben(self) -> list[str]:
        return [z["wert"] for z in await self.db.zeilen("SELECT wert FROM farbe ORDER BY nummer")]

    async def farbe_merken(self, wert: str, an: bool) -> None:
        await self.db.ausfuehren("INSERT INTO farbe (wert) VALUES (?) ON CONFLICT DO NOTHING" if an else "DELETE FROM farbe WHERE wert=?", (wert,))

    # --- Themen -------------------------------------------------------------------------------------------------------

    async def themen(self) -> list[Thema]:
        return [_thema(z) for z in await self.db.zeilen("SELECT * FROM thema ORDER BY name COLLATE NOCASE, id")]

    async def thema(self, kennung: str) -> Thema:
        z = await self.db.zeile("SELECT * FROM thema WHERE id=?", (kennung,))
        if z is None:
            raise ThemaUnbekannt("Dieses Thema gibt es nicht.")
        return _thema(z)

    async def thema_anlegen(self, name: str, rollen: list[Rolle]) -> Thema:
        neu = Thema(id=str(uuid4()), name=name, geaendert=_jetzt(), rollen=rollen)
        await self.db.ausfuehren("INSERT INTO thema (id, name, geaendert, rollen) VALUES (?, ?, ?, ?)",
                                 (neu.id, neu.name, neu.geaendert, _rollen(rollen)))
        return neu

    async def thema_aendern(self, kennung: str, name: str | None, rollen: list[Rolle] | None) -> Thema:
        """None lässt den Teil, wie er ist."""
        alt = await self.thema(kennung)
        await self.db.ausfuehren("UPDATE thema SET name=?, rollen=?, geaendert=? WHERE id=?",
                                 (name or alt.name, _rollen(alt.rollen if rollen is None else rollen), _jetzt(), kennung))
        return await self.thema(kennung)

    async def thema_loeschen(self, kennung: str) -> None:
        await self.db.ausfuehren("DELETE FROM thema WHERE id=?", (kennung,))


def _rollen(rollen: list[Rolle]) -> str:
    return json.dumps([r.model_dump() for r in rollen], ensure_ascii=False)
