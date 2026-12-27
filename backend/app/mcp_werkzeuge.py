"""MCP-Werkzeuge für KI: Schriften und Symbole finden und einbinden, Favoriten merken, Themen pflegen. Löschen, Hochladen, Bauen
und Updates gibt es hier nicht. Den Protokollteil bringt der Appkern mit (appkern.mcp)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from appkern.mcp import Werkzeug

from app.ablauf.eigenes import ThemaUnbekannt
from app.ablauf.katalogdienst import Katalogdienst, SchriftUnbekannt
from app.ablauf.semantikdienst import Semantikdienst
from app.ablauf.symboldienst import Symboldienst, SymbolUnbekannt
from app.ausgabe import css
from app.katalog.suche import Anfrage, Sortierung, UnbekannterFilter
from app.modell.lizenz import lizenzen
from app.modell.schrift import Familie, Rolle, Thema
from app.modell.symbol import Stil
from app.symbole.suche import Symbolanfrage

HINWEIS = ("Fontify liefert Schriften und Symbole für das eigene Netz. Für Schriften erst schriften_suchen (freie Worte auf Deutsch oder "
           "Englisch, etwa 'ruhige Serifenschrift für Bücher'), dann schrift mit der Kennung: dort steht die CSS-Zeile zum Einbinden. "
           "Für Symbole symbole_suchen, dann symbol. Lizenz beachten; keine Schrift aus fremden Netzen einbinden, wenn es sie hier gibt.")
ZEILEN = 50


class Schriftsuche(BaseModel):
    suche: str = Field("", max_length=300, description="Name, Stil, Stimmung, Einsatz, Sprache oder Gestalter, auch gemischt")
    kategorien: list[str] = Field([], max_length=20, description="Kennungen aus schrift_kategorien; innerhalb einer Gruppe genügt eine, zwischen Gruppen gelten alle")
    sprache: str = Field("", max_length=20, description="Kürzel, das die Schrift schreiben können muss, etwa de oder tr")
    zeichen: str = Field("", max_length=100, description="Zeichen, die enthalten sein müssen, etwa ẞ")
    variabel: bool | None = Field(None, description="true: nur mit stufenlos verstellbaren Achsen")
    nur_favoriten: bool = False
    sortierung: Sortierung = "passend"
    ab: int = Field(0, ge=0, description="zum Weiterblättern")
    anzahl: int = Field(15, ge=1, le=ZEILEN)


class Schriftwahl(BaseModel):
    schrift: str = Field(min_length=1, max_length=120, description="Kennung aus schriften_suchen (etwa ofl/caveat) oder der genaue Name")


class Merken(Schriftwahl):
    merken: bool = Field(True, description="false nimmt sie aus den Favoriten")


class Leer(BaseModel):
    pass


class ThemaNeu(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"\S")
    rollen: list[Rolle] = Field(max_length=12, description="je Rolle name (etwa Überschrift), familie (Kennung der Schrift) und staerke")


class ThemaAenderung(BaseModel):
    thema: str = Field(max_length=60, description="Kennung aus themen")
    name: str | None = Field(None, min_length=1, max_length=60, pattern=r"\S")
    rollen: list[Rolle] | None = Field(None, max_length=12, description="ersetzt alle Rollen des Themas; weglassen, um sie zu behalten")


class Symbolsuche(BaseModel):
    suche: str = Field(min_length=1, max_length=100, description="Wort oder Sinn auf Deutsch oder Englisch, etwa Haus oder Geld sparen")
    sets: list[str] = Field([], max_length=20, description="nur in diesen Sets, etwa lucide")
    stil: list[Stil] = Field([], description="linie, flaeche oder bunt")
    anzahl: int = Field(30, ge=1, le=100)


class Symbolwahl(BaseModel):
    symbol: str = Field(pattern=r"^[^:/\s]+[:/][^:/\s]+$", description="Set und Name aus symbole_suchen, etwa lucide:house")


def werkzeuge(dienst: Katalogdienst, symbole: Symboldienst, semantik: Semantikdienst, adresse: Callable[[], str]) -> list[Werkzeug]:
    alle_lizenzen = lizenzen()

    def lizenzname(kennung: str) -> str:
        return alle_lizenzen[kennung].name if kennung in alle_lizenzen else kennung

    def finden(wunsch: str) -> Familie:
        if wunsch in dienst.suche.nummern:
            return dienst.familie(wunsch)
        if f := dienst.nach_name(wunsch):
            return f
        raise SchriftUnbekannt(f"Die Schrift {wunsch} gibt es hier nicht. schriften_suchen nennt die Kennungen.")

    def kategorienamen(nummern: list[str]) -> str:
        return ", ".join(dienst.werk.nach_id[k].de for k in nummern if k in dienst.werk.nach_id)

    async def schriften_suchen(e: Schriftsuche) -> str:
        r = await semantik.schriften_suchen(Anfrage(q=e.suche, bedeutung="aehnlich", kategorie=e.kategorien, sprache=[e.sprache] if e.sprache else [], zeichen=e.zeichen, variabel=e.variabel,
                                              meine="favorit" if e.nur_favoriten else "", sortierung=e.sortierung, ab=e.ab, anzahl=e.anzahl))
        zeilen = [f"{t.name} [{t.kennung}] {kategorienamen([k.kategorie for k in t.kategorien[:6]])}; {lizenzname(t.lizenz)}"
                  + ("; variabel" if t.variabel else f"; Schnitte: {t.schnitte}") + ("; mit Kursiv" if t.kursiv else "") + ("; Favorit" if t.favorit else "") for t in r.treffer]
        if not zeilen:
            return "Keine Schrift gefunden." + (f" Meintest du: {', '.join(r.vorschlaege)}?" if r.vorschlaege else "")
        return f"{r.gesamt} Schriften, gezeigt ab {e.ab + 1}:\n" + "\n".join(zeilen)

    async def kategorien(_e: Leer) -> str:
        return "\n".join(f"{g.de}: " + ", ".join(f"{k.id} ({k.de})" for k in dienst.werk.kategorie if k.gruppe == g.id) for g in dienst.werk.gruppe)

    async def schrift(e: Schriftwahl) -> str:
        f = finden(e.schrift)
        n, lizenz = dienst.nummer(f.kennung), alle_lizenzen[f.lizenz]
        sprachen = sorted(await dienst.bestand.sprachen_von(n), key=lambda s: -s.sprecher)
        schnitte = sorted({(s.stil == "italic", s.staerke) for s in f.schnitte})
        zeilen = [
            f"{f.name} [{f.kennung}] von {f.gestalter or 'unbekannt'}",
            f"Einordnung: {kategorienamen([k.kategorie for k in dienst.suche.einordnungen.get(n, [])])}",
            "Schnitte: " + ", ".join(f"{st}{' kursiv' if k else ''}" for k, st in schnitte),
            "Achsen: " + (", ".join(f"{a.name} {a.von:g} bis {a.bis:g}" for a in f.achsen) or "keine"),
            f"Sprachen: {len(sprachen)}, darunter " + ", ".join(s.name_de for s in sprachen[:12]),
            f"Lizenz: {lizenz.name} {lizenz.adresse}".rstrip() + ("" if lizenz.kommerziell else " (nicht für kommerzielle Nutzung)"),
            f"Einbinden: <link rel=\"stylesheet\" href=\"{adresse()}/css/{f.kennung}.css\">",
            f"Benutzen: font-family: \"{f.name}\";"]
        if text := await semantik.beschreibung_deutsch(f.kennung) or await dienst.bestand.beschreibung(n):
            zeilen.append("Beschreibung: " + text[:800])
        return "\n".join(zeilen)

    async def merken(e: Merken) -> str:
        f = finden(e.schrift)
        await dienst.merken(f.kennung, e.merken)
        return f"{f.name} ist jetzt {'ein' if e.merken else 'kein'} Favorit."

    def thementext(t: Thema) -> str:
        rollen = [f"  {r.name}: {f.name} [{f.kennung}], Stärke {r.staerke}, im CSS var(--schrift-{css.kennwort(r.name)})" for r, f in dienst.besetzung(t)]
        return "\n".join([f"{t.name} [{t.id}]", *(rollen or ["  noch ohne Schriften"]), f"  Einbinden: <link rel=\"stylesheet\" href=\"{adresse()}/thema/{t.id}.css\">"])

    async def themen(_e: Leer) -> str:
        return "\n".join([thementext(t) for t in await dienst.eigenes.themen()]) or "Es gibt noch keine Themen."

    def rollen_pruefen(rollen: list[Rolle]) -> list[Rolle]:
        return [r.model_copy(update={"familie": finden(r.familie).kennung}) for r in rollen]

    async def thema_anlegen(e: ThemaNeu) -> str:
        return "Angelegt:\n" + thementext(await dienst.eigenes.thema_anlegen(e.name.strip(), rollen_pruefen(e.rollen)))

    async def thema_aendern(e: ThemaAenderung) -> str:
        return "Geändert:\n" + thementext(await dienst.eigenes.thema_aendern(
            e.thema, e.name.strip() if e.name else None, None if e.rollen is None else rollen_pruefen(e.rollen)))

    async def symbole_suchen(e: Symbolsuche) -> str:
        r = await semantik.symbole_suchen(Symbolanfrage(q=e.suche, bedeutung="aehnlich", satz=e.sets, stil=e.stil, anzahl=e.anzahl))
        if not r.treffer:
            return "Kein Symbol gefunden."
        return f"{r.gesamt} Symbole, die ersten {len(r.treffer)}:\n" + "\n".join(
            f"{s.satz}:{s.name} ({symbole.satz(s.satz).name}, {lizenzname(symbole.satz(s.satz).lizenz)})" for s in r.treffer)

    async def symbol(e: Symbolwahl) -> str:
        satz, name = e.symbol.replace(":", "/").split("/")
        s, angaben = await symbole.symbol(satz, name), symbole.satz(satz)
        return (f"{satz}:{name} aus {angaben.name} von {angaben.urheber or 'unbekannt'}, Lizenz {lizenzname(angaben.lizenz)}\n"
                f"Adresse: {adresse()}/symbol/{satz}/{name}.svg (Farbe mit ?farbe=17443a, Größe mit &groesse=48)\n{s.svg}")

    def w(name: str, beschreibung: str, eingabe: type[BaseModel], arbeit: Callable[[Any], Awaitable[str]]) -> Werkzeug:
        return Werkzeug(name, beschreibung, eingabe, _verstaendlich(arbeit))

    return [
        w("schriften_suchen", "Findet Schriften nach Name, Stil, Stimmung, Einsatz oder Sprache. Liefert Kennungen für die anderen Werkzeuge.", Schriftsuche, schriften_suchen),
        w("schrift_kategorien", "Alle Kategorien mit Kennung, zum gezielten Filtern in schriften_suchen.", Leer, kategorien),
        w("schrift", "Einzelheiten einer Schrift: Schnitte, Achsen, Sprachen, Lizenz und die CSS-Zeile zum Einbinden.", Schriftwahl, schrift),
        w("schrift_merken", "Nimmt eine Schrift in die Favoriten auf oder heraus.", Merken, merken),
        w("themen", "Alle Themen des Nutzers: benannte Zusammenstellungen von Schriften mit ihren Rollen und dem CSS dazu.", Leer, themen),
        w("thema_anlegen", "Legt ein Thema an, etwa mit Überschrift und Fließtext.", ThemaNeu, thema_anlegen),
        w("thema_aendern", "Benennt ein Thema um oder ersetzt seine Rollen.", ThemaAenderung, thema_aendern),
        w("symbole_suchen", "Findet Symbole über alle Sets.", Symbolsuche, symbole_suchen),
        w("symbol", "Ein Symbol als SVG samt Urheber, Lizenz und Adresse.", Symbolwahl, symbol)]


def _verstaendlich(arbeit: Callable[[Any], Awaitable[str]]) -> Callable[[Any], Awaitable[str]]:
    """Was es nicht gibt, ist eine Antwort, mit der die KI weiterkommt, kein Absturz."""
    async def antwort(e: Any) -> str:
        try:
            return await arbeit(e)
        except (SchriftUnbekannt, ThemaUnbekannt, SymbolUnbekannt, UnbekannterFilter, ValidationError) as f:
            return f"Nicht gefunden: {f}"
    return antwort
