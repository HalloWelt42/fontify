"""Die Suche. Jeder Begriff muss treffen: im Namen, als Kategorie, als Sprache, beim Gestalter oder in der Beschreibung.
Die Punkte je Treffer bestimmen die Reihenfolge (suche.toml).

Filter: Innerhalb einer Gruppe gilt eine von mehreren Kategorien, zwischen den Gruppen müssen alle zutreffen."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from typing import Literal
from urllib.parse import unquote_plus

from pydantic import BaseModel, Field

from app.einordnung.ordner import Regelwerk
from app.modell.schrift import Einordnung, Familie, Rang
from app.modell.suche import Bedeutung

from .bestand import BESCHREIBUNG, GESTALTER, Bestand
from .wortschatz import Begriff, Suchregeln, Wortschatz, worte

Sortierung = Literal["passend", "name", "neu", "groesse", "beliebt", "verbreitet"]
Ausgeblendete = Literal["ohne", "auch", "nur"]
Meine = Literal["", "favorit", "eigen"]
IN_ADRESSE = re.compile(r"^\s*https?://\S*?(?:[?&]family=|/specimen/)([^:&/?#|\s]+)")   # eine eingefügte Schriftadresse
HOECHSTENS = 200                             # Treffer je Abruf; die Oberfläche lädt beim Scrollen nach


class Anfrage(BaseModel):
    q: str = Field("", max_length=500)
    kategorie: list[str] = []
    sprache: list[str] = []                  # Kennung (de_Latn) oder Code (de)
    zeichen: str = Field("", max_length=100)
    lizenz: list[str] = []
    variabel: bool | None = None
    ausgeblendet: Ausgeblendete = "ohne"     # was der Nutzer ausgeblendet hat: weglassen, mitzeigen oder nur das
    meine: Meine = ""                        # nur Favoriten oder nur eigene Schriften
    sortierung: Sortierung = "passend"
    umgekehrt: bool = False
    bedeutung: Bedeutung = ""
    ab: int = Field(0, ge=0)
    anzahl: int = Field(60, ge=1, le=HOECHSTENS)


class Verstanden(BaseModel):
    """Wie ein Suchbegriff gelesen wurde, damit die Oberfläche es zeigen kann."""
    text: str
    kategorien: list[str] = []
    sprachen: int = 0
    treffer: int = 0


class Treffer(BaseModel):
    kennung: str
    name: str
    gestalter: str
    lizenz: str
    variabel: bool
    schnitte: int
    kursiv: bool
    kategorien: list[Einordnung]
    rang: Rang
    ausgeblendet: bool
    favorit: bool
    eigen: bool
    punkte: int = 0


class Ergebnis(BaseModel):
    gesamt: int
    treffer: list[Treffer]
    verstanden: list[Verstanden] = []
    je_meine: dict[str, int] = {}            # Zahl der Favoriten und eigenen Schriften, unabhängig von der Suche
    je_kategorie: dict[str, int] = {}        # Zahl der Treffer je Kategorie, über alle Treffer
    vorschlaege: list[str] = []
    woertlich: int = 0                       # so viele Treffer passen wörtlich; danach folgen die ähnlichen
    begriffe: list[str] = []                 # Kategorien, in die das Sprachmodell die Eingabe übersetzt hat
    hinweis: str = ""                        # warum die semantische Suche gerade nichts beiträgt
    sprung: dict[str, int] = {}              # nach Namen sortiert: je Anfangsbuchstabe die Stelle des ersten Treffers


def aus_adresse(eingabe: str) -> str:
    """Aus einer eingefügten Schriftadresse der Name der Schrift, sonst die Eingabe selbst."""
    return unquote_plus(m[1]) if (m := IN_ADRESSE.match(eingabe)) else eingabe


class UnbekannterFilter(ValueError):
    pass


class Suche:
    """Hält Namen und Einordnungen im Speicher (rund 2.000 Familien); Sprachen, Zeichen und Text fragt sie ab."""

    def __init__(self, bestand: Bestand, werk: Regelwerk, regeln: Suchregeln) -> None:
        self.bestand, self.werk, self.regeln = bestand, werk, regeln
        self.familien: dict[int, Familie] = {}
        self.einordnungen: dict[int, list[Einordnung]] = {}
        self.nummern: dict[str, int] = {}
        self.raenge: dict[str, Rang] = {}        # je Kennung, setzt der Ablauf
        self.ausgeblendet: set[str] = set()      # Kennungen, setzt der Ablauf
        self.favoriten: set[str] = set()         # Kennungen, setzt der Ablauf
        self._namen: dict[int, list[str]] = {}
        self._wortschatz = Wortschatz(werk, [], {}, regeln)
        self._sprachkennungen: dict[str, set[str]] = {}

    async def laden(self) -> None:
        """Nach dem Start und nach jedem Einlesen."""
        familien, einordnungen = await self.bestand.familien(), await self.bestand.einordnungen()
        sprachen = [s for s, _ in await self.bestand.sprachen()]
        self._wortschatz = Wortschatz(self.werk, sprachen, await self.bestand.systeme(), self.regeln)
        self._sprachkennungen = {}
        for s in sprachen:
            for schluessel in (s.kennung, s.code):
                self._sprachkennungen.setdefault(schluessel.casefold(), set()).add(s.kennung)
        self.familien, self.einordnungen = familien, einordnungen
        self.nummern = {f.kennung: n for n, f in familien.items()}
        self._namen = {n: worte(f.name) for n, f in familien.items()}

    async def einordnung_neu_laden(self) -> None:
        self.einordnungen = await self.bestand.einordnungen()

    # --- Suchen -------------------------------------------------------------------------------------------------------

    async def suchen(self, anfrage: Anfrage, aehnliche: Sequence[int] = ()) -> Ergebnis:
        """`aehnliche`: Schriften, die dem Sinn nach passen, die nächsten zuerst. Sie folgen den wörtlichen Treffern."""
        anfrage = anfrage.model_copy(update={"q": aus_adresse(anfrage.q)})
        begriffe = self._wortschatz.verstehen(anfrage.q)
        je_begriff = [await self._punkte(b) for b in begriffe]
        gefiltert = await self._gefiltert(anfrage)
        punkte = dict.fromkeys(gefiltert, 0)
        verstanden = []
        for b, je_familie in zip(begriffe, je_begriff, strict=True):
            verstanden.append(Verstanden(text=b.text, kategorien=sorted(b.bedeutung.kategorien),
                                         sprachen=len(b.bedeutung.sprachen), treffer=len(je_familie)))
            punkte = {n: p + je_familie[n] for n, p in punkte.items() if n in je_familie}
        self._ganze_eingabe(anfrage.q, punkte)
        folge = self._sortiert(punkte, anfrage.sortierung)
        if anfrage.umgekehrt:
            folge.reverse()
        sprung, woertlich = self._sprung(folge) if anfrage.sortierung == "name" else {}, len(folge)
        folge += [n for n in aehnliche if n in gefiltert and n not in punkte]
        return Ergebnis(
            gesamt=len(folge), woertlich=woertlich, verstanden=verstanden, sprung=sprung,
            treffer=[self._treffer(n, punkte.get(n, 0)) for n in folge[anfrage.ab:anfrage.ab + anfrage.anzahl]],
            je_meine={"favorit": len(self.favoriten & self.nummern.keys()), "eigen": sum(f.eigen is not None for f in self.familien.values())},
            je_kategorie=await self._je_kategorie(anfrage, set(folge), je_begriff),
            vorschlaege=[] if folge or not begriffe else
            self._wortschatz.aehnliche(anfrage.q, (f.name for f in self.familien.values())))

    def nach_kategorien(self, kategorien: Sequence[str], hoechstens: int) -> list[int]:
        """Schriften, auf die mindestens die Hälfte der Kategorien zutrifft; die erste zählt am meisten, bei Gleichstand
        kommt Beliebtes zuerst."""
        gewicht = {k: 1 - 0.15 * i for i, k in enumerate(kategorien)}
        punkte: dict[int, float] = {}
        for n, einordnung in self.einordnungen.items():
            passend = [e for e in einordnung if e.kategorie in gewicht]
            if passend and len(passend) * 2 >= len(gewicht):
                punkte[n] = round(sum(gewicht[e.kategorie] * (1 + e.wert / 100) for e in passend), 1)
        return sorted(punkte, key=lambda n: (-punkte[n], self._rang(n).beliebtheit or float("inf")))[:hoechstens]

    async def _je_kategorie(self, a: Anfrage, folge: set[int], je_begriff: list[dict[int, int]]) -> dict[str, int]:
        """Was eine Kategorie ergäbe. Innerhalb einer Gruppe gilt "oder", deshalb zählt sie ohne ihre eigene Auswahl."""
        zahl = Counter(e.kategorie for n in folge for e in self.einordnungen.get(n, []))
        for gruppe in {self.werk.nach_id[k].gruppe for k in a.kategorie}:
            ohne = a.model_copy(update={"kategorie": [k for k in a.kategorie if self.werk.nach_id[k].gruppe != gruppe]})
            passend = {n for n in await self._gefiltert(ohne) if all(n in p for p in je_begriff)}
            eigene = Counter(e.kategorie for n in passend for e in self.einordnungen.get(n, []) if self.werk.nach_id[e.kategorie].gruppe == gruppe)
            zahl |= eigene                   # nie kleiner als mit Auswahl
        return dict(zahl)

    async def _punkte(self, begriff: Begriff) -> dict[int, int]:
        p = self.regeln.punkte
        ergebnis: dict[int, int] = {}

        def werten(nummern: Iterable[int], punkte: int) -> None:
            for n in nummern:
                ergebnis[n] = max(punkte, ergebnis.get(n, 0))

        text = begriff.text
        for spalte, wert in ((BESCHREIBUNG, p.beschreibung), (GESTALTER, p.gestalter)):
            werten(await self.bestand.im_text(text, spalte), wert)
        if begriff.bedeutung.sprachen:
            werten(await self.bestand.mit_sprachen(sorted(begriff.bedeutung.sprachen)), p.sprache)
        for n, einordnung in self.einordnungen.items():
            if passend := [e.wert for e in einordnung if e.kategorie in begriff.bedeutung.kategorien]:
                werten([n], p.kategorie + max(passend))
        teile = text.split()
        for n, name in self._namen.items():
            if all(any(w.startswith(t) for w in name) for t in teile) or "".join(name).startswith("".join(teile)):
                werten([n], p.wort_im_namen)
        return ergebnis

    def _ganze_eingabe(self, eingabe: str, punkte: dict[int, int]) -> None:
        gesucht = "".join(worte(eingabe))
        if not gesucht:
            return
        for n in punkte:
            name = "".join(self._namen[n])
            if name == gesucht:
                punkte[n] += self.regeln.punkte.ganzer_name
            elif name.startswith(gesucht):
                punkte[n] += self.regeln.punkte.name_beginnt

    async def _gefiltert(self, a: Anfrage) -> set[int]:
        nummern = set(self.familien)
        je_gruppe: dict[str, set[str]] = {}
        for k in a.kategorie:
            if k not in self.werk.nach_id:
                raise UnbekannterFilter(f"Die Kategorie {k} gibt es nicht.")
            je_gruppe.setdefault(self.werk.nach_id[k].gruppe, set()).add(k)
        for gesucht in je_gruppe.values():
            nummern &= {n for n, es in self.einordnungen.items() if any(e.kategorie in gesucht for e in es)}
        for s in a.sprache:
            kennungen = self._sprachkennungen.get(s.casefold())
            if not kennungen:
                raise UnbekannterFilter(f"Die Sprache {s} gibt es nicht.")
            nummern &= await self.bestand.mit_sprachen(sorted(kennungen))
        for z in dict.fromkeys(c for c in a.zeichen if not c.isspace()):
            nummern &= await self.bestand.mit_zeichen(ord(z))
        if a.lizenz:
            nummern = {n for n in nummern if self.familien[n].lizenz in a.lizenz}
        if a.meine == "favorit":
            nummern = {n for n in nummern if self.familien[n].kennung in self.favoriten}
        elif a.meine == "eigen":
            nummern = {n for n in nummern if self.familien[n].eigen}
        if a.variabel is not None:
            nummern = {n for n in nummern if bool(self.familien[n].achsen) == a.variabel}
        if a.ausgeblendet != "auch":
            nummern = {n for n in nummern if (self.familien[n].kennung in self.ausgeblendet) == (a.ausgeblendet == "nur")}
        return nummern

    def _sortiert(self, punkte: dict[int, int], sortierung: Sortierung) -> list[int]:
        nach_name = sorted(punkte, key=lambda n: (self.familien[n].name.casefold(), n))
        if sortierung == "neu":
            return sorted(nach_name, key=lambda n: self.familien[n].hinzugefuegt, reverse=True)
        if sortierung == "groesse":
            return sorted(nach_name, key=lambda n: sum(s.groesse for s in self.familien[n].schnitte), reverse=True)
        if sortierung == "name":
            return nach_name

        def platz(n: int) -> float:
            rang = self._rang(n)
            wert = rang.verbreitung if sortierung == "verbreitet" else rang.beliebtheit
            return wert if wert is not None else float("inf")          # ohne Zahl ans Ende
        if sortierung == "passend":                                    # bei gleichen Punkten Beliebtes zuerst
            return sorted(nach_name, key=lambda n: (-punkte[n], platz(n)))
        return sorted(nach_name, key=platz)

    def _sprung(self, folge: list[int]) -> dict[str, int]:
        ergebnis: dict[str, int] = {}
        for i, n in enumerate(folge):
            zeichen = self.familien[n].name[:1].upper()
            ergebnis.setdefault(zeichen if "A" <= zeichen <= "Z" else "#", i)
        return ergebnis

    def _rang(self, nummer: int) -> Rang:
        return self.raenge.get(self.familien[nummer].kennung) or Rang()

    def _treffer(self, nummer: int, punkte: int) -> Treffer:
        f = self.familien[nummer]
        return Treffer(kennung=f.kennung, name=f.name, gestalter=f.gestalter, lizenz=f.lizenz, variabel=bool(f.achsen),
                       schnitte=len(f.schnitte), kursiv=any(s.stil == "italic" for s in f.schnitte),
                       kategorien=self.einordnungen.get(nummer, []), rang=self._rang(nummer),
                       ausgeblendet=f.kennung in self.ausgeblendet, favorit=f.kennung in self.favoriten, eigen=f.eigen is not None,
                       punkte=punkte)
