"""Schriften aus einem GitHub-Projekt: was die neueste Version anbietet und der Download davon. Ohne Zugangsdaten."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
from pydantic import BaseModel

from app.modell.lizenz import aus_spdx

from .dateien import FORMATE, LieferungFehler

API = "https://api.github.com/repos"
PROJEKT = re.compile(r"^(?:https?://)?(?:www\.)?(?:github\.com/)?([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/?#].*)?$")
FRIST = httpx.Timeout(30, read=120)
STUECK = 1 << 20
HOECHSTENS = 1_500_000_000
QUELLARCHIV = "Projektarchiv"
UNPASSEND = re.compile(r"ttc|webfont|woff|eot|source|specimen|docs?\b|patch|nerd", re.I)
BEVORZUGT = re.compile(r"ttf|static|desktop|fonts?", re.I)


class Angebotsdatei(BaseModel):
    name: str
    groesse: int = 0                         # 0: nicht bekannt
    adresse: str


class Angebot(BaseModel):
    """Was ein Projekt zum Herunterladen anbietet, das Passendste zuerst."""
    projekt: str
    name: str
    version: str
    lizenz: str = ""                         # Schlüssel aus lizenzen.toml, leer: keine bekannte
    dateien: list[Angebotsdatei]


def projekt(adresse: str) -> str:
    if not (m := PROJEKT.match(adresse.strip())):
        raise LieferungFehler("Das ist keine Adresse eines GitHub-Projekts. Sie sieht so aus: github.com/name/projekt")
    return f"{m[1]}/{m[2]}"


async def _json(c: httpx.AsyncClient, weg: str) -> dict | None:
    r = await c.get(f"{API}/{weg}", headers={"Accept": "application/vnd.github+json"})
    if r.status_code == 404:
        return None
    if r.status_code in (403, 429):
        raise LieferungFehler("GitHub nimmt gerade keine Anfragen mehr an. In einer Stunde geht es wieder.")
    return r.raise_for_status().json()


async def ansehen(adresse: str, transport: httpx.AsyncBaseTransport | None = None) -> Angebot:
    name = projekt(adresse)
    try:
        async with httpx.AsyncClient(timeout=FRIST, transport=transport, follow_redirects=True) as c:
            angaben = await _json(c, name)
            if angaben is None:
                raise LieferungFehler(f"Das Projekt {name} gibt es auf GitHub nicht.")
            name = angaben["full_name"]
            version = await _json(c, f"{name}/releases/latest") or {}
    except (httpx.HTTPError, ValueError, KeyError) as f:
        raise LieferungFehler("GitHub antwortet nicht. Später noch einmal versuchen.") from f
    dateien = [Angebotsdatei(name=a["name"], groesse=a["size"], adresse=a["browser_download_url"]) for a in version.get("assets", [])
               if Path(a["name"]).suffix.lower() in {".zip", *FORMATE} and a["size"] <= HOECHSTENS]
    dateien.sort(key=lambda d: _passt(d, name))
    marke = version.get("tag_name") or angaben["default_branch"]
    dateien.append(Angebotsdatei(name=QUELLARCHIV, adresse=f"{API}/{name}/zipball/{marke}"))
    return Angebot(projekt=name, name=angaben["name"], version=version.get("tag_name", ""),
                   lizenz=aus_spdx((angaben.get("license") or {}).get("spdx_id") or "") or "", dateien=dateien)


def _passt(d: Angebotsdatei, projektname: str) -> tuple[bool, bool, bool, int]:
    """Erst Archive, die nach dem Projekt heißen, dann nach ihrem Inhalt; Sonderformate ans Ende."""
    rein = re.sub(r"[^a-z0-9]", "", d.name.casefold())
    eigen = rein.startswith(re.sub(r"[^a-z0-9]", "", projektname.split("/")[1].casefold()))
    return (bool(UNPASSEND.search(d.name)), not d.name.lower().endswith(".zip"), not (eigen or BEVORZUGT.search(d.name)), len(d.name))


async def laden(datei: Angebotsdatei, ziel: Path, melden: Callable[[int, int], Awaitable[None]],
                transport: httpx.AsyncBaseTransport | None = None) -> None:
    try:
        async with httpx.AsyncClient(timeout=FRIST, transport=transport, follow_redirects=True) as c, c.stream("GET", datei.adresse) as antwort:
            antwort.raise_for_status()
            fertig = 0
            with ziel.open("wb") as d:
                async for stueck in antwort.aiter_bytes(STUECK):
                    d.write(stueck)
                    fertig += len(stueck)
                    if fertig > HOECHSTENS:
                        raise LieferungFehler(f"{datei.name} ist größer als {HOECHSTENS // 10**9} GB.")
                    await melden(fertig, datei.groesse)
    except httpx.HTTPError as f:
        raise LieferungFehler(f"{datei.name} ließ sich nicht laden. Bitte noch einmal versuchen.") from f
