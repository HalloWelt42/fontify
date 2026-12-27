"""Eigene Schriften aus der Werkstatt: mischen, zuschneiden, umbenennen, feste Schnitte, Lizenzen, Einzug in den Katalog."""

import io
import os
import zipfile
from pathlib import Path

import httpx
import pytest
from fontTools.ttLib import TTFont
from hilfe import LATEIN, quellen, sammlung, schrift, warten

from app.beschaffung.handlager import Handlager
from app.main import app_bauen
from app.modell.lizenz import lizenzen
from app.werkstatt import beilagen, lizenzpruefung, schriftmischer
from app.werkstatt.schriftmischer import Angaben, Quelle

API = "/api/v1"
HAND, GROTESK, GROSS = "ofl/testhand", "ofl/testgrotesk", "ofl/testgross"
ANGABEN = Angaben("Neu", 400, False, ["Urheber A", "Urheber B"], "", "SIL Open Font License 1.1", "", "")


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FONTIFY_SAMMLUNG_ORDNER", str(sammlung(tmp_path / "sammlung")))
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(quellen))
    async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        await warten(c)
        yield c


async def ok(anfrage, status: int = 200):
    r = await anfrage
    assert r.status_code == status, r.text
    return r


async def anlegen(c, name="Hausschrift", familie=GROTESK) -> dict:
    return (await ok(c.post(f"{API}/mischungen", json={"name": name, "familie": familie}), 201)).json()


async def aendern(c, m, **was) -> dict:
    return (await ok(c.patch(f"{API}/mischungen/{m['id']}", json=was))).json()


async def bauen(c, m) -> dict:
    await ok(c.post(f"{API}/mischungen/{m['id']}/bauen"), 201)
    auftrag = (await warten(c, "schrift_bauen"))[0]
    assert auftrag["zustand"] == "fertig", auftrag["fehler"]
    return (await ok(c.get(f"{API}/mischungen/{m['id']}"))).json()


async def eigene(c, tmp_path, name, **mehr) -> str:
    """Lädt eine Testschrift hoch und liefert ihre Kennung."""
    datei = tmp_path / "hoch.ttf"
    schrift(datei, name, mehr.pop("zeichen", LATEIN), **mehr)
    da = (await ok(c.post(f"{API}/eigene/dateien", files=[("dateien", ("hoch.ttf", datei.read_bytes(), "font/ttf"))]), 201)).json()
    return (await ok(c.post(f"{API}/eigene/uebernehmen", json=[{"kennung": da["schriften"][0]["familie"]["kennung"]}]), 201)).json()[0]["kennung"]


async def test_gemischte_schrift_kommt_mit_richtiger_lizenz_in_den_katalog(client):
    m = await anlegen(client)
    m = await aendern(client, m, teile=[{"familie": GROTESK}, {"familie": HAND, "gruppen": ["ziffern"], "einzeln": "."}], zeichen=["deutsch"])
    assert (m["teile"][1]["anzahl"], m["teile"][1]["zeichen"]) == (11, [[46, 46], [48, 57]])
    assert not any(von <= ord("5") <= bis for von, bis in m["teile"][0]["zeichen"])
    assert (m["pruefung"]["lizenz"], m["hindernis"], m["ergebnis"]) == ("ofl", "", "")
    m = await bauen(client, m)
    assert m["aktuell"]
    s = (await ok(client.get(f"{API}/schriften/{m['ergebnis']}"))).json()
    f = s["familie"]
    assert (f["name"], f["lizenz"], f["eigen"]["art"], f["gestalter"]) == ("Hausschrift", "ofl", "werkstatt", "Max Muster, Erika Beispiel")
    datei = TTFont(io.BytesIO((await ok(client.get(f"/datei/{m['ergebnis']}/{f['schnitte'][0]['datei']}"))).content))
    assert set(map(ord, "ABCäß059.")) <= set(datei.getBestCmap())
    assert "Open Font License" in datei["name"].getDebugName(13)
    assert "Testschrift" in datei["name"].getDebugName(0) or datei["name"].getDebugName(0) is None
    assert (await ok(client.get(f"/css/{m['ergebnis']}.css"))).text.count("Hausschrift")


async def test_neu_bauen_behaelt_die_adresse(client):
    m = await bauen(client, await anlegen(client))
    erste = m["ergebnis"]
    m = await aendern(client, m, name="Hausschrift Zwei")
    assert not m["aktuell"] and m["ergebnis"] == erste
    m = await bauen(client, m)
    assert m["ergebnis"] == erste
    assert (await ok(client.get(f"{API}/schriften/{erste}"))).json()["familie"]["name"] == "Hausschrift Zwei"
    await ok(client.delete(f"{API}/schriften/{erste}"), 204)
    assert (await ok(client.get(f"{API}/mischungen/{m['id']}"))).json()["ergebnis"] == ""
    m = await bauen(client, m)
    assert m["ergebnis"] not in ("", erste)
    await ok(client.delete(f"{API}/mischungen/{m['id']}"), 204)
    await ok(client.get(f"{API}/schriften/{m['ergebnis']}"))          # die gebaute Schrift bleibt


