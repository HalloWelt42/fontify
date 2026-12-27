"""Vergleicht zwei Fassungen einer Schriftdatei: welche Zeichen anders aussehen, dazukommen oder entfallen."""

from __future__ import annotations

from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

from app.modell.neuerung import Unterschied

NAME_VERSION = 5
NUR_GRUNDFORM_AB = 6000                      # bei so vielen Zeichen genügt der Vergleich in der Grundstellung
UEBLICH, ZWISCHEN = 400, 650                 # Stärken, die zusätzlich zu den Enden verglichen werden
GENAU = 1                                    # Abweichungen bis zu so vielen Tausendsteln sieht niemand


def vergleichen(alt: Path, neu: Path) -> Unterschied:
    with TTFont(alt, lazy=True) as a, TTFont(neu, lazy=True) as n:
        za, zn = a.getBestCmap() or {}, n.getBestCmap() or {}
        gemeinsam = sorted(za.keys() & zn.keys())
        ma, mn = 1000 / a["head"].unitsPerEm, 1000 / n["head"].unitsPerEm
        breite, je_staerke = set[int](), dict[int | None, set[int]]()
        for staerke in _staerken(a, n, len(gemeinsam)):
            stelle = {} if staerke is None else {"wght": staerke}
            ga, gn = a.getGlyphSet(location=stelle), n.getGlyphSet(location=stelle)
            breite |= {c for c in gemeinsam if abs(ga[za[c]].width * ma - gn[zn[c]].width * mn) > GENAU}
            je_staerke[staerke] = {c for c in gemeinsam if _anders(_punkte(ga, za[c], ma), _punkte(gn, zn[c], mn))}
        # Am liebsten in der üblichen Stärke zeigen, sonst dort, wo sich am meisten unterscheidet
        zeigen = UEBLICH if je_staerke.get(UEBLICH) else max(je_staerke, key=lambda s: len(je_staerke[s]))
        return Unterschied(version_alt=_version(a), version_neu=_version(n), anders=sorted(set().union(*je_staerke.values())), breite=sorted(breite),
                           neu=sorted(zn.keys() - za.keys()), weg=sorted(za.keys() - zn.keys()), staerke=zeigen)


def _staerken(a: TTFont, n: TTFont, zeichen: int) -> list[int | None]:
    """Wo verglichen wird. Bei verstellbarer Stärke auch dazwischen: Beide Enden können gleich sein und die Mitte nicht."""
    achsen = [{x.axisTag: x for x in f["fvar"].axes}.get("wght") if "fvar" in f else None for f in (a, n)]
    if None in achsen or zeichen > NUR_GRUNDFORM_AB:
        return [None]
    von, bis = max(x.minValue for x in achsen), min(x.maxValue for x in achsen)
    return sorted({min(max(s, von), bis) for s in (von, UEBLICH, ZWISCHEN, bis)})


def _punkte(satz, name: str, mal: float) -> set[tuple[float, float]]:
    """Die Punkte des Umrisses als Menge: Wo ein Zug beginnt oder wie herum er läuft, ist ihm nicht anzusehen."""
    stift = DecomposingRecordingPen(satz)
    satz[name].draw(stift)
    return {(p[0] * mal, p[1] * mal) for _, punkte in stift.value for p in punkte if p}


def _anders(a: set[tuple[float, float]], n: set[tuple[float, float]]) -> bool:
    """True, wenn ein Punkt der einen Fassung in der anderen kein Gegenstück in Sichtweite hat."""
    return any(not any(abs(x - u) <= GENAU and abs(y - v) <= GENAU for u, v in andere)
               for eigene, andere in ((a - n, n), (n - a, a)) for x, y in eigene)


def _version(f: TTFont) -> str:
    text = f["name"].getDebugName(NAME_VERSION) or ""
    return text.removeprefix("Version ").split(";")[0].strip()
