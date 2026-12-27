"""Symbole und Werkstatt von außen, mit einem kleinen nachgebauten Symbolpaket."""

import base64
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

import httpx
import pytest
from fontTools.ttLib import TTFont
from hilfe import warten

from app.main import app_bauen
from app.symbole import paket

LINIE = '<path fill="none" stroke="currentColor" stroke-width="2" d="M4 12h16"/>'
FLAECHE = '<path fill="currentColor" d="M4 4h16v16H4z"/>'
BUNT = '<path fill="#fcc21b" d="M4 4h16v16H4z"/><path fill="#a00" d="M8 8h8v8H8z"/>'
EIGEN = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>'


def _set(kennung: str, spdx: str, icons: dict[str, str], **info) -> dict:
    return {"prefix": kennung, "width": 24, "height": 24, "icons": {k: {"body": b} for k, b in icons.items()},
            "aliases": {"wohnhaus": {"parent": "home"}} if "home" in icons else {},
            "info": {"name": kennung.title(), "author": {"name": f"Urheber {kennung}", "url": "https://example.org"},
                     "license": {"title": spdx, "spdx": spdx}, "height": 24, "category": "UI 24px", "palette": False, **info}}


SETS = [_set("lucide", "ISC", {"home": LINIE, "home-plus": LINIE, "piggy-bank": LINIE}, tags=["Uses Stroke"]),
        _set("mdi", "Apache-2.0", {"home": FLAECHE, "boese": '<script>alert(1)</script>'}),
        _set("frei", "CC-BY-SA-4.0", {"home": FLAECHE, "herz": FLAECHE}),
        _set("gnu", "GPL-2.0-only", {"home": FLAECHE}),
        _set("noto", "OFL-1.1", {"home": BUNT}, palette=True, category="Emoji"),
        _set("marke", "MIT", {"haus": FLAECHE}, category="Logos"),
        _set("geheim", "Unbekannt-1.0", {"home": FLAECHE})]


def _archiv() -> bytes:
    ziel = io.BytesIO()
    with tarfile.open(fileobj=ziel, mode="w:gz") as t:
        for s in SETS:
            daten = json.dumps(s).encode()
            eintrag = tarfile.TarInfo(f"package/json/{s['prefix']}.json")
            eintrag.size = len(daten)
            t.addfile(eintrag, io.BytesIO(daten))
    return ziel.getvalue()


ARCHIV = _archiv()
SUMME = "sha512-" + base64.b64encode(hashlib.sha512(ARCHIV).digest()).decode()


def quelle(summe: str = SUMME) -> httpx.MockTransport:
    def antworten(request: httpx.Request) -> httpx.Response:
        if str(request.url) == paket.VERZEICHNIS:
            return httpx.Response(200, json={"version": "1.0.0", "dist": {"tarball": "https://example.org/p.tgz", "integrity": summe}})
        return httpx.Response(200, content=ARCHIV) if request.url.path == "/p.tgz" else httpx.Response(404)
    return httpx.MockTransport(antworten)


async def _dienst(tmp_path: Path, summe: str = SUMME):
    app = app_bauen(tmp_path / "daten", transport=quelle(summe))
    async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.post("/api/v1/symbolpaket")).status_code == 201
        c.auftrag = (await warten(c, "symbolpaket"))[0]
        yield c


@pytest.fixture
async def client(tmp_path: Path):
    async for c in _dienst(tmp_path):
        assert c.auftrag["zustand"] == "fertig", c.auftrag
        yield c


@pytest.fixture
async def satz(client) -> str:
    return (await client.post("/api/v1/schriftsaetze", json={"name": "Haus & Hof"})).json()["id"]


async def suchen(client, **anfrage) -> list[str]:
    r = await client.get("/api/v1/symbole", params=anfrage)
    assert r.status_code == 200, r.text
    return [f"{t['satz']}:{t['name']}" for t in r.json()["treffer"]]


