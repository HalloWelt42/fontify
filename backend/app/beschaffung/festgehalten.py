"""Schriften der Sammlung, die bleiben sollen, wie sie sind, auch wenn die Sammlung eine neuere Fassung hat. Je Familie liegt eine
Kopie ihres Ordners hier; dass er da ist, heißt: festgehalten."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

NUR_BILD = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".mp4")      # Werbebilder neben den Schriften braucht Fontify nicht


class Festgehalten:
    def __init__(self, wurzel: Path) -> None:
        self.wurzel = wurzel

    def ordner(self, kennung: str) -> Path | None:
        ordner = self.wurzel / kennung
        return ordner if ordner.is_dir() else None

    def alle(self) -> dict[str, Path]:
        return {f"{o.parent.name}/{o.name}": o for o in sorted(self.wurzel.glob("*/*")) if o.is_dir()}

    def halten(self, kennung: str, quelle: Path) -> None:
        if self.ordner(kennung):
            return
        halb = self.wurzel / f".{uuid.uuid4().hex}"      # liegt eine Ebene höher als die Familien, zählt also nie mit
        try:
            shutil.copytree(quelle, halb, ignore=lambda _o, namen: [n for n in namen if n.lower().endswith(NUR_BILD)])
            (self.wurzel / kennung).parent.mkdir(parents=True, exist_ok=True)
            halb.rename(self.wurzel / kennung)
        finally:
            shutil.rmtree(halb, ignore_errors=True)

    def loesen(self, kennung: str) -> None:
        if ordner := self.ordner(kennung):
            shutil.rmtree(ordner)

    def unterscheidet_sich(self, kennung: str, quelle: Path) -> bool:
        """Ob die Sammlung inzwischen eine andere Fassung hat."""
        ordner = self.wurzel / kennung
        for d in ordner.rglob("*"):
            if d.is_file():
                dort = quelle / d.relative_to(ordner)
                if not dort.is_file() or dort.stat().st_size != d.stat().st_size or dort.read_bytes() != d.read_bytes():
                    return True
        return False
