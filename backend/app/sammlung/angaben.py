"""Liest das Textformat der Angabendateien (METADATA.pb, Sprachdaten): `schluessel: wert` und `schluessel { ... }`.

Jeder Schlüssel darf mehrfach vorkommen, deshalb ist jeder Wert eine Liste. Aufeinanderfolgende Zeichenketten gehören
zusammen. Unbekannte Schlüssel stören nicht: wer liest, nimmt sich, was er kennt."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

Block = dict[str, list[Any]]                 # Werte: str, float, bool oder wieder ein Block

ZEICHEN = re.compile(r"\s+|#[^\n]*"
                     r"|(?P<kette>\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')"
                     r"|(?P<klammer>[{}:<>\[\],;])"
                     r"|(?P<wort>[^\s\"'{}:<>\[\],;#]+)")
FLUCHT = re.compile(rb"\\(?:([0-7]{1,3})|x([0-9a-fA-F]{1,2})|(.))", re.S)
EINFACH = {b"n": b"\n", b"t": b"\t", b"r": b"\r"}


class AngabenFehler(ValueError):
    pass


def _kette(roh: str) -> str:
    def ersatz(m: re.Match[bytes]) -> bytes:
        if m[1]:
            return bytes([int(m[1], 8) & 0xFF])
        return bytes([int(m[2], 16)]) if m[2] else EINFACH.get(m[3], m[3])
    return FLUCHT.sub(ersatz, roh[1:-1].encode()).decode("utf-8", "replace")


def _marken(text: str) -> Iterator[tuple[str, str]]:
    stelle = 0
    while stelle < len(text):
        m = ZEICHEN.match(text, stelle)
        if m is None:
            raise AngabenFehler(f"unlesbares Zeichen in Zeile {text.count(chr(10), 0, stelle) + 1}")
        stelle = m.end()
        if m.lastgroup:
            yield m.lastgroup, m[0]


def _einzelwert(wort: str) -> str | float | bool:
    if wort in ("true", "false"):
        return wort == "true"
    try:
        return float(wort)
    except ValueError:
        return wort


class _Leser:
    def __init__(self, text: str) -> None:
        self.marken = [*_marken(text), ("ende", "")]
        self.i = 0

    def ist(self, zeichen: str) -> bool:
        art, m = self.marken[self.i]
        return art == "klammer" and m in zeichen

    def wert(self) -> Any:
        art, m = self.marken[self.i]
        if art == "klammer" and m in "{<":
            self.i += 1
            return self.block(innen=True)
        if art == "wort":
            self.i += 1
            return _einzelwert(m)
        if art != "kette":
            raise AngabenFehler(f"Wert erwartet, gefunden: {m or 'Ende der Datei'}")
        teile = []
        while self.marken[self.i][0] == "kette":
            teile.append(_kette(self.marken[self.i][1]))
            self.i += 1
        return "".join(teile)

    def liste(self) -> list[Any]:
        self.i += 1                          # die öffnende Klammer
        werte = []
        while not self.ist("]"):
            werte.append(self.wert())
            if self.ist(","):
                self.i += 1
        self.i += 1
        return werte

    def block(self, *, innen: bool) -> Block:
        ergebnis: Block = {}
        while True:
            art, m = self.marken[self.i]
            if art == "ende" or self.ist("}>"):
                if innen != (art != "ende"):
                    raise AngabenFehler("Klammern gehen nicht auf")
                self.i += 1
                return ergebnis
            self.i += 1
            if art == "klammer" and m in ",;":
                continue
            if art != "wort":
                raise AngabenFehler(f"Schlüssel erwartet, gefunden: {m}")
            if self.ist(":"):
                self.i += 1
            ergebnis.setdefault(m, []).extend(self.liste() if self.ist("[") else [self.wert()])


def lesen(text: str) -> Block:
    return _Leser(text).block(innen=False)


def text(block: Block, schluessel: str, sonst: str = "") -> str:
    werte = block.get(schluessel)
    return str(werte[0]) if werte else sonst


def texte(block: Block, schluessel: str) -> list[str]:
    return [str(w) for w in block.get(schluessel, [])]


def zahl(block: Block, schluessel: str, sonst: float = 0) -> float:
    werte = block.get(schluessel)
    return float(werte[0]) if werte and isinstance(werte[0], float) else sonst


def bloecke(block: Block, schluessel: str) -> list[Block]:
    return [w for w in block.get(schluessel, []) if isinstance(w, dict)]