async def aufnehmen(client, satz: str, *symbole: str) -> dict:
    r = await client.post(f"/api/v1/schriftsaetze/{satz}/zeichen", json={"symbole": symbole})
    assert r.status_code == 201, r.text
    return r.json()


async def test_paket_wird_eingelesen(client):
    assert (await client.get("/api/v1/symbolpaket")).json() == {"fassung": "1.0.0", "sets": 6, "symbole": 9}
    sets = {s["kennung"]: s for s in (await client.get("/api/v1/symbolsets")).json()["sets"]}
    assert "geheim" not in sets, "ohne bekannte Lizenz bleibt ein Set draußen"
    assert (sets["lucide"]["stil"], sets["mdi"]["stil"], sets["noto"]["stil"], sets["noto"]["gruppe"]) == ("linie", "flaeche", "bunt", "emoji")
    assert sets["mdi"]["anzahl"] == 1, "Skripte im Bild werden abgelehnt"


async def test_beschaedigtes_paket_wird_abgelehnt(tmp_path):
    async for c in _dienst(tmp_path, "sha512-falsch"):
        assert c.auftrag["zustand"] == "fehler"
        assert (await c.get("/api/v1/symbolpaket")).json()["symbole"] == 0


async def test_suche_gemeinsam_und_je_set(client):
    assert await suchen(client, q="home") == ["lucide:home", "mdi:home", "noto:home", "frei:home", "gnu:home", "lucide:home-plus"]
    assert await suchen(client, q="haus", satz=["mdi"]) == ["mdi:home"]
    # die Marke "Haus" steht hinter allen Symbolen, die ein Haus zeigen
    assert (await suchen(client, q="haus"))[-2:] == ["marke:haus", "lucide:home-plus"]
    assert await suchen(client, q="sparschwein") == ["lucide:piggy-bank"]
    assert await suchen(client, q="wohnhaus", stil=["linie"]) == ["lucide:home"]
    assert await suchen(client, q="home", lizenz=["ofl", "gpl2"]) == ["noto:home", "gnu:home"]
    assert await suchen(client, q='"* OR (') == []
    assert await suchen(client, q="home", ab=4, anzahl=1) == ["gnu:home"]


async def test_set_ausschalten(client):
    assert (await client.put("/api/v1/symbolsets/mdi/aus")).status_code == 204
    assert "mdi:home" not in await suchen(client, q="home")
    assert await suchen(client, q="home", satz=["mdi"]) == ["mdi:home"]
    await client.delete("/api/v1/symbolsets/mdi/aus")
    assert "mdi:home" in await suchen(client, q="home")


async def test_symbol_ueber_eine_adresse(client):
    r = await client.get("/symbol/lucide/home.svg", params={"farbe": "ff0000", "groesse": 48})
    assert r.headers["content-type"] == "image/svg+xml" and "default-src 'none'" in r.headers["content-security-policy"]
    assert 'color="#ff0000"' in r.text and 'width="48"' in r.text
    assert (await client.get("/symbol/lucide/home.svg", params={"farbe": '"><x'})).status_code == 422
    assert (await client.get("/symbol/lucide/fehlt.svg")).status_code == 404


