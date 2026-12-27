"""Die Ablage eigener Schriften: je Familie ein Ordner mit den Dateien, dem Lizenztext und ihren Angaben (angaben.json).

`bereit` enthält, was angeliefert, aber noch nicht übernommen ist; `eigene` ist der Bestand. Der Ordner erklärt sich selbst
und lässt sich ohne Fontify lesen und sichern."""

from __future__ import annotations

import shutil
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from app.modell.schrift import Eigenangaben, Familie

from . import dateien

ANGABEN, LIZENZTEXT = "angaben.json", "LIZENZ.txt"
EIGEN = "eigen"                              # Vorsilbe der Kennung: eigen/<uuid>
UNBEKANNT = "unbekannt"


class NichtDa(LookupError):
    pass


class Eigenablage:
    def __init__(self, daten: Path) -> None:
        self.eigene, self.bereit, self._arbeit = daten / "eigene", daten / "bereit", daten / "eingang"

    def arbeitsordner(self) -> Path:
        """Ein leerer Ordner für eine Lieferung; der Aufrufer räumt ihn mit `verwerfen_arbeit` wieder weg."""
        ordner = self._arbeit / uuid.uuid4().hex
        ordner.mkdir(parents=True)
        return ordner

    @staticmethod
    def verwerfen_arbeit(ordner: Path) -> None:
        shutil.rmtree(ordner, ignore_errors=True)

    def eingang_leeren(self) -> None:
        """Beim Start: Reste einer unterbrochenen Lieferung."""
        shutil.rmtree(self._arbeit, ignore_errors=True)

    def bereitstellen(self, lieferung: Iterable[Path], arbeit: Path, herkunft: Eigenangaben, lizenz: str = "") -> tuple[list[Familie], list[str]]:
        """`lizenz`: Angabe des Projekts, sie gilt, wo die Datei selbst nichts sagt. Liefert die Familien und die Namen
        unlesbarer Dateien."""
        ausgepackt = arbeit / "ausgepackt"
        dateien.auspacken(lieferung, ausgepackt)
        gefunden, fehler = dateien.familien(ausgepackt)
        if not gefunden:
            raise dateien.LieferungFehler("Darin steckt keine lesbare Schrift. Fontify liest TTF, OTF, WOFF, WOFF2 und ZIP mit solchen Dateien.")
        return [self._ablegen(g, arbeit, herkunft, lizenz) for g in gefunden], fehler

    def einsetzen(self, lieferung: Iterable[Path], arbeit: Path, herkunft: Eigenangaben, lizenz: str, vorbild: Familie, kennung: str = "") -> Familie:
        """Eine selbst gebaute Schrift kommt ohne Umweg in den Bestand, der Art nach wie ihr `vorbild`. Mit `kennung` ersetzt sie ihre frühere Fassung, damit
        eingebundene Seiten ihre Adresse behalten."""
        ausgepackt = arbeit / "ausgepackt"
        dateien.auspacken(lieferung, ausgepackt)
        gefunden, fehler = dateien.familien(ausgepackt)
        if len(gefunden) != 1 or fehler:
            raise dateien.LieferungFehler("Die gebaute Schrift lässt sich nicht lesen.")
        nummer = self._ordner(self.eigene, kennung).name if kennung else str(uuid.uuid4())
        familie = self._bauen(gefunden[0], arbeit, herkunft, lizenz, nummer).model_copy(
            update={"arten": vorbild.arten, "klassen": vorbild.klassen, "strich": vorbild.strich})
        _schreiben(arbeit / nummer, familie)
        self.eigene.mkdir(parents=True, exist_ok=True)
        if kennung:
            (self.eigene / nummer).rename(arbeit / "frueher")
        (arbeit / nummer).rename(self.eigene / nummer)
        return familie

    def _ablegen(self, g: dateien.Lieferung, arbeit: Path, herkunft: Eigenangaben, lizenz: str) -> Familie:
        kennung = str(uuid.uuid4())
        familie = self._bauen(g, arbeit, herkunft, lizenz, kennung)
        self.bereit.mkdir(parents=True, exist_ok=True)
        (arbeit / kennung).rename(self.bereit / kennung)
        return familie

    @staticmethod
    def _bauen(g: dateien.Lieferung, arbeit: Path, herkunft: Eigenangaben, lizenz: str, kennung: str) -> Familie:
        ordner, vergeben = arbeit / kennung, set[str]()
        ordner.mkdir()
        schnitte = [dateien.ablegen(f, ordner, vergeben) for f in g.funde]
        if g.lizenztext:
            shutil.copyfile(g.lizenztext, ordner / LIZENZTEXT)
        erster = g.funde[0]
        familie = Familie(
            kennung=f"{EIGEN}/{kennung}", name=g.name, gestalter=erster.gestalter, lizenz=g.lizenz or lizenz or UNBEKANNT, schnitte=schnitte,
            achsen=erster.achsen, arten=[erster.art], hinzugefuegt=datetime.now(UTC).date().isoformat(), mit_angaben=False,
            quelle=f"https://github.com/{herkunft.projekt}" if herkunft.projekt else "",
            eigen=herkunft.model_copy(update={"seit": datetime.now(UTC).isoformat(timespec="seconds"),
                                              "lizenz_aus": "datei" if g.lizenz else "github" if lizenz else ""}))
        _schreiben(ordner, familie)
        return familie

    def bereite(self) -> list[Familie]:
        return _alle(self.bereit)

    def bestand(self) -> list[Familie]:
        return _alle(self.eigene)

    def uebernehmen(self, kennung: str, lizenz: str | None) -> Familie:
        ordner = self._ordner(self.bereit, kennung)
        familie = _mit_lizenz(_lesen(ordner), lizenz)
        _schreiben(ordner, familie)
        self.eigene.mkdir(parents=True, exist_ok=True)
        ordner.rename(self.eigene / ordner.name)
        return familie

    def lizenz_setzen(self, kennung: str, lizenz: str) -> Familie:
        ordner = self._ordner(self.eigene, kennung)
        familie = _mit_lizenz(_lesen(ordner), lizenz)
        _schreiben(ordner, familie)
        return familie

    def verwerfen(self, kennung: str) -> None:
        shutil.rmtree(self._ordner(self.bereit, kennung))

    def loeschen(self, kennung: str) -> None:
        shutil.rmtree(self._ordner(self.eigene, kennung))

    def ordner(self, kennung: str) -> Path:
        return self._ordner(self.eigene, kennung)

    def bereit_ordner(self, kennung: str) -> Path:
        return self._ordner(self.bereit, kennung)

    @staticmethod
    def _ordner(wurzel: Path, kennung: str) -> Path:
        try:
            name = str(uuid.UUID(kennung.removeprefix(f"{EIGEN}/")))   # nur eine echte Kennung wird zum Weg
        except ValueError as f:
            raise NichtDa("Diese Schrift gibt es nicht.") from f
        if not (wurzel / name / ANGABEN).is_file():
            raise NichtDa("Diese Schrift gibt es nicht.")
        return wurzel / name


def _mit_lizenz(familie: Familie, lizenz: str | None) -> Familie:
    if lizenz is None or lizenz == familie.lizenz or familie.eigen is None:
        return familie
    return familie.model_copy(update={"lizenz": lizenz, "eigen": familie.eigen.model_copy(update={"lizenz_aus": "hand"})})


def _schreiben(ordner: Path, familie: Familie) -> None:
    halb = ordner / f".{ANGABEN}"
    halb.write_text(familie.model_dump_json(indent=1), encoding="utf-8")
    halb.replace(ordner / ANGABEN)


def _lesen(ordner: Path) -> Familie:
    return Familie.model_validate_json((ordner / ANGABEN).read_text(encoding="utf-8"))


def _alle(wurzel: Path) -> list[Familie]:
    return sorted((_lesen(d.parent) for d in wurzel.glob(f"*/{ANGABEN}")), key=lambda f: f.name.casefold())
