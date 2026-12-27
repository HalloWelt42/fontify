"""Hält Schriften der Sammlung griffbereit auf der eigenen Platte. Die Sammlung liegt oft auf einem Netzlaufwerk, das nach einer
Pause erst nach Sekunden antwortet; wer an einer Schrift arbeitet, soll das nur einmal merken.

Der Inhalt ist jederzeit löschbar. Ein neues Einlesen der Sammlung gibt einen neuen `stand`, danach wird frisch geholt."""

from __future__ import annotations

import hashlib
import os
import shutil
import time
import uuid
from collections.abc import Callable
from pathlib import Path

BEILAGEN = ("OFL.txt", "LIZENZ.txt")         # stehen neben der Schrift und nennen geschützte Namen
SCHONZEIT_S = 3600                           # was so frisch benutzt ist, braucht vielleicht noch jemand


class Handlager:
    def __init__(self, ordner: Path, grenze_mb: Callable[[], int]) -> None:
        self.ordner, self._grenze_mb = ordner, grenze_mb
        self.stand = ""

    def holen(self, datei: Path, groesse: int) -> Path:
        """Die Kopie von `datei`; `groesse` laut Katalog zeigt, ob sie vollständig ist. Ohne Kopie wird sie jetzt angelegt."""
        fach = self.ordner / hashlib.sha256(f"{self.stand}:{datei.parent}".encode()).hexdigest()[:16]
        ziel = fach / datei.name
        if not ziel.is_file() or (groesse and ziel.stat().st_size != groesse):
            fach.mkdir(parents=True, exist_ok=True)
            for beilage in BEILAGEN:
                if (quelle := datei.with_name(beilage)).is_file():
                    self._kopieren(quelle, fach / beilage)
            self._kopieren(datei, ziel)
            self._aufraeumen(fach)
        os.utime(fach)                       # zuletzt genutzt: jetzt
        return ziel

    @staticmethod
    def _kopieren(quelle: Path, ziel: Path) -> None:
        halb = ziel.with_name(f".{uuid.uuid4().hex}")
        try:
            shutil.copyfile(quelle, halb)
            halb.replace(ziel)               # fertig oder gar nicht
        finally:
            halb.unlink(missing_ok=True)

    def _aufraeumen(self, behalten: Path) -> None:
        """Hält die Grenze ein, die am längsten nicht genutzten zuerst."""
        faecher = sorted(((f.stat().st_mtime, sum(d.stat().st_size for d in f.iterdir()), f) for f in self.ordner.iterdir() if f.is_dir()), key=lambda x: x[0])
        belegt = sum(g for _, g, _ in faecher)
        for genutzt, groesse, fach in faecher:
            if belegt <= self._grenze_mb() * 1_000_000 or genutzt > time.time() - SCHONZEIT_S:
                break
            if fach != behalten:
                shutil.rmtree(fach, ignore_errors=True)
                belegt -= groesse