async def test_feste_schnitte_aus_variabler(client, tmp_path):
    k = await eigene(client, tmp_path, "Dehnbar", achse=True, lizenz="SIL Open Font License")
    m = await anlegen(client, familie=k)
    assert m["kann_variabel"] and m["moegliche_staerken"] == list(range(100, 1000, 100)) and m["staerken"] == [400]
    m = await bauen(client, await aendern(client, m, staerken=[700, 400, 5]))
    f = (await ok(client.get(f"{API}/schriften/{m['ergebnis']}"))).json()["familie"]
    assert [s["staerke"] for s in f["schnitte"]] == [400, 700] and f["achsen"] == []
    m = await bauen(client, await aendern(client, m, staerken=[]))
    f = (await ok(client.get(f"{API}/schriften/{m['ergebnis']}"))).json()["familie"]
    assert [a["name"] for a in f["achsen"]] == ["wght"] and len(f["schnitte"]) == 1
    # mit einer zweiten Schrift geht variabel nicht mehr
    m = await aendern(client, m, teile=[{"familie": k}, {"familie": HAND, "gruppen": ["ziffern"]}])
    assert not m["kann_variabel"] and m["staerken"] == [400]


async def test_unvertraegliche_lizenz_haelt_den_bau_auf(client, tmp_path):
    k = await eigene(client, tmp_path, "Fremdling", lizenz="Ubuntu Font Licence 1.0")
    m = await aendern(client, await anlegen(client), teile=[{"familie": GROTESK}, {"familie": HAND, "gruppen": ["gross"]}, {"familie": k, "gruppen": ["ziffern"]}])
    assert "verlangen beide" in m["hindernis"] and m["pruefung"]["konflikte"][0]["zeichen"] == [k]
    r = await client.post(f"{API}/mischungen/{m['id']}/bauen")
    assert r.status_code == 422 and "verlangen beide" in r.json()["detail"]
    e = (await ok(client.get(f"{API}/mischungen/{m['id']}/ersatz"))).json()
    assert e[0]["familie"] == k and [v["kennung"] for v in e[0]["vorschlaege"]] == [GROSS]


async def test_namen(client, tmp_path):
    m = await anlegen(client, name="Test Hand")
    assert "heißt schon eine Schrift" in m["hindernis"]
    assert (await aendern(client, m, name="Meine"))["hindernis"] == ""
    k = await eigene(client, tmp_path, "Ubuntu Probe", lizenz="Ubuntu Font Licence 1.0")
    assert "geschützter Name" in (await anlegen(client, name="Ubuntu Probe Neu", familie=k))["hindernis"]
    for falsch in ({"name": "  "}, {"teile": []}, {"teile": [{"familie": GROTESK, "gruppen": ["gibtesnicht"]}]}, {"zeichen": ["gibtesnicht"]}):
        assert (await client.patch(f"{API}/mischungen/{m['id']}", json=falsch)).status_code == 422, falsch
    assert (await client.patch(f"{API}/mischungen/{m['id']}", json={"teile": [{"familie": "ofl/nix"}]})).status_code == 404
    assert (await client.get(f"{API}/mischungen/nix")).status_code == 404


async def test_probe_und_umrisse(client):
    m = await aendern(client, await anlegen(client), teile=[{"familie": GROTESK}, {"familie": HAND, "gruppen": ["ziffern"]}])
    r = await ok(client.get(f"{API}/mischungen/{m['id']}/probe.woff2", params={"text": "Ab1"}))
    assert set(TTFont(io.BytesIO(r.content)).getBestCmap()) == set(map(ord, "Ab1"))
    assert (await client.get(f"{API}/mischungen/{m['id']}/probe.woff2", params={"text": "\u4e00"})).status_code == 422
    assert (await client.get(f"{API}/mischungen/{m['id']}/umrisse")).status_code == 422
    await bauen(client, m)
    r = await ok(client.get(f"{API}/mischungen/{m['id']}/umrisse"))
    namen = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert "Hausschrift-Regular.ufo/metainfo.plist" in namen and sum(n.endswith(".glif") for n in namen) > 60


