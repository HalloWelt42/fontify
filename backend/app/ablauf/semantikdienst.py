"""Die semantische Suche und die Übersetzungen im Betrieb. Alle Modelle rechnen über die Leitstelle: Embeddings entstehen einmal
als Auftrag, danach braucht jede neue Suchanfrage nur noch einen kurzen Aufruf. Ohne Leitstelle bleibt die Suche nach Wörtern."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from array import array
from collections.abc import Awaitable, Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import TypeVar

from pydantic import BaseModel

from appkern.app import Geruest
from appkern.app.begleiter import Begleiter
from appkern.auftraege import Art, Auftrag, AuftragAbgebrochen, AuftragFehler, Kontext, Phase
from appkern.leitstelle import Leitstelle, LeitstellenFehler
from appkern.leitstelle.einordnung import als_masse, halten
from appkern.leitstelle.geduld import geduldig
from appkern.leitstelle.modelle import Nachricht

from app.einstellungen import AppEinstellungen
from app.katalog.suche import Anfrage, Ergebnis, aus_adresse
from app.sinn.ablage import Sinnablage
from app.sinn.naehe import Raum, gross_geschrieben, packen, paarweise_gemittelt
from app.sinn.regeln import sinnregeln
from app.symbole.begriffe import sammeln
from app.symbole.suche import Aehnliche, Symbolanfrage, Symbolergebnis

from .katalogdienst import Katalogdienst
from .symboldienst import Symboldienst

logger = logging.getLogger("fontify.semantik")
T = TypeVar("T")
EMBEDDINGS = "embeddings"
SCHRIFT, SYMBOL, FRAGE = "schrift", "symbol", "frage"      # die beiden Räume und die gemerkten Suchanfragen
FERTIG, ABGEBROCHEN = "fertig", "abgebrochen"              # Stand: für welchen Bestand zuletzt gerechnet oder abgebrochen
STAPEL = 64
KUERZESTE_FRAGE = 3                          # Zeichen; darunter gibt es keinen Sinn zu deuten
AUFFRISCHEN_NACH = 200                       # nach so vielen Stapeln sucht die Suche schon im Zwischenstand
TEXT_HOECHSTENS = 900                        # Zeichen je Schrift; danach folgt meist nur noch Geschichte
DAUERT_S = 15                                # rechnet ein Stapel so lange nicht, sagt der Auftrag, worauf er wartet
NACH_START_S, BLICK_S = 20, 60               # der Blick, ob etwas zu rechnen ist, kostet fast nichts
NACH_FEHLER = timedelta(hours=1)
WARTEN_FRAGE_S, WARTEN_KI_S, WARTEN_TEXT_S = 10, 45, 300
MODELL_HALTEN_S = 300                        # nach einer Anfrage folgt oft gleich die nächste
OHNE_RANG = ("beliebtheit", "verbreitung")   # diese Gruppen sagen nichts über das Aussehen
GERADE_NICHT = "Die semantische Suche antwortet gerade nicht."
NOCH_NICHT = "Die semantische Suche ist noch nicht bereit."
GERADE = str.maketrans({"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u00ab": '"', "\u00bb": '"', "\u2018": "'", "\u2019": "'", "\u201a": "'",
                        "\u2013": "-", "\u2014": "-", "\u2011": "-", "\u2026": "...", "\u00a0": " ", "\u202f": " "})


class SemantikFehler(RuntimeError):
    """Mit einer Meldung für den Menschen."""


class Semantikstand(BaseModel):
    an: bool = False                         # Leitstelle eingerichtet und nicht abgeschaltet
    schriften: int = 0                       # so viele Embeddings liegen vor
    symbole: int = 0
    fertig: bool = False                     # sie passen zum jetzigen Bestand


class _ModellGewechselt(Exception):
    pass


def _pruefwert(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _antwortform(name: str, eintrag: dict[str, object]) -> dict[str, object]:
    schema = {"type": "object", "properties": {name: {"type": "array", "items": eintrag, "maxItems": 8}}, "required": [name], "additionalProperties": False}
    return {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}


class Semantikdienst(Begleiter):
    def __init__(self, geruest: Geruest[AppEinstellungen], katalog: Katalogdienst, symbole: Symboldienst) -> None:
        self.geruest, self.katalog, self.symbole = geruest, katalog, symbole
        self.regeln = sinnregeln()
        self.ablage = Sinnablage(geruest.daten / "semantik.sqlite")
        self._raeume: dict[str, Raum] = {}
        self._zahlen: dict[str, int] = {}
        self._fertig = ""
        self._begriffe: dict[str, array] = {}    # je Symbolbegriff die Nummern seiner Symbole
        self._begriffe_zu = ""                   # Fassung des Symbolpakets, aus der sie stammen
        self._begriffe_sperre = asyncio.Lock()
        self._uhr: asyncio.Task | None = None
        self._gescheitert: tuple[str, datetime] | None = None
        self._uebersetzungen: dict[str, asyncio.Task[str]] = {}
        geruest.einstellungen.anbieten("modell_embeddings", geruest.leitstelle_angebot("einbettung"))
        geruest.einstellungen.anbieten("modell_text", geruest.leitstelle_angebot("text"))

    def arten(self) -> list[Art]:
        return [Art(EMBEDDINGS, "Embeddings rechnen", self._rechnen, nach_neustart="fortsetzen", neustart_unschaedlich=True, gegenstand=lambda _e: EMBEDDINGS,
                    phasen=[Phase(schluessel=SCHRIFT, titel="Schriften", symbol="font"), Phase(schluessel=SYMBOL, titel="Symbole", symbol="icons")])]

    # --- Lebenszyklus -------------------------------------------------------------------------------------------------

    async def starten(self) -> None:
        await self.ablage.oeffnen()
        self._uhr = asyncio.create_task(self._regelmaessig(), name="semantik")

    async def stoppen(self) -> None:
        aufgaben = [t for t in (self._uhr, *self._uebersetzungen.values()) if t]
        for t in aufgaben:
            t.cancel()
        await asyncio.gather(*aufgaben, return_exceptions=True)
        await self.ablage.schliessen()

    async def _regelmaessig(self) -> None:
        try:
            await self._auffrischen()
        except Exception:  # noqa: BLE001 - ohne Embeddings bleibt die Suche nach Wörtern
            logger.exception("Embeddings laden")
        await asyncio.sleep(NACH_START_S)
        while True:
            try:
                await self.bei_bedarf_rechnen()
            except Exception:  # noqa: BLE001 - die Uhr läuft weiter, auch wenn ein Blick scheitert
                logger.exception("Embeddings prüfen")
            await asyncio.sleep(BLICK_S)

    async def _auffrischen(self) -> None:
        """Lädt die Embeddings aus der Ablage in den Speicher."""
        for raum in (SCHRIFT, SYMBOL):
            self._raeume[raum] = await asyncio.to_thread(self.ablage.raum_lesen, raum)
        self._zahlen = await self.ablage.zahlen()
        self._fertig = (await self.ablage.stand()).get(FERTIG, "")

    # --- Zugang -------------------------------------------------------------------------------------------------------

    @property
    def leitstelle(self) -> Leitstelle | None:
        return self.geruest.leitstelle if self.geruest.einstellungen.stand.semantik else None

    @property
    def _modell(self) -> str:
        return self.geruest.einstellungen.stand.modell_embeddings

    def _zugang(self) -> Leitstelle:
        if self.leitstelle is None:
            raise SemantikFehler("Dafür braucht Fontify die Leitstelle (Einstellungen, Verbindungen).")
        return self.leitstelle

    async def stand(self) -> Semantikstand:
        return Semantikstand(an=self.leitstelle is not None, schriften=self._zahlen.get(SCHRIFT, 0), symbole=self._zahlen.get(SYMBOL, 0),
                             fertig=bool(self._fertig) and self._fertig == await self._bestand())

    # --- Embeddings rechnen -------------------------------------------------------------------------------------------

    async def _bestand(self) -> str:
        """Ändert sich, sobald etwas neu zu rechnen ist: Modell, Symbolpaket, Schriften oder ihre Einordnung."""
        eingelesen = (await self.katalog.bestand.stand()).get("eingelesen", "")
        kennungen = "\n".join(sorted(self.katalog.suche.nummern))
        return _pruefwert(f"{self._modell}|{self.symbole.stand().fassung}|{eingelesen}|{kennungen}")

    async def bei_bedarf_rechnen(self) -> None:
        if self.leitstelle is None or not (self.katalog.suche.familien or self.symbole.stand().fassung):
            return
        bestand, stand = await self._bestand(), await self.ablage.stand()
        if bestand in (stand.get(FERTIG), stand.get(ABGEBROCHEN)):
            return
        if self._gescheitert and self._gescheitert[0] == bestand and datetime.now(UTC) - self._gescheitert[1] < NACH_FEHLER:
            return
        await self.rechnen_beginnen("Fontify")

    async def rechnen_beginnen(self, von: str) -> Auftrag:
        self._zugang()
        return await self.geruest.auftraege.einreihen(EMBEDDINGS, titel="Embeddings rechnen", von=von)

    async def _rechnen(self, k: Kontext) -> dict[str, object]:
        """Rechnet nur, was fehlt oder sich geändert hat; jeder Stapel ist sofort gesichert."""
        bestand = await self._bestand()
        try:
            while True:
                try:
                    neu = await self._alles(k, self._modell)
                    break
                except _ModellGewechselt:
                    bestand = await self._bestand()
            await self.ablage.stand_setzen(FERTIG, bestand)
            await self._auffrischen()
            return {"schriften": neu[SCHRIFT], "symbole": neu[SYMBOL]}
        except AuftragAbgebrochen:           # gilt für diesen Bestand: Von selbst beginnt Fontify dann nicht noch einmal
            await self.ablage.stand_setzen(ABGEBROCHEN, bestand)
            await self._auffrischen()
            raise
        except (LeitstellenFehler, SemantikFehler) as f:
            self._gescheitert = bestand, datetime.now(UTC)
            raise AuftragFehler(f"Leitstelle: {f.meldung}" if isinstance(f, LeitstellenFehler) else str(f)) from f
        except Exception:
            self._gescheitert = bestand, datetime.now(UTC)
            raise

    async def _alles(self, k: Kontext, modell: str) -> dict[str, int]:
        await k.fortschritt(0, "Sieht nach, was fehlt", phase=SCHRIFT)
        if (await self.ablage.stand()).get("modell") != modell:
            await self.ablage.neues_modell(modell, FRAGE)
            self._raeume.clear()
        neu = {SCHRIFT: await self._raum_rechnen(k, SCHRIFT, await self._schrifttexte(), modell)}
        await k.fortschritt(0, "Sieht nach, was fehlt", phase=SYMBOL)
        neu[SYMBOL] = await self._raum_rechnen(k, SYMBOL, {b: b for b in await self._symbolbegriffe()}, modell)
        return neu

    async def _raum_rechnen(self, k: Kontext, raum: str, texte: dict[str, str], modell: str) -> int:
        da = await self.ablage.pruefwerte(raum)
        if weg := [s for s in da if s not in texte]:
            await self.ablage.entfernen(raum, weg)
        offen = [(s, t, _pruefwert(t)) for s, t in texte.items()]
        offen = [e for e in offen if da.get(e[0]) != e[2]]
        for i in range(0, len(offen), STAPEL):
            await k.pruefen()
            if modell != self._modell:
                raise _ModellGewechselt
            stapel = offen[i:i + STAPEL]
            vektoren = await self._stapel(k, [t for _, t, _ in stapel], modell, i / len(offen), f"{i} von {len(offen)}")
            await self.ablage.setzen(raum, [(s, p, v) for (s, _, p), v in zip(stapel, packen(vektoren), strict=True)])
            fertig = i + len(stapel)
            await k.fortschritt(fertig / len(offen), f"{fertig} von {len(offen)}")
            if i and i // STAPEL % AUFFRISCHEN_NACH == 0:
                await self._auffrischen()
        if offen or weg:
            await self._auffrischen()
        return len(offen)

    async def _stapel(self, k: Kontext, texte: list[str], modell: str, anteil: float, stand: str) -> list[list[float]]:
        async def melden(text: str) -> None:
            await k.fortschritt(anteil, f"{stand}. {text}")

        async def aufruf() -> list[list[float]]:
            return (await self._zugang().einbetten(texte, modell=modell, titel="Embeddings für die Suche")).vektoren

        with als_masse():
            return await _abbrechbar(k, geduldig(aufruf, was="Leitstelle", melden=melden, pruefen=k.pruefen), lambda: melden("Wartet, bis ein Rechner Ruhe hat"))

    async def _schrifttexte(self) -> dict[str, str]:
        """Einordnung und Beschreibung. Der Name fehlt mit Absicht: Er lenkt ab ("Science Gothic" ist keine Science-Fiction-Schrift)."""
        texte = {}
        for nummer, f in list(self.katalog.suche.familien.items()):
            worte = [self.katalog.werk.nach_id[e.kategorie] for e in self.katalog.suche.einordnungen.get(nummer, [])]
            einordnung = ", ".join(w.de for w in worte if w.gruppe not in OHNE_RANG)
            text = f"{einordnung}. {await self.katalog.bestand.beschreibung(nummer)}"[:TEXT_HOECHSTENS].strip(" .")
            if text:
                texte[f.kennung] = text
        return texte

    async def _symbolbegriffe(self) -> dict[str, array]:
        async with self._begriffe_sperre:
            fassung = self.symbole.stand().fassung
            if fassung != self._begriffe_zu:
                ordnung = self.symbole.ordnung
                saetze = {n for n, s in self.symbole.bestand.sets.items() if s.gruppe not in ordnung.ohne_bedeutung}
                self._begriffe = await asyncio.to_thread(sammeln, self.symbole.bestand.datei, saetze, ordnung) if fassung else {}
                self._begriffe_zu = fassung
            return self._begriffe

    # --- Suchen -------------------------------------------------------------------------------------------------------

    async def symbole_suchen(self, a: Symbolanfrage) -> Symbolergebnis:
        """Wörtliche Treffer, danach je nach `bedeutung` Ähnliches."""
        r = await self.symbole.suche.suchen(a)
        if not self._sinnvoll(a.bedeutung, a.q, r.woertlich):
            return r
        if not self._bereit(SYMBOL):
            return r.model_copy(update={"hinweis": NOCH_NICHT}) if a.bedeutung == "ki" else r

        async def suchen() -> Symbolergebnis:
            ki = a.bedeutung == "ki"
            begriffe = await self._bildbegriffe(a.q) if ki else []
            schwelle = self.regeln.schwelle.symbole_ki if ki else self.regeln.schwelle.symbole
            nahe = await self._naechste(SYMBOL, begriffe or [a.q], schwelle, self.regeln.begriffe)
            nummern = await self._symbolbegriffe()
            dazu = Aehnliche([nummern[b] for b in nahe if b in nummern], self.regeln.je_begriff, self.regeln.hoechstens)
            return (await self.symbole.suche.suchen(a, dazu)).model_copy(update={"begriffe": begriffe})
        return await _oder(suchen, r)

    async def schriften_suchen(self, a: Anfrage) -> Ergebnis:
        r = await self.katalog.suche.suchen(a)
        if not self._sinnvoll(a.bedeutung, a.q, r.woertlich) or aus_adresse(a.q) != a.q:
            return r
        if a.bedeutung == "aehnlich" and not self._bereit(SCHRIFT):
            return r                         # das Sprachmodell ordnet Kategorien zu und braucht keine Embeddings

        async def suchen() -> Ergebnis:
            if a.bedeutung == "ki":
                begriffe = await self._kategorien(a.q)
                dazu = self.katalog.suche.nach_kategorien(begriffe, self.regeln.schriften)
            else:
                begriffe, nummern = [], self.katalog.suche.nummern
                nahe = await self._naechste(SCHRIFT, [a.q], self.regeln.schwelle.schriften, self.regeln.schriften)
                dazu = [nummern[s] for s in nahe if s in nummern]
            return (await self.katalog.suche.suchen(a, dazu)).model_copy(update={"begriffe": begriffe})
        return await _oder(suchen, r)

    def _sinnvoll(self, bedeutung: str, eingabe: str, woertlich: int) -> bool:
        if not bedeutung or len(eingabe.strip()) < KUERZESTE_FRAGE or self.leitstelle is None:
            return False
        return bedeutung == "ki" or woertlich < self.regeln.genug

    def _bereit(self, raum: str) -> bool:
        return raum in self._raeume and bool(self._raeume[raum].schluessel)

    async def _naechste(self, raum: str, fragen: Sequence[str], schwelle: float, hoechstens: int) -> list[str]:
        vektoren = await self._fragen(fragen)
        return [s for s, _ in await asyncio.to_thread(self._raeume[raum].naechste, vektoren, schwelle, hoechstens)]

    async def _fragen(self, texte: Iterable[str]) -> list[bytes]:
        fragen = [" ".join(t.split()) for t in texte]
        da = {f: await self.ablage.gemerkt(FRAGE, f) for f in fragen}
        if fehlend := [f for f, v in da.items() if v is None]:
            schreibweisen = [f for frage in fehlend for f in (frage, gross_geschrieben(frage))]
            with halten(MODELL_HALTEN_S):
                antwort = await asyncio.wait_for(self._zugang().einbetten(schreibweisen, modell=self._modell, titel="Suche"), WARTEN_FRAGE_S)
            for f, v in zip(fehlend, packen(paarweise_gemittelt(antwort.vektoren)), strict=True):
                da[f] = v
                await self.ablage.merken(FRAGE, f, v)
        return [v for f in fragen if (v := da[f]) is not None]

    # --- Sprachmodell -------------------------------------------------------------------------------------------------

    async def _bildbegriffe(self, eingabe: str) -> list[str]:
        return [b.lower() for b in await self._deuten("begriffe", self.regeln.anweisung.symbole, eingabe, {"type": "string"})]

    async def _kategorien(self, eingabe: str) -> list[str]:
        werk = self.katalog.werk
        waehlbar = [k for k in werk.kategorie if k.gruppe not in OHNE_RANG]
        liste = "; ".join(f"{g.de}: " + ", ".join(f"{k.id} ({k.de})" for k in waehlbar if k.gruppe == g.id) for g in werk.gruppe if g.id not in OHNE_RANG)
        genannt = await self._deuten("kategorien", self.regeln.anweisung.schriften.format(kategorien=liste), eingabe,
                                     {"type": "string", "enum": [k.id for k in waehlbar]})
        return [k for k in genannt if k in werk.nach_id]

    async def _deuten(self, art: str, anweisung: str, eingabe: str, eintrag: dict[str, object]) -> list[str]:
        """Fragt das Sprachmodell nach einer kurzen Liste. Die Antwort gilt, bis sich Modell oder Anweisung ändern."""
        modell = self.geruest.einstellungen.stand.modell_text
        frage, schluessel = " ".join(eingabe.split()), f"{art}:{_pruefwert(modell + anweisung)}"
        if (wert := await self.ablage.gemerkt(schluessel, frage.casefold())) is not None:
            return json.loads(wert)
        text = await self._fragen_an(modell, anweisung, frage, "Suche verstehen", WARTEN_KI_S, temperature=0, max_tokens=200, response_format=_antwortform(art, eintrag))
        try:
            liste = [" ".join(str(b).split()) for b in json.loads(text)[art]]
        except (ValueError, KeyError, TypeError) as f:
            raise SemantikFehler("Das Sprachmodell hat unverständlich geantwortet.") from f
        ergebnis = list(dict.fromkeys(b for b in liste if b))[:8]
        if ergebnis:
            await self.ablage.merken(schluessel, frage.casefold(), json.dumps(ergebnis, ensure_ascii=False).encode())
        return ergebnis

    async def _fragen_an(self, modell: str, anweisung: str, eingabe: str, titel: str, warten_s: float, **optionen: object) -> str:
        with halten(MODELL_HALTEN_S):
            antwort = await asyncio.wait_for(self._zugang().chat([Nachricht.system(anweisung), Nachricht.nutzer(eingabe)], modell=modell, titel=titel, **optionen), warten_s)
        if antwort.abgebrochen or antwort.ende == "length" or not antwort.text.strip():
            raise SemantikFehler("Das Sprachmodell ist nicht fertig geworden.")
        return antwort.text.strip()

    # --- Beschreibungen übersetzen ------------------------------------------------------------------------------------

    async def beschreibung_deutsch(self, kennung: str) -> str:
        """Die gespeicherte Übersetzung; leer, wenn es noch keine gibt oder sich das Original seitdem geändert hat."""
        original = await self.katalog.bestand.beschreibung(self.katalog.nummer(kennung))
        return await self.katalog.eigenes.uebersetzung(kennung, _pruefwert(original)) if original else ""

    async def uebersetzen(self, kennung: str) -> str:
        """Übersetzt einmal und merkt sich das Ergebnis. Fragen zwei zugleich, rechnet das Modell trotzdem nur einmal."""
        if fertig := await self.beschreibung_deutsch(kennung):
            return fertig
        if (lauf := self._uebersetzungen.get(kennung)) is None:
            lauf = self._uebersetzungen[kennung] = asyncio.create_task(self._uebersetzen(kennung))
            lauf.add_done_callback(lambda _t: self._uebersetzungen.pop(kennung, None))
        try:
            return await asyncio.shield(lauf)
        except LeitstellenFehler as f:
            raise SemantikFehler(f"Leitstelle: {f.meldung}") from f
        except TimeoutError as f:
            raise SemantikFehler("Die Übersetzung dauert zu lange. Versuche es später noch einmal.") from f

    async def _uebersetzen(self, kennung: str) -> str:
        original = await self.katalog.bestand.beschreibung(self.katalog.nummer(kennung))
        if not original:
            raise SemantikFehler("Zu dieser Schrift gibt es keine Beschreibung.")
        text = (await self._fragen_an(self.geruest.einstellungen.stand.modell_text, self.regeln.anweisung.uebersetzen, original,
                                      "Beschreibung übersetzen", WARTEN_TEXT_S, temperature=0.2)).translate(GERADE)
        await self.katalog.eigenes.uebersetzung_merken(kennung, _pruefwert(original), text)
        return text


async def _oder(suchen: Callable[[], Awaitable[T]], sonst: T) -> T:
    """Scheitert die semantische Suche, gelten die wörtlichen Treffer mit einem Hinweis."""
    try:
        return await suchen()
    except (LeitstellenFehler, SemantikFehler, TimeoutError) as f:
        logger.info("Semantische Suche: %s", f or type(f).__name__)
        return sonst.model_copy(update={"hinweis": GERADE_NICHT})  # type: ignore[attr-defined]


async def _abbrechbar(k: Kontext, arbeit: Awaitable[T], dauert: Callable[[], Awaitable[None]]) -> T:
    """Wartet auf die Arbeit und hört trotzdem auf Abbrechen: Ein Stapel wartet in der Leitstelle, bis ein Mac Ruhe hat."""
    aufgabe, sekunden = asyncio.ensure_future(arbeit), 0
    try:
        while not (await asyncio.wait({aufgabe}, timeout=1))[0]:
            await k.pruefen()
            if (sekunden := sekunden + 1) == DAUERT_S:
                await dauert()
        return aufgabe.result()
    finally:
        if not aufgabe.done():
            aufgabe.cancel()
            await asyncio.gather(aufgabe, return_exceptions=True)