async def test_iconfont_aus_drei_sets_und_eigenem_svg(client, satz):
    await aufnehmen(client, satz, "lucide:home", "mdi:home", "noto:home")
    r = await client.post(f"/api/v1/schriftsaetze/{satz}/svg", json={"name": "Mein Kreis", "svg": EIGEN})
    assert r.status_code == 201, r.text
    zeichen = r.json()["zeichen"]
    assert [(z["name"], z["zeichen"]) for z in zeichen] == [("home", 0xE001), ("home-2", 0xE002), ("home-3", 0xE003), ("mein-kreis", 0xE004)]
    p = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/v1/schriftsaetze/{satz}/paket")).content))
    assert {"haus-hof/haus-hof.woff2", "haus-hof/haus-hof.ttf", "haus-hof/haus-hof.css", "haus-hof/musterblatt.html", "haus-hof/LIZENZEN.txt",
            "haus-hof/lizenzen/OFL-1.1.txt", "haus-hof/lizenzen/Apache-2.0.txt", "haus-hof/lizenzen/ISC.txt"} == set(p.namelist())
    font = TTFont(io.BytesIO(p.read("haus-hof/haus-hof.woff2")))
    assert sorted(font.getBestCmap()) == [0xE001, 0xE002, 0xE003, 0xE004]
    assert set(font["COLR"].ColorLayers) == {"uniE003"}, "nur das bunte Symbol trägt eigene Farben"
    # 16 mal 2 Rasterpunkte Linie: 800 mal 100 Einheiten, mittig auf halber Höhe
    g = font["glyf"]["uniE001"]
    assert (g.xMin, g.xMax, g.yMin, g.yMax) == (200, 1000, 400, 500)
    liste = p.read("haus-hof/LIZENZEN.txt").decode()
    assert "als Ganzes unter SIL Open Font License 1.1" in liste and "Urheber: Urheber mdi" in liste


async def test_iconfont_ueber_adresse(client, satz):
    assert (await client.get(f"/iconfont/{satz}/haus-hof.css")).status_code == 404
    s = await aufnehmen(client, satz, "lucide:home")
    css = (await client.get(s["css"])).text
    assert '.haus-hof-home::before { content: "\\e001"; }' in css
    r = await client.get(css.split('url("')[1].split('"')[0])
    assert r.headers["cache-control"].endswith("immutable") and TTFont(io.BytesIO(r.content)).getBestCmap() == {0xE001: "uniE001"}


async def test_bearbeiten(client, satz):
    z = (await aufnehmen(client, satz, "lucide:home"))["zeichen"][0]
    weg = f"/api/v1/schriftsaetze/{satz}/zeichen/{z['id']}"
    assert z["linie"] == 2

    async def kasten(**bearbeitung) -> tuple[int, int, int, int]:
        r = await client.patch(weg, json={"bearbeitung": bearbeitung})
        assert r.status_code == 200, r.text
        p = await client.get(f"/api/v1/schriftsaetze/{satz}/paket")
        g = TTFont(io.BytesIO(zipfile.ZipFile(io.BytesIO(p.content)).read("haus-hof/haus-hof.ttf")))["glyf"]["uniE001"]
        return g.xMin, g.xMax, g.yMin, g.yMax
    assert await kasten(linie=4) == (200, 1000, 350, 550)
    assert await kasten(drehung=90) == (550, 650, 50, 850)
    assert await kasten(groesse=12) == (400, 800, 425, 475)
    r = await client.patch(weg, json={"bearbeitung": {"farbe": "#12a67c"}, "name": "Zu Hause", "suchworte": "Heim"})
    assert 'fill="#12a67c"' in r.json()["zeichen"][0]["bild"] and r.json()["zeichen"][0]["name"] == "zu-hause"
    for falsch in ({"farbe": "red"}, {"drehung": 45}, {"groesse": 900}, {"unbekannt": 1}):
        assert (await client.patch(weg, json={"bearbeitung": falsch})).status_code == 422


async def test_ausgepackte_dateien_sind_fuer_den_webserver_lesbar(client, satz):
    await aufnehmen(client, satz, "lucide:home")
    archiv = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/v1/schriftsaetze/{satz}/paket")).content))
    assert {e.external_attr >> 16 for e in archiv.infolist()} == {0o644}


async def test_stelle_wird_nie_neu_vergeben(client, satz):
    z = (await aufnehmen(client, satz, "lucide:home", "mdi:home"))["zeichen"]
    await client.delete(f"/api/v1/schriftsaetze/{satz}/zeichen/{z[1]['id']}")
    assert [x["zeichen"] for x in (await aufnehmen(client, satz, "gnu:home"))["zeichen"]] == [0xE001, 0xE003]
    assert len((await aufnehmen(client, satz, "gnu:home"))["zeichen"]) == 2, "kein Symbol doppelt"