async def test_zuschnitt_gilt_auch_fuer_gruppen(client, tmp_path):
    k = await eigene(client, tmp_path, "Weltschrift", zeichen=LATEIN + "ÉŁαβ", lizenz="SIL Open Font License")
    m = await aendern(client, await anlegen(client), teile=[{"familie": GROTESK}, {"familie": k, "gruppen": ["gross", "griechisch"]}], zeichen=["deutsch"])
    assert m["teile"][1]["anzahl"] == 29 + 2         # A bis Z, Umlaute und Alpha, Beta, aber weder É noch Ł
    assert (await aendern(client, m, zeichen=[]))["teile"][1]["anzahl"] == 29 + 2 + 2


async def test_arbeitet_ohne_sammlung_weiter(client, tmp_path):
    """Quellen liegen nach dem ersten Mal im Handlager: Ein schlafendes Netzlaufwerk hält dann nichts mehr auf."""
    m = await anlegen(client)
    (tmp_path / "sammlung").rename(tmp_path / "weg")
    assert not (await ok(client.get(f"{API}/mischungen/{m['id']}"))).json()["teile"][0]["fehler"]
    await ok(client.get(f"{API}/mischungen/{m['id']}/probe.woff2", params={"text": "Ab"}))


def test_handlager(tmp_path):
    quelle = tmp_path / "s" / "a.ttf"
    quelle.parent.mkdir()
    quelle.write_bytes(b"x" * 10)
    lager = Handlager(tmp_path / "h", lambda: 0)
    alt = lager.holen(quelle, 10)
    alt.write_bytes(b"halb")
    assert lager.holen(quelle, 10).read_bytes() == b"x" * 10        # unvollständig: neu geholt
    lager.stand = "neu"
    os.utime(alt.parent, (0, 0))
    assert lager.holen(quelle, 10) != alt and not alt.exists()      # neuer Stand, und der alte überschreitet die Grenze


async def test_fehlende_ergaenzen(client):
    m = await aendern(client, await anlegen(client), teile=[{"familie": GROTESK}, {"familie": GROSS, "gruppen": ["fehlende"]}])
    assert m["teile"][1]["anzahl"] == 1500 and m["teile"][1]["zeichen"] == [[0x4E00, 0x4E00 + 1499]]


def test_groesse_und_feste_breite(tmp_path):
    schrift(tmp_path / "a.ttf", "A", LATEIN + "".join(map(chr, range(0x21, 0x7F))))
    schrift(tmp_path / "b.ttf", "B", LATEIN)
    halb = TTFont(tmp_path / "b.ttf")
    halb["head"].unitsPerEm = 2000                 # gleiche Umrisse, doppeltes Geviert: halb so groß
    halb.save(tmp_path / "b.ttf")
    a, b = Quelle(tmp_path / "a.ttf"), Quelle(tmp_path / "b.ttf", frozenset(map(ord, "12")))
    assert schriftmischer.angleichung(a, b) == pytest.approx(2)
    f = schriftmischer.bauen(a, [b], ANGABEN)
    g = f.getBestCmap()
    assert f["glyf"][g[ord("1")]].yMax == f["glyf"][g[ord("x")]].yMax == 500
    assert {f["hmtx"][n][0] for n in g.values()} == {500} and f["post"].isFixedPitch
    assert f["name"].getDebugName(0) == "Urheber A\nUrheber B"
    klein = schriftmischer.bauen(a, [Quelle(b.datei, b.zeichen, groesse=1.0)], ANGABEN)
    eins = klein.getBestCmap()[ord("1")]
    assert klein["glyf"][eins].yMax == 250 and klein["hmtx"][eins] == (500, 150)     # mittig in der Zelle


def test_reservierte_namen():
    assert beilagen.reservierte_namen("Copyright 2011 X, with Reserved Font Name 'Foo Sans' and \"Bar\".") == {"Foo Sans", "Bar"}
    assert beilagen.reservierte_namen("mit Reserved Font Names Lato, Lato2.") == {"Lato", "Lato2"}
    assert beilagen.reservierte_namen("Copyright 2020 The Foo Project Authors") == set()
    assert beilagen.traegt("Neue Lato", "Lato") and beilagen.traegt("FooSans", "Foo Sans") and not beilagen.traegt("Platon", "Lato")


def test_eine_lizenz_fuer_das_ganze():
    from app.ablauf.mischdienst import _Beitrag

    def ganzes(*lizenz: str) -> str:
        return lizenzpruefung.fuer_ein_werk(lizenzpruefung.pruefen([_Beitrag(id=str(i), lizenz=k) for i, k in enumerate(lizenz)]))
    assert (ganzes("apache"), ganzes("apache", "ofl"), ganzes("mit", "apache"), ganzes("unbekannt"), ganzes()) == ("apache", "ofl", "apache", "unbekannt", "")
    assert all(k == "unbekannt" or k in ("cc0", "unlicense", "eigen") or v.vorrang for k, v in lizenzen().items())
