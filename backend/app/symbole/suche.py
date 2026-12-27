"""Die Symbolsuche: über alle Sets gemeinsam oder in ausgewählten. Jedes Wort muss treffen; ein deutsches Wort trifft auch
über seine englischen Entsprechungen (symbole.toml)."""

from __future__ import annotations

import re
from array import array
from collections import Counter, OrderedDict
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.modell.suche import Bedeutung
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
    bedeutung: Bedeutung = ""
    ab: int = Field(0, ge=0)
    anzahl: int = Field(120, ge=1, le=HOECHSTENS)


class Symbolergebnis(BaseModel):
    gesamt: int
    treffer: list[Symbol]
    je_satz: dict[str, int] = {}             # Treffer je Set, unabhängig von der Auswahl der Sets
    auch: list[str] = []                     # englische Wörter, nach denen zusätzlich gesucht wurde
    woertlich: int = 0                       # so viele Treffer enthalten die Suchwörter; danach folgen die ähnlichen
    begriffe: list[str] = []                 # Bildbegriffe, in die das Sprachmodell die Eingabe übersetzt hat
    hinweis: str = ""                        # warum die semantische Suche gerade nichts beiträgt


@dataclass
class Aehnliche:
    """Was zur Eingabe passt, ohne ihre Wörter zu enthalten: je Begriff die Nummern seiner Symbole, der nächste zuerst."""
    begriffe: list[array]
    je_begriff: int
    hoechstens: int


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

    async def suchen(self, a: Symbolanfrage, aehnliche: Aehnliche | None = None) -> Symbolergebnis:
        worte = _worte(a.q)
        alle = await self._treffer(worte)
        gewaehlt = {n for n, s in self.bestand.sets.items() if self._passt(s, a)}
        je_satz = Counter(set_von(n) for n in alle)
        gesucht = {n for n in gewaehlt if not a.satz or self.bestand.sets[n].kennung in a.satz}
        folge = alle if gesucht >= je_satz.keys() else array("q", [n for n in alle if set_von(n) in gesucht])
        woertlich = len(folge)
        if aehnliche:
            dazu = self._dazu(aehnliche, set(alle), gewaehlt)
            je_satz += Counter(set_von(n) for n in dazu)
            folge = folge + array("q", [n for n in dazu if set_von(n) in gesucht])
        return Symbolergebnis(
            gesamt=len(folge), woertlich=woertlich, treffer=await self.bestand.symbole(folge[a.ab:a.ab + a.anzahl]),
            je_satz={self.bestand.sets[n].kennung: z for n, z in je_satz.items() if n in gewaehlt},
            auch=sorted({e for w in worte for e in self.ordnung.deutsch.get(w, []) if e != w}))

    @staticmethod
    def _dazu(aehnliche: Aehnliche, bekannt: set[int], gewaehlt: set[int]) -> array:
        ergebnis = array("q")
        for nummern in aehnliche.begriffe:
            ergebnis.extend([n for n in nummern if set_von(n) in gewaehlt and n not in bekannt][:aehnliche.je_begriff])
            if len(ergebnis) >= aehnliche.hoechstens:
                break
        return ergebnis[:aehnliche.hoechstens]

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