async def test_unvertraegliche_lizenzen_und_ersatz(client, satz):
    p = (await aufnehmen(client, satz, "lucide:home", "mdi:home"))["pruefung"]
    assert (p["lizenz"], p["konflikte"]) == ("", [])
    s = await aufnehmen(client, satz, "frei:home", "frei:herz", "gnu:home")
    p = s["pruefung"]
    assert p["lizenz"] == "cc-by-sa-4" and [k["lizenz"] for k in p["konflikte"]] == ["gpl2"]
    e = (await client.get(f"/api/v1/schriftsaetze/{satz}/ersatz")).json()
    assert [v["satz"] for v in e[0]["vorschlaege"]] == ["lucide", "mdi", "frei"]
    r = await client.put(f"/api/v1/schriftsaetze/{satz}/zeichen/{e[0]['zeichen']}/symbol", json={"symbol": "mdi:home"})
    assert r.json()["pruefung"]["konflikte"] == []


@pytest.mark.parametrize(("svg", "meldung"), [
    ("kein svg", "kein lesbares SVG"),
    ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><text>A</text></svg>', "Text"),
    ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><image href="data:,"/></svg>', "Pixelbild"),
    ('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0h9v9z"/></svg>', "viewBox"),
    ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"/>', "nichts zu sehen"),
    ('<!DOCTYPE x [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"/>', "ENTITY"),
    ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://www.w3.org/1999/xlink" viewBox="0 0 9 9"><g id="a"><use x:href="#a"/></g></svg>',
     "tief verschachtelt")])
async def test_unbrauchbares_svg_sagt_warum(client, satz, svg, meldung):
    r = await client.post(f"/api/v1/schriftsaetze/{satz}/svg", json={"name": "x", "svg": svg})
    assert r.status_code == 422 and meldung in r.json()["detail"]


async def test_skript_im_svg_kommt_nirgends_wieder_heraus(client, satz):
    boese = EIGEN.replace("<circle", '<script>alert(1)</script><circle onclick="alert(2)"')
    s = (await client.post(f"/api/v1/schriftsaetze/{satz}/svg", json={"name": "x", "svg": boese})).json()
    assert "alert" not in json.dumps(s) and s["zeichen"][0]["bild"].count("<path") == 1


async def test_sprite_und_svg_paket(client, satz):
    await aufnehmen(client, satz, "lucide:home", "noto:home")
    p = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/v1/schriftsaetze/{satz}/paket", params={"art": "sprite"})).content))
    assert p.read("haus-hof/haus-hof.svg").decode().count("<symbol id=") == 2
    p = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/v1/schriftsaetze/{satz}/paket", params={"art": "svg"})).content))
    assert {"haus-hof/svg/home.svg", "haus-hof/svg/home-2.svg", "haus-hof/LIZENZEN.txt"} <= set(p.namelist())


async def test_umbenennen_und_loeschen(client, satz):
    r = await client.patch(f"/api/v1/schriftsaetze/{satz}", json={"name": "Garten", "vorsilbe": "Grün"})
    assert (r.json()["name"], r.json()["vorsilbe"]) == ("Garten", "gruen")
    zweiter = (await client.post("/api/v1/schriftsaetze", json={"name": "Grün"})).json()
    assert zweiter["vorsilbe"] == "gruen-2"
    assert (await client.patch(f"/api/v1/schriftsaetze/{zweiter['id']}", json={"name": "x", "vorsilbe": "gruen"})).status_code == 422
    assert (await client.delete(f"/api/v1/schriftsaetze/{satz}")).status_code == 204
    assert (await client.get(f"/api/v1/schriftsaetze/{satz}")).status_code == 404
