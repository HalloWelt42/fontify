"""Die Symbolsuche: über alle Sets gemeinsam oder in ausgewählten. Jedes Wort muss treffen; ein deutsches Wort trifft auch
über seine englischen Entsprechungen (symbole.toml)."""

from __future__ import annotations

import re
from array import array
from collections import Counter, OrderedDict

from pydantic import BaseModel, Field

from app.modell.symbol import Stil, Symbol

from .bestand import JE_SET, Symbolbestand, set_von
from .ordnung import Ordnung

HOECHSTENS = 200
GEMERKT = 24                                 # so viele letzte Suchen bleiben zum Nachladen im Speicher
GENAU, BEGINNT = 0, 1


class Symbolanfrage(BaseModel):
    q: str = Field("", max_length=100)
    satz: list[str] = []
    gruppe: list[str] = []
    lizenz: list[str] = []
    stil: list[Stil] = []
    ab: int = Field(0, ge=0)
    anzahl: int = Field(120, ge=1, le=HOECHSTENS)


class Symbolergebnis(BaseModel):
    gesamt: int
    treffer: list[Symbol]
    je_satz: dict[str, int] = {}             # Treffer je Set, unabhängig von der Auswahl der Sets
    auch: list[str] = []                     # englische Wörter, nach denen zusätzlich gesucht wurde


def _worte(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold().replace("_", " "))


def _teil(wort: str) -> str:
    return " AND ".join(f'"{w}"*' for w in wort.split())


class Symbolsuche:
    def __init__(self, bestand: Symbolbestand, ordnung: Ordnung) -> None:
        self.bestand, self.ordnung = bestand, ordnung
        self.aus: set[str] = set()           # ausgeschaltete Sets, setzt der Ablauf
        self._gemerkt: OrderedDict[str, array] = OrderedDict()

    def vergessen(self) -> None:
        self._gemerkt.clear()

    async def suchen(self, a: Symbolanfrage) -> Symbolergebnis:
        worte = _worte(a.q)
        alle = await self._treffer(worte)
        gewaehlt = {n for n, s in self.bestand.sets.items() if self._passt(s, a)}
        je_satz = Counter(set_von(n) for n in alle)
        gesucht = {n for n in gewaehlt if not a.satz or self.bestand.sets[n].kennung in a.satz}
        folge = alle if gesucht >= je_satz.keys() else array("q", [n for n in alle if set_von(n) in gesucht])
        return Symbolergebnis(
            gesamt=len(folge), treffer=await self.bestand.symbole(folge[a.ab:a.ab + a.anzahl]),
            je_satz={self.bestand.sets[n].kennung: z for n, z in je_satz.items() if n in gewaehlt},
            auch=sorted({e for w in worte for e in self.ordnung.deutsch.get(w, []) if e != w}))

    def _passt(self, s, a: Symbolanfrage) -> bool:
        return (s.kennung not in self.aus or s.kennung in a.satz) and (not a.gruppe or s.gruppe in a.gruppe) \
            and (not a.lizenz or s.lizenz in a.lizenz) and (not a.stil or s.stil in a.stil)

    async def _treffer(self, worte: list[str]) -> array:
        schluessel = " ".join(worte)
        if schluessel in self._gemerkt:
            self._gemerkt.move_to_end(schluessel)
            return self._gemerkt[schluessel]
        ergebnis = await self._gereiht(worte) if worte else self._alle()
        self._gemerkt[schluessel] = ergebnis
        if len(self._gemerkt) > GEMERKT:
            self._gemerkt.popitem(last=False)
        return ergebnis

    def _alle(self) -> array:
        return array("q", [n * JE_SET + i for n, s in self.bestand.sets.items() for i in range(s.anzahl)])

    async def _gereiht(self, worte: list[str]) -> array:
        """Zuerst Namen, die genau so heißen, dann solche, die so beginnen, dann der Rest; darin die Reihenfolge der Sets."""
        ausdruck = " AND ".join("(" + " OR ".join(f"({_teil(e)})" for e in [w, *self.ordnung.deutsch.get(w, [])]) + ")" for w in worte)
        nummern = await self.bestand.nummern_zu(ausdruck)
        # Symbole heißen englisch: Bei einem deutschen Wort zählt erst seine Entsprechung ("home" vor der Marke "Haus")
        uebersetzt = self.ordnung.deutsch.get(worte[0], []) if len(worte) == 1 else []
        ziele = [z.replace(" ", "-") for z in (*uebersetzt, " ".join(worte))]
        namen = await self.bestand.namen_zu(nummern)

        def rang(n: int) -> tuple[int, int, int]:
            name = namen.get(n, "")
            for i, ziel in enumerate(ziele):
                if name == ziel:
                    return GENAU, i, n
            for i, ziel in enumerate(ziele):
                if name.startswith(ziel + "-"):
                    return BEGINNT + name.count("-"), i, n
            return BEGINNT + 3 + name.count("-"), 0, n
        return array("q", sorted(nummern, key=rang))
