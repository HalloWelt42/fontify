"""Gegen die echte Sammlung, nur lesend. FONTIFY_TEST_SAMMLUNG nennt ihren Ordner; ohne wird übersprungen."""

import asyncio
import os
import random
from pathlib import Path

import pytest

from app.ablauf.einlesen import einlesen
from app.ausgabe.aufteilung import teilen
from app.einordnung.ordner import regelwerk
from app.katalog.bestand import Bestand
from app.katalog.suche import Anfrage, Suche
from app.katalog.wortschatz import suchregeln

ORDNER = Path(os.environ.get("FONTIFY_TEST_SAMMLUNG", "/gibt/es/nicht"))
pytestmark = pytest.mark.skipif(not ORDNER.is_dir(), reason="FONTIFY_TEST_SAMMLUNG nennt keine Sammlung")


@pytest.fixture(scope="module")
def fund():
    return einlesen(ORDNER, [], {}, lambda _fertig, _gesamt: None)


@pytest.fixture
async def suche(fund, tmp_path):
    bestand = Bestand(tmp_path / "katalog.sqlite")
    await bestand.oeffnen()
    await bestand.ersetzen(fund.neubau)
    s = Suche(bestand, regelwerk(), suchregeln())
    await s.laden()
    yield s
    await bestand.schliessen()


def test_jede_schrift_ist_gelesen_und_mehrfach_eingeordnet(fund):
    assert fund.fehler == [] and len(fund.neubau.eintraege) > 2000
    werk = regelwerk()
    for e in fund.neubau.eintraege:
        gruppen = {werk.nach_id[x.kategorie].gruppe for x in e.einordnung}
        assert {"art", "stimmung", "einsatz"} <= gruppen, e.familie.kennung


async def test_suchen(suche):
    async def finde(q: str = "", **filter_) -> list[str]:
        return [t.name for t in (await suche.suchen(Anfrage(q=q, anzahl=200, **filter_))).treffer]
    assert (await finde("Caveat"))[0] == "Caveat"
    assert (await finde("noto sans"))[0] == "Noto Sans"
    assert "Creepster" in await finde("Halloween")
    assert "Mountains of Christmas" in await finde("Weihnachtsschrift")
    assert "Caveat" in await finde("kyrillische Handschrift")
    assert await finde("verspielte Schriften für Kinderbücher")
    assert "Roboto" in await finde("Roboto", sprache=["tr"])
    ohne_eszett, mit = await finde("Playfair"), await finde("Playfair", zeichen="ẞ")
    assert mit and set(mit) <= set(ohne_eszett)


async def test_jede_kategorie_der_regeln_kommt_vor(suche):
    je = (await suche.suchen(Anfrage(anzahl=1))).je_kategorie
    leer = [k.id for k in suche.werk.kategorie if not k.rang_ab and not je.get(k.id)]
    assert leer == []


def test_stuecke_sind_lueckenlos_und_ueberschneiden_sich_nicht(fund):
    for e in random.Random(1).sample(fund.neubau.eintraege, 300):
        alle = [c for von, bis in e.bereiche for c in range(von, bis + 1)]
        assert sorted(c for t in teilen(alle) for c in t.zeichen) == alle, e.familie.kennung


async def test_schreibt_nichts_in_die_sammlung(suche):
    vorher = {d: d.stat().st_mtime_ns for d in ORDNER.iterdir()}
    await asyncio.to_thread(einlesen, ORDNER, [], await suche.bestand.messungen(), lambda _f, _g: None)
    assert {d: d.stat().st_mtime_ns for d in ORDNER.iterdir()} == vorher
