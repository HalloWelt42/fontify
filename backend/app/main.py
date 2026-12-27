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

from . import api, offen
from .ablauf.katalogdienst import Katalogdienst
from .ausgabe.webschrift import Webschriften
from .einstellungen import AppEinstellungen
from .fassung import FASSUNG, WURZEL

# fontTools meldet Schönheitsfehler fremder Schriften als Warnung; davon hat niemand etwas
logging.getLogger("fontTools").setLevel(logging.ERROR)


def app_bauen(daten: Path, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """`transport` nur für Tests (Kellerwolke und Leitstelle nachgestellt)."""
    geruest = Geruest(name="Fontify", kennung="fontify", rolle="sammelt Schriften und Symbole", symbol="fa-font", farbe="#2f7df6",
                      fassung=FASSUNG, daten=daten, einstellungen=AppEinstellungen, oberflaeche=WURZEL / "frontend" / "dist",
                      leitstelle_wahlweise=True, transport=transport)
    dienst = Katalogdienst(geruest, transport)
    for art in dienst.arten():
        geruest.auftraege.anmelden(art)
    geruest.begleiter_anmelden(dienst)
    app = geruest.fastapi()
    grundablauf = app.router.lifespan_context

    @asynccontextmanager
    async def ablauf(a: FastAPI) -> AsyncIterator[None]:
        async with grundablauf(a):
            await dienst.bei_bedarf_einlesen()   # erst jetzt nehmen die Aufträge an
            yield

    app.router.lifespan_context = ablauf
    app.state.geruest, app.state.dienst = geruest, dienst
    webschriften = Webschriften(daten / "zwischenspeicher", lambda: geruest.einstellungen.stand.zwischenspeicher_mb)
    app.include_router(api.router(geruest, dienst))
    app.include_router(offen.router(dienst, webschriften))
    geruest.oberflaeche_ausliefern(app)
    return app


def daten_ordner() -> Path:
    """Wo die App ihre Daten hält: `FONTIFY_DATEN` (im Container /app/daten), sonst daten/ im Repo."""
    return Path(os.environ.get("FONTIFY_DATEN") or WURZEL / "daten")


app = app_bauen(daten_ordner())
