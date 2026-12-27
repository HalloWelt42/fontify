"""Die Schriftensammlung als Ordner (ein unveränderter Klon). Wird ausschließlich gelesen.

Jede Familie liegt in <Lizenzordner>/<Ordner> mit Schriftdateien, Lizenztext und meist einer Angabendatei; ohne sie
kommen Name, Schnitte und Achsen aus den Schriftdateien selbst."""

from __future__ import annotations

import csv
import html
import re
from collections.abc import Callable
from pathlib import Path

from app.modell.schrift import Achse, Familie, Messung, Schnitt

from . import angaben

LIZENZORDNER = ("ofl", "apache", "ufl")      # heißen wie die Schlüssel in lizenzen.toml
ANGABEN = "METADATA.pb"
SCHRIFTDATEIEN = "*.[to]tf"
STICHWORTE = Path("tags/all/families.csv")
STELLUNG = re.compile(r"wght@(\d+)")
NORMAL = 400
BESCHREIBUNGEN = ("DESCRIPTION.en_us.html", "article/ARTICLE.en_us.html")
OHNE_INHALT = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)
MARKE = re.compile(r"<[^>]+>")
LEERRAUM = re.compile(r"\s+")

Messen = Callable[[Path], Messung]


class SammlungFehler(RuntimeError):
    pass


def pruefen(wurzel: Path) -> None:
    """Wirft mit einem Satz für den Menschen, wenn der Ordner keine Schriftensammlung ist."""
    if not wurzel.is_dir():
        raise SammlungFehler(f"Der Ordner {wurzel} ist nicht erreichbar.")
    if not any((wurzel / o).is_dir() for o in LIZENZORDNER):
        raise SammlungFehler(f"In {wurzel} liegt keine Schriftensammlung: Die Ordner {', '.join(LIZENZORDNER)} fehlen.")


def familienordner(wurzel: Path) -> list[Path]:
    return [o for lizenz in LIZENZORDNER if (wurzel / lizenz).is_dir()
            for o in sorted((wurzel / lizenz).iterdir()) if o.is_dir() and any(o.glob(SCHRIFTDATEIEN))]


def stand(wurzel: Path) -> str:
    """Kennung des ausgecheckten Commits, ohne Git aufzurufen; leer, wenn der Ordner kein Klon ist."""
    git = wurzel / ".git"
    try:
        kopf = (git / "HEAD").read_text().strip()
        if not kopf.startswith("ref: "):
            return kopf
        zweig = kopf.removeprefix("ref: ")
        if (git / zweig).is_file():
            return (git / zweig).read_text().strip()
        for zeile in (git / "packed-refs").read_text().splitlines():
            if zeile.endswith(" " + zweig):
                return zeile.split()[0]
    except OSError:
        pass
    return ""


def stichworte(wurzel: Path) -> dict[str, dict[str, float]]:
    """Bewertete Stichwörter je Familienname. Manche Bewertung gilt nur für eine Stärke; dann zählt die, die der
    normalen Stärke am nächsten liegt (sonst wäre jede Schrift mit einem fetten Schnitt "laut")."""
    beste: dict[str, dict[str, tuple[int, float]]] = {}
    datei = wurzel / STICHWORTE
    if not datei.is_file():
        return {}
    with datei.open(encoding="utf-8", newline="") as f:
        for zeile in csv.reader(f):
            if len(zeile) < 4 or not zeile[2].startswith("/"):
                continue
            try:
                wert = float(zeile[3])
            except ValueError:
                continue
            m = STELLUNG.search(zeile[1])
            stand = (-abs(int(m[1]) - NORMAL) if m else 0, wert)
            ziel = beste.setdefault(zeile[0], {})
            ziel[zeile[2]] = max(stand, ziel.get(zeile[2], stand))
    return {name: {wort: wert for wort, (_, wert) in worte.items()} for name, worte in beste.items()}


def klartext(seite: str) -> str:
    return LEERRAUM.sub(" ", html.unescape(MARKE.sub(" ", OHNE_INHALT.sub(" ", seite)))).strip()


def _beschreibung(ordner: Path) -> str:
    return " ".join(klartext((ordner / b).read_text(encoding="utf-8", errors="replace"))
                    for b in BESCHREIBUNGEN if (ordner / b).is_file())


def familie_lesen(ordner: Path, messen: Messen) -> Familie:
    kennung, lizenz = f"{ordner.parent.name}/{ordner.name}", ordner.parent.name
    if not (ordner / ANGABEN).is_file():
        return _ohne_angaben(ordner, kennung, lizenz, messen)
    a = angaben.lesen((ordner / ANGABEN).read_text(encoding="utf-8"))
    schnitte = []
    for f in angaben.bloecke(a, "fonts"):
        datei = ordner / angaben.text(f, "filename")
        if datei.is_file():
            schnitte.append(Schnitt(
                datei=datei.name, stil="italic" if angaben.text(f, "style") == "italic" else "normal",
                staerke=int(angaben.zahl(f, "weight", 400)), voller_name=angaben.text(f, "full_name"),
                urheber=angaben.text(f, "copyright"), groesse=datei.stat().st_size))
    if not schnitte:
        raise SammlungFehler(f"{kennung}: Keine der genannten Schriftdateien ist da.")
    quellen = angaben.bloecke(a, "source")
    return Familie(
        kennung=kennung, name=angaben.text(a, "name", ordner.name), gestalter=angaben.text(a, "designer"), lizenz=lizenz,
        hinzugefuegt=angaben.text(a, "date_added"), arten=angaben.texte(a, "category"),
        klassen=angaben.texte(a, "classifications"), strich=angaben.text(a, "stroke"),
        hauptsystem=angaben.text(a, "primary_script"), schnitte=schnitte,
        achsen=[Achse(name=angaben.text(x, "tag"), von=angaben.zahl(x, "min_value"), bis=angaben.zahl(x, "max_value"))
                for x in angaben.bloecke(a, "axes")],
        quelle=angaben.text(quellen[0], "repository_url") if quellen else "", beschreibung=_beschreibung(ordner))


def _ohne_angaben(ordner: Path, kennung: str, lizenz: str, messen: Messen) -> Familie:
    dateien = sorted(ordner.glob(SCHRIFTDATEIEN))
    messungen = [messen(d) for d in dateien]
    schnitte = [Schnitt(datei=d.name, stil="italic" if m.kursiv else "normal", staerke=m.staerke, voller_name=m.name,
                        urheber=m.urheber, groesse=d.stat().st_size) for d, m in zip(dateien, messungen, strict=True)]
    return Familie(kennung=kennung, name=messungen[0].name or ordner.name, lizenz=lizenz, schnitte=schnitte,
                   achsen=messungen[0].achsen, beschreibung=_beschreibung(ordner), mit_angaben=False)
