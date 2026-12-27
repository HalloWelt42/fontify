"""Die offene Auslieferung im eigenen Netz: Schriften, Symbole, eigene Icon-Fonts, CSS und Lizenztexte, ohne Anmeldung,
nur lesend.

Jede Seite darf diese Adressen einbinden, deshalb erlauben sie fremde Herkunft."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel

from app.ablauf.katalogdienst import Katalogdienst, SchriftUnbekannt
from app.ablauf.schriftsaetze import SatzFehler, SatzUnbekannt
from app.ablauf.symboldienst import Symboldienst, SymbolUnbekannt
from app.ablauf.updatedienst import Updatedienst
from app.ablauf.werkstattdienst import Werkstatt
from app.ablauf.eigenes import ThemaUnbekannt
from app.ausgabe import anfrage, css, webschrift
from app.ausgabe.pakete import LIZENZDATEIEN
from app.beschaffung.neuerungen import NeuerungFehler
from app.modell.lizenz import lizenzen
from app.modell.schrift import Familie

FREMDE_HERKUNFT = {"Access-Control-Allow-Origin": "*"}
FUER_IMMER = {**FREMDE_HERKUNFT, "Cache-Control": "public, max-age=31536000, immutable"}
NACHFRAGEN = {**FREMDE_HERKUNFT, "Cache-Control": "no-cache"}
TEXT_HOECHSTENS = 300
Anzeige = Literal["auto", "block", "swap", "fallback", "optional"]
WOFF2 = "font/woff2"
NUR_BILD = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}   # ein SVG darf nie etwas ausführen
DATEITYPEN = {".ttf": "font/ttf", ".otf": "font/otf"}


class Adressen(BaseModel):
    css: str
    vorschau: str
    lizenztext: str
    dateien: dict[str, str]


def adressen(familie: Familie) -> Adressen:
    k = familie.kennung
    return Adressen(css=f"/css/{k}.css", vorschau=f"/vorschau/{k}.woff2", lizenztext=f"/lizenz/{k}",
                    dateien={s.datei: f"/datei/{k}/{quote(s.datei)}" for s in familie.schnitte})


def router(dienst: Katalogdienst, webschriften: webschrift.Webschriften, updates: Updatedienst) -> APIRouter:
    r = APIRouter(tags=["Auslieferung"])
    alle_lizenzen = lizenzen()

    def familie(quelle: str, ordner: str) -> Familie:
        try:
            return dienst.familie(f"{quelle}/{ordner}")
        except SchriftUnbekannt as f:
            raise HTTPException(404, str(f)) from f

    def datei(quelle: str, ordner: str, name: str) -> Path:
        try:
            weg = dienst.datei(f"{quelle}/{ordner}", name)
        except SchriftUnbekannt as f:
            raise HTTPException(404, str(f)) from f
        if not weg.is_file():
            raise HTTPException(503, "Die Schriftensammlung ist gerade nicht erreichbar.")
        return weg

    @r.get("/datei/{quelle}/{ordner}/{name}")
    async def original(quelle: str, ordner: str, name: str) -> FileResponse:
        """Die unveränderte Originaldatei."""
        weg = datei(quelle, ordner, name)
        return FileResponse(weg, media_type=DATEITYPEN[weg.suffix.lower()], headers=NACHFRAGEN)

    @r.get("/css/{quelle}/{ordner}.css")
    async def einbinden(quelle: str, ordner: str) -> Response:
        """Alle Schnitte einer Familie als CSS; der Browser lädt davon nur, was die Seite braucht."""
        f = familie(quelle, ordner)
        return _css(await regeln(f, alles(f)))

    def alles(f: Familie) -> list[anfrage.Ausgabe]:
        """Alle Schnitte; von zweien mit gleicher Richtung und Stärke der erste, das ist das echte Kursiv."""
        je = {}
        for s in f.schnitte:
            je.setdefault((s.stil, s.staerke), anfrage.Ausgabe(s, css.staerke_von(f, s)))
        return list(je.values())

    async def regeln(f: Familie, ausgaben: list[anfrage.Ausgabe], anzeige: str = "swap") -> str:
        wege = [(a, datei(*f.kennung.split("/"), a.schnitt.datei)) for a in ausgaben]

        def schreiben() -> str:
            teile = [css.regel(f, a.schnitt, t, f"/web/{f.kennung}/{quote(a.schnitt.datei)}/{webschrift.abdruck(weg)}/{t.name}.woff2", a.staerke)
                     for a, weg in wege for t in webschrift.teile(weg)]
            return css.kopf(f, alle_lizenzen[f.lizenz].name) + "".join(teile).replace("font-display: swap", f"font-display: {anzeige}")
        return await asyncio.to_thread(schreiben)

    def _css(text: str) -> Response:
        return Response(text, media_type="text/css", headers=NACHFRAGEN)

    async def gewuenscht(wuensche: list[anfrage.Wunsch], anzeige: str) -> Response:
        familien = [(w, dienst.nach_name(w.name)) for w in wuensche]
        if fehlend := [w.name for w, f in familien if f is None]:
            raise HTTPException(400, f"Diese Schrift gibt es hier nicht: {', '.join(fehlend)}")
        return _css("".join([await regeln(f, anfrage.aufloesen(f, w.stellen), anzeige) for w, f in familien if f]))

    @r.get("/css2")
    async def css2(family: Annotated[list[str], Query(min_length=1, max_length=50)], display: Anzeige = "swap") -> Response:
        """Die verbreitete Schreibweise: `/css2?family=Caveat:wght@400..700&family=Lora:ital,wght@0,400;1,700`. In einer
        bestehenden Seite genügt es, den Rechnernamen zu tauschen."""
        try:
            return await gewuenscht([anfrage.neu(f) for f in family], display)
        except anfrage.AnfrageFehler as f:
            raise HTTPException(400, str(f)) from f

    @r.get("/css")
    async def css1(family: Annotated[str, Query(max_length=2000)], display: Anzeige = "swap") -> Response:
        """Die ältere Schreibweise: `/css?family=Lora:400,700i|Caveat`."""
        try:
            return await gewuenscht(anfrage.alt(family), display)
        except anfrage.AnfrageFehler as f:
            raise HTTPException(400, str(f)) from f

    @r.get("/thema/{thema}.css")
    async def thema_css(thema: str) -> Response:
        """Alle Schriften eines Themas, dazu je Rolle die Marken `--schrift-...` und `--staerke-...`."""
        try:
            besetzung = dienst.besetzung(await dienst.eigenes.thema(thema))
        except ThemaUnbekannt as f:
            raise HTTPException(404, str(f)) from f
        familien = {f.kennung: f for _, f in besetzung}.values()
        return _css("".join([await regeln(f, alles(f)) for f in familien]) + css.rollen(besetzung))

    @r.get("/web/{quelle}/{ordner}/{name}/{abdruck}/{teil}.woff2")
    async def web(quelle: str, ordner: str, name: str, abdruck: str, teil: str) -> FileResponse:
        """Ein Stück als Web-Schrift. Mit einem alten Abdruck kommt die heutige Datei, aber nicht für immer."""
        weg = datei(quelle, ordner, name)
        fertig = await webschriften.teil(weg, teil)
        if fertig is None:
            raise HTTPException(404, f"Das Stück {teil} gibt es nicht.")
        return FileResponse(fertig, media_type=WOFF2, headers=FUER_IMMER if abdruck == webschrift.abdruck(weg) else NACHFRAGEN)

    @r.get("/vorschau/{quelle}/{ordner}.woff2")
    async def vorschau(quelle: str, ordner: str, text: str = Query("", max_length=TEXT_HOECHSTENS),
                       staerke: int = Query(400, ge=1, le=1000), kursiv: bool = False) -> FileResponse:
        """Kleine Schrift für eine Probezeile: Grundzeichen und die Zeichen von `text`, Achsen bleiben verstellbar. Ohne
        verstellbare Stärke kommt der Schnitt, der `staerke` und `kursiv` am nächsten ist."""
        schnitt = familie(quelle, ordner).schnitt_zu(staerke, kursiv)
        fertig = await webschriften.vorschau(datei(quelle, ordner, schnitt.datei), text)
        return FileResponse(fertig, media_type=WOFF2, headers=NACHFRAGEN)

    @r.get("/neuerung/{quelle}/{ordner}.woff2")
    async def neuerung(quelle: str, ordner: str, text: str = Query("", max_length=TEXT_HOECHSTENS), staerke: int = Query(400, ge=1, le=1000),
                       kursiv: bool = False) -> FileResponse:
        """Wie `/vorschau`, aber aus der neuen Fassung, die ein Update bringen würde."""
        try:
            weg = await updates.neue_datei(f"{quelle}/{ordner}", staerke, kursiv)
        except (SchriftUnbekannt, NeuerungFehler) as f:
            raise HTTPException(404, str(f)) from f
        return FileResponse(await webschriften.vorschau(weg, text), media_type=WOFF2, headers=NACHFRAGEN)

    @r.get("/lizenz/{quelle}/{ordner}")
    async def lizenztext(quelle: str, ordner: str) -> Response:
        """Der Originaltext der Lizenz, wie er bei der Schrift liegt."""
        f = familie(quelle, ordner)
        weg = datei(quelle, ordner, f.grundschnitt.datei).parent
        for name in LIZENZDATEIEN:
            if (weg / name).is_file():
                return FileResponse(weg / name, media_type="text/plain; charset=utf-8", headers=NACHFRAGEN)
        lizenz = alle_lizenzen[f.lizenz]
        if text := lizenz.volltext():
            return PlainTextResponse(text, headers=NACHFRAGEN)
        raise HTTPException(404, f"Bei {f.name} liegt kein Lizenztext. Es gilt {lizenz.name}. {lizenz.adresse}".strip())

    return r


def symbolrouter(symbole: Symboldienst, werkstatt: Werkstatt) -> APIRouter:
    r = APIRouter(tags=["Auslieferung"])

    @r.get("/symbol/{satz}/{name}.svg")
    async def symbol(satz: str, name: str, farbe: str = Query("", pattern=r"^([0-9a-fA-F]{6})?$"),
                     groesse: int = Query(0, ge=0, le=4096)) -> Response:
        """Ein Symbol als SVG. `farbe` (sechs Stellen, ohne #) färbt einfarbige Symbole, `groesse` setzt die Kantenlänge."""
        try:
            svg = (await symbole.symbol(satz, name)).svg
        except SymbolUnbekannt as f:
            raise HTTPException(404, str(f)) from f
        zusatz = (f' color="#{farbe}"' if farbe else "") + (f' width="{groesse}" height="{groesse}"' if groesse else "")
        return Response(svg.replace("<svg", "<svg" + zusatz, 1), media_type="image/svg+xml", headers={**NACHFRAGEN, **NUR_BILD})

    @r.get("/iconfont/{satz}/{name}.css")
    async def iconfont_css(satz: str, name: str) -> Response:
        """Das CSS eines eigenen Schriftsatzes; ändert er sich, bekommen eingebundene Seiten beim nächsten Laden den neuen Stand."""
        try:
            return Response(await werkstatt.css(satz), media_type="text/css", headers=NACHFRAGEN)
        except (SatzUnbekannt, SatzFehler) as f:
            raise HTTPException(404, str(f)) from f

    @r.get("/iconfont/{satz}/{abdruck}/{name}.woff2")
    async def iconfont(satz: str, abdruck: str, name: str) -> Response:
        try:
            heute, schrift = await werkstatt.webschrift(satz)
        except (SatzUnbekannt, SatzFehler) as f:
            raise HTTPException(404, str(f)) from f
        return Response(schrift, media_type=WOFF2, headers=FUER_IMMER if abdruck == heute else NACHFRAGEN)

    @r.get("/lizenztext/{lizenz}")
    async def lizenztext(lizenz: str) -> PlainTextResponse:
        """Der Originaltext einer Lizenz."""
        text = lizenzen()[lizenz].volltext() if lizenz in lizenzen() else ""
        if not text:
            raise HTTPException(404, "Zu dieser Lizenz liegt kein Text bei.")
        return PlainTextResponse(text, headers=NACHFRAGEN)

    return r
