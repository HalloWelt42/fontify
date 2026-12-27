"""Das Symbolpaket: nachsehen, holen, auspacken. Es ist ein öffentliches Paket mit allen Sets, jedes mit Lizenz und Urheber."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import tarfile
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from app.modell.lizenz import aus_spdx
from app.modell.symbol import Stil, Symbolset

from .ordnung import ANDERE, ARCHIV, Ordnung

VERZEICHNIS = "https://registry.npmjs.org/@iconify/json/latest"
FRIST = httpx.Timeout(30, read=120)
STUECK = 1 << 20
NACHTRAG = Path(__file__).with_name("nachtrag.json")
# Was in einem Bild nichts zu suchen hat: Skripte, eingebettete Seiten, Ereignisse, Verweise nach draußen
GEFAEHRLICH = re.compile(r"<\s*(script|foreignobject|iframe|a)\b|\son[a-z]+\s*=|javascript:|href\s*=\s*[\"'](?!#|data:image/)", re.I)


class PaketFehler(RuntimeError):
    pass


class Paketfassung(BaseModel):
    fassung: str
    adresse: str
    pruefsumme: str                          # sha512, wie das Verzeichnis sie nennt


@dataclass
class Rohsymbol:
    name: str
    koerper: str                             # Inhalt des svg-Elements
    kasten: tuple[float, float, float, float]
    worte: str


@dataclass
class Rohset:
    satz: Symbolset
    symbole: list[Rohsymbol] = field(default_factory=list)
    abgelehnt: int = 0


async def nachsehen(transport: httpx.AsyncBaseTransport | None = None) -> Paketfassung:
    try:
        async with httpx.AsyncClient(timeout=FRIST, transport=transport, follow_redirects=True) as c:
            r = (await c.get(VERZEICHNIS)).raise_for_status().json()
        return Paketfassung(fassung=r["version"], adresse=r["dist"]["tarball"], pruefsumme=r["dist"]["integrity"])
    except (httpx.HTTPError, ValueError, KeyError) as f:
        raise PaketFehler("Das Verzeichnis der Symbolpakete antwortet nicht. Später noch einmal versuchen.") from f


def stimmt(datei: Path, fassung: Paketfassung) -> bool:
    if not datei.is_file():
        return False
    summe = hashlib.sha512()
    with datei.open("rb") as d:
        while stueck := d.read(STUECK):
            summe.update(stueck)
    return "sha512-" + base64.b64encode(summe.digest()).decode() in fassung.pruefsumme.split()


async def holen(fassung: Paketfassung, ziel: Path, melden: Callable[[int, int], Awaitable[None]],
                transport: httpx.AsyncBaseTransport | None = None) -> None:
    """Lädt das Paket; die Datei steht erst am Ziel, wenn sie vollständig ist und die Prüfsumme stimmt."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil = ziel.with_suffix(".teil")
    try:
        async with httpx.AsyncClient(timeout=FRIST, transport=transport, follow_redirects=True) as c, \
                c.stream("GET", fassung.adresse) as antwort:
            antwort.raise_for_status()
            gesamt, fertig = int(antwort.headers.get("content-length", 0)), 0
            with teil.open("wb") as d:
                async for stueck in antwort.aiter_bytes(STUECK):
                    d.write(stueck)
                    fertig += len(stueck)
                    await melden(fertig, gesamt)
        if not stimmt(teil, fassung):
            raise PaketFehler("Das Symbolpaket kam beschädigt an. Bitte noch einmal holen.")
        teil.replace(ziel)
    except httpx.HTTPError as f:
        raise PaketFehler("Das Symbolpaket ließ sich nicht laden. Bitte noch einmal versuchen.") from f
    finally:
        teil.unlink(missing_ok=True)


def aufraeumen(datei: Path) -> None:
    """Nach dem Einlesen braucht das Paket niemand mehr; bei Bedarf wird es neu geholt."""
    datei.unlink(missing_ok=True)


