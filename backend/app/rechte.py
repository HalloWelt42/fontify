"""Was andere Apps und KI-Helfer dürfen: lesen, Favoriten merken und Themen pflegen. Löschen, Hochladen, Bauen und Updates bleiben
dem Menschen in der Oberfläche."""

from __future__ import annotations

import re

from fastapi import Depends, HTTPException, Request

from appkern.anmeldung.api import angemeldet
from appkern.app import Geruest

FUER_APPS = (("PUT", re.compile(r"/api/v1/schriften/[^/]+/[^/]+/favorit")), ("DELETE", re.compile(r"/api/v1/schriften/[^/]+/[^/]+/favorit")),
             ("POST", re.compile(r"/api/v1/themen")), ("PATCH", re.compile(r"/api/v1/themen/[^/]+")))


def zugang(geruest: Geruest):
    """Ersetzt `geruest.pflicht` an allen geschützten Wegen von Fontify."""
    pruefen = angemeldet(geruest.anmeldung)

    async def erlaubt(request: Request) -> None:
        konto = await pruefen(request)
        if konto.mensch and not konto.im_auftrag:
            return
        if request.method not in ("GET", "HEAD") and not any(request.method == m and w.fullmatch(request.url.path) for m, w in FUER_APPS):
            raise HTTPException(403, "Das geht nur in der Oberfläche von Fontify, nicht über eine andere App.")
    return Depends(erlaubt)
