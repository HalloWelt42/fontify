"""Was von einer Schrift in ein Paket kommt: welche Stärken, welche Richtung, welche Zeichen."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from app.modell.schrift import Achse, Familie, Schnitt

SATZZEICHEN = "\u00a0\u00ad§©«»°·\u2013\u2014\u2018\u2019\u201a\u201c\u201d\u201e\u2020\u2022\u2026\u2030\u2039\u203a\u20ac\u2122\u2212"
ASCII = "".join(map(chr, range(0x20, 0x7F)))


def _bereich(*paare: tuple[int, int]) -> str:
    return "".join(chr(c) for von, bis in paare for c in range(von, bis + 1))


# Kennung zu Name und Zeichen; "alle" lässt die Schrift ganz
ZEICHENSAETZE: dict[str, tuple[str, str]] = {
    "deutsch": ("Deutsch", ASCII + "ÄÖÜäöüßẞ" + SATZZEICHEN),
    "englisch": ("Englisch", ASCII + SATZZEICHEN),
    "europa": ("Europa", ASCII + _bereich((0xA0, 0x17F), (0x218, 0x21B), (0x1E80, 0x1E85), (0x1E9E, 0x1E9E), (0x1EF2, 0x1EF3)) + SATZZEICHEN),
    "griechisch": ("Griechisch", _bereich((0x370, 0x3FF), (0x1F00, 0x1FFF))),
    "kyrillisch": ("Kyrillisch", _bereich((0x400, 0x52F))),
}
ALLE = "alle"


class Zuschnitt(BaseModel):
    """Leer heißt überall: alles."""
    staerke: list[int] = Field([], max_length=20)
    stil: list[str] = []
    zeichen: list[str] = []
    dazu: str = Field("", max_length=500)

    def unicodes(self) -> frozenset[int] | None:
        if not self.zeichen or ALLE in self.zeichen:
            return None
        return frozenset(ord(c) for k in self.zeichen for c in ZEICHENSAETZE[k][1]) | frozenset(ord(c) for c in self.dazu)


@dataclass(frozen=True)
class Stueck:
    """Eine Datei des Pakets: aus welchem Schnitt, mit welchem Ausschnitt der Stärke."""
    schnitt: Schnitt
    von: float | None = None                 # None: die Stärke bleibt, wie sie ist
    bis: float | None = None


def achse(familie: Familie, name: str) -> Achse | None:
    return next((a for a in familie.achsen if a.name == name), None)


def stuecke(familie: Familie, z: Zuschnitt) -> list[Stueck]:
    """Eine variable Schrift wird auf den Bereich der gewählten Stärken verengt, bei nur einer fest darauf eingestellt."""
    schnitte = [s for s in familie.schnitte if not z.stil or s.stil in z.stil] or familie.schnitte
    if not z.staerke:
        return [Stueck(s) for s in schnitte]
    if a := achse(familie, "wght"):
        von, bis = (max(a.von, min(a.bis, w)) for w in (min(z.staerke), max(z.staerke)))
        return [Stueck(s) if (von, bis) == (a.von, a.bis) else Stueck(s, von, bis) for s in schnitte]
    return [Stueck(s) for s in schnitte if s.staerke in z.staerke] or [Stueck(familie.schnitt_zu(min(z.staerke), False))]


def dateistamm(s: Stueck, datei: Path) -> str:
    stamm = datei.stem.split("[")[0]
    if s.von is None:
        return stamm
    return f"{stamm}-{s.von:g}" if s.von == s.bis else f"{stamm}-{s.von:g}-{s.bis:g}"
