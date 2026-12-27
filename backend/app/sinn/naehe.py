"""Nähe von Embeddings. Jede Zahl liegt als ein Byte vor: ein Viertel des Platzes, die Reihenfolge der Treffer bleibt fast
gleich (gemessen am 27.12.2026: von den ersten acht stimmen sieben bis acht überein)."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

import numpy as np

STUFEN = 400                                 # Werte normierter Embeddings liegen fast immer unter 0,3
JE_BLOCK = 8_192                             # so viele Zeilen werden zugleich in Kommazahlen gewandelt
ABZUG_JE_RANG = 0.02                         # spätere Fragen zählen etwas weniger


def packen(vektoren: Sequence[Sequence[float]]) -> list[bytes]:
    return [z.tobytes() for z in np.clip(np.rint(_normiert(vektoren) * STUFEN), -127, 127).astype(np.int8)]


def gross_geschrieben(text: str) -> str:
    """Jedes Wort mit großem Anfang. Klein getippt hält das Modell deutsche Hauptwörter für fremde Wörter und findet zu
    "haustier" Heizungen; mit beiden Schreibweisen passen von den ersten zehn Treffern zwei Drittel statt gut der Hälfte
    (gemessen am 27.12.2026 an 30 Wörtern)."""
    return " ".join(w[:1].upper() + w[1:] for w in text.split())


def paarweise_gemittelt(vektoren: Sequence[Sequence[float]]) -> np.ndarray:
    v = _normiert(vektoren)
    return (v[::2] + v[1::2]) / 2


def _normiert(vektoren: Sequence[Sequence[float]] | np.ndarray) -> np.ndarray:
    v = np.asarray(vektoren, dtype=np.float32)
    laenge = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.where(laenge == 0, 1, laenge)


@dataclass
class Raum:
    schluessel: list[str]
    tabelle: np.ndarray
    _laengen: np.ndarray = field(init=False, repr=False)     # gleicht aus, was beim Runden und Kappen verloren geht

    def __post_init__(self) -> None:
        laengen = [np.linalg.norm(b.astype(np.float32), axis=1) for b in self._bloecke()]
        self._laengen = np.maximum(np.concatenate(laengen), 1) if laengen else np.empty(0, dtype=np.float32)

    def _bloecke(self) -> Iterator[np.ndarray]:
        for i in range(0, len(self.schluessel), JE_BLOCK):
            yield self.tabelle[i:i + JE_BLOCK]

    def naechste(self, fragen: Sequence[bytes], schwelle: float, hoechstens: int) -> list[tuple[str, float]]:
        """Die nächsten Einträge zu einer oder mehreren Fragen (die wichtigste zuerst), die nächsten vorn."""
        if not self.schluessel or not fragen:
            return []
        f = _normiert(np.stack([np.frombuffer(b, dtype=np.int8) for b in fragen])).T
        if f.shape[0] != self.tabelle.shape[1]:
            return []
        abzug = np.arange(f.shape[1], dtype=np.float32) * ABZUG_JE_RANG
        naehe = np.concatenate([b.astype(np.float32) @ f for b in self._bloecke()])
        werte = (naehe / self._laengen[:, None] - abzug).max(axis=1)
        vorn = np.argsort(-werte, kind="stable")[:hoechstens]
        return [(self.schluessel[i], float(werte[i])) for i in vorn if werte[i] >= schwelle]
