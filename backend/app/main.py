"""Fontify: sammelt Schriften und Symbole. Backend auf dem Gerüst des Appkerns.

    uvicorn app.main:app --port 8767
"""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI

from appkern.app import Geruest
from appkern.mcp import router as mcp_router

from . import api, eigenes_api, mcp_werkzeuge, misch_api, offen, symbol_api, update_api
from .ablauf.eigenschriften import Eigenschriften
from .ablauf.katalogdienst import Katalogdienst
from .ablauf.mischdienst import Mischdienst
from .ablauf.reihe import PLAETZE, nacheinander
from .ablauf.schriftsaetze import Mischungen, Schriftsaetze
from .ablauf.semantikdienst import Semantikdienst
from .ablauf.symboldienst import Symboldienst
from .ablauf.updatedienst import Updatedienst
from .ablauf.werkstattdienst import Werkstatt
from .ausgabe.webschrift import Webschriften
from .einstellungen import AppEinstellungen
from .fassung import FASSUNG, WURZEL

# fontTools meldet Schönheitsfehler fremder Schriften als Warnung; davon hat niemand etwas
logging.getLogger("fontTools").setLevel(logging.ERROR)


def app_bauen(daten: Path, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """`transport` nur für Tests (Kellerwolke und Leitstelle nachgestellt)."""
    geruest = Geruest(name="Fontify", kennung="fontify", rolle="sammelt Schriften und Symbole", symbol="fa-font", symbolbild="/favicon.svg", farbe="#17443a",
                      fassung=FASSUNG, daten=daten, einstellungen=AppEinstellungen, oberflaeche=WURZEL / "frontend" / "dist",
                      leitstelle_wahlweise=True, gleichzeitig=PLAETZE, transport=transport)
    dienst = Katalogdienst(geruest, transport)
    eigenschriften = Eigenschriften(geruest, dienst, transport)
    symbole = Symboldienst(geruest, transport)
    schriftsaetze = Schriftsaetze(geruest.db)
    werkstatt = Werkstatt(schriftsaetze, symbole)
    mischungen = Mischungen(geruest.db)
    mischer = Mischdienst(geruest, dienst, mischungen)
    webschriften = Webschriften(daten / "zwischenspeicher", lambda: geruest.einstellungen.stand.zwischenspeicher_mb)
    updates = Updatedienst(geruest, dienst, symbole, mischungen, lambda datei: webschriften.vorschau(datei, ""), transport)
    semantik = Semantikdienst(geruest, dienst, symbole)
    for art in (*nacheinander([*dienst.arten(), *eigenschriften.arten(), *symbole.arten(), *mischer.arten(), *updates.arten()]), *semantik.arten()):
        geruest.auftraege.anmelden(art)
    geruest.begleiter_anmelden(dienst)
    geruest.begleiter_anmelden(symbole)
    geruest.begleiter_anmelden(updates)
    geruest.begleiter_anmelden(semantik)
    app = geruest.fastapi()
    grundablauf = app.router.lifespan_context

    @asynccontextmanager
    async def ablauf(a: FastAPI) -> AsyncIterator[None]:
        async with grundablauf(a):
            await schriftsaetze.einrichten()
            await dienst.bei_bedarf_einlesen()   # erst jetzt nehmen die Aufträge an
            yield

    app.router.lifespan_context = ablauf
    app.state.geruest, app.state.dienst, app.state.updates = geruest, dienst, updates
    app.state.semantik = semantik
    app.include_router(api.router(geruest, dienst, semantik))
    app.include_router(eigenes_api.router(geruest, dienst, eigenschriften, webschriften))
    app.include_router(symbol_api.router(geruest, symbole, werkstatt, semantik))
    app.include_router(misch_api.router(geruest, mischer))
    app.include_router(update_api.router(geruest, updates))
    app.include_router(mcp_router(geruest, mcp_werkzeuge.werkzeuge(dienst, symbole, semantik, lambda: geruest.einstellungen.stand.adresse.rstrip("/")),
                                  hinweis=mcp_werkzeuge.HINWEIS, zusammenfassung="MCP-Werkzeuge für KI: Schriften, Symbole, Favoriten, Themen"))
    app.include_router(offen.router(dienst, webschriften, updates))
    app.include_router(offen.symbolrouter(symbole, werkstatt))
    geruest.oberflaeche_ausliefern(app)
    return app


def daten_ordner() -> Path:
    """Wo die App ihre Daten hält: `FONTIFY_DATEN` (im Container /app/daten), sonst daten/ im Repo."""
    return Path(os.environ.get("FONTIFY_DATEN") or WURZEL / "daten")


app = app_bauen(daten_ordner())