def sets(datei: Path, ordnung: Ordnung) -> Iterator[Rohset]:
    """Ein Set nach dem anderen, damit nie mehr als eines im Speicher liegt. Sets ohne bekannte Lizenz bleiben draußen."""
    try:
        with tarfile.open(datei, "r|gz") as paket:
            for eintrag in paket:
                weg = Path(eintrag.name)
                if eintrag.isfile() and weg.parent.name == "json" and weg.suffix == ".json" and (d := paket.extractfile(eintrag)):
                    if (roh := lesen(json.load(d), ordnung)) and roh.symbole:
                        yield roh
    except (tarfile.TarError, EOFError, ValueError) as f:
        raise PaketFehler("Das Symbolpaket lässt sich nicht lesen.") from f


def lesen(daten: dict[str, Any], ordnung: Ordnung) -> Rohset | None:
    info = daten.get("info") or {}
    lizenz = aus_spdx(info.get("license", {}).get("spdx", ""))
    if lizenz is None:
        return None
    ruht = bool(info.get("hidden")) or ordnung.bereiche.get(info.get("category", "")) == ARCHIV
    hoehe = info.get("height") or 0
    kennung = daten["prefix"]
    ergebnis = Rohset(Symbolset(
        kennung=kennung, name=info["name"], anzahl=0, urheber=info["author"]["name"],
        urheber_adresse=info["author"].get("url", ""), lizenz=lizenz, lizenz_adresse=info["license"].get("url", ""),
        fassung=info.get("version", ""), gruppe=ARCHIV if ruht else ordnung.bereiche.get(info.get("category", ""), ANDERE),
        stil=_stil(info), raster=min(hoehe) if isinstance(hoehe, list) else hoehe, ruht=ruht))
    zusatz = _zusatzworte(daten)
    grund = [daten.get(k, v) for k, v in (("left", 0), ("top", 0), ("width", 16), ("height", 16))]
    # Vom Herausgeber zurückgezogene bleiben nutzbar, stehen aber hinten; dann folgt, was das Paket gar nicht mehr hat
    icons = dict(sorted(daten["icons"].items(), key=lambda x: bool(x[1].get("hidden"))))
    for name, s in (icons | {k: v for k, v in nachtrag().get(kennung, {}).items() if k not in icons}).items():
        if GEFAEHRLICH.search(s["body"]):
            ergebnis.abgelehnt += 1
            continue
        kasten = tuple(float(s.get(k, v)) for k, v in zip(("left", "top", "width", "height"), grund, strict=True))
        ergebnis.symbole.append(Rohsymbol(name, s["body"], kasten, " ".join([name.replace("-", " "), *zusatz.get(name, [])])))
    ergebnis.satz.anzahl = len(ergebnis.symbole)
    return ergebnis


@cache
def nachtrag() -> dict[str, dict[str, Any]]:
    """Symbole aus früheren Fassungen der Sets, die das Paket nicht mehr enthält (nachtrag.json), in dessen Schreibweise."""
    return json.loads(NACHTRAG.read_text(encoding="utf-8"))


def _stil(info: dict[str, Any]) -> Stil:
    if info.get("palette"):
        return "bunt"
    return "linie" if "Uses Stroke" in info.get("tags", []) else "flaeche"


def _zusatzworte(daten: dict[str, Any]) -> dict[str, list[str]]:
    """Frühere Namen und Bereiche helfen beim Finden."""
    ergebnis: dict[str, list[str]] = {}
    for name, a in daten.get("aliases", {}).items():
        if set(a) <= {"parent", "hidden"}:   # gedrehte und gespiegelte Zweitnamen meinen ein anderes Bild
            ergebnis.setdefault(a["parent"], []).append(name.replace("-", " "))
    for bereich, namen in daten.get("categories", {}).items():
        for name in namen:
            ergebnis.setdefault(name, []).append(bereich)
    return ergebnis
