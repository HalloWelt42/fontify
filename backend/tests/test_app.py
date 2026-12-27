"""Fontify von außen, über seine Schnittstelle, mit einer kleinen selbst gebauten Sammlung."""

import io
import re
from pathlib import Path

import httpx
import pytest
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables.S_V_G_ import SVGDocument
from hilfe import familie, quellen, sammlung, schrift, warten

from app.ausgabe.webschrift import umwandeln
from app.main import app_bauen
from app.sammlung import nutzung

HAND = "/api/v1/schriften/ofl/testhand"


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FONTIFY_SAMMLUNG_ORDNER", str(sammlung(tmp_path / "sammlung")))
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(quellen))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            c.app = app
            assert {a["zustand"] for a in await warten(c)} == {"fertig"}
            yield c


async def namen(client, **filter_) -> list[str]:
    r = await client.get("/api/v1/schriften", params=filter_)
    assert r.status_code == 200, r.text
    return [t["name"] for t in r.json()["treffer"]]


async def test_liest_beim_ersten_start_von_selbst_ein(client):
    b = (await client.get("/api/v1/bestand")).json()
    assert (b["familien"], b["dateien"], b["ordner_meldung"], b["veraltet"]) == (3, 3, "", False)


async def test_suche_nach_name_art_stimmung_gestalter(client):
    assert (await namen(client, q="test hand"))[0] == "Test Hand"
    assert await namen(client, q="verspielte Handschrift") == ["Test Hand"]
    assert set(await namen(client, q="Muster")) == {"Test Grotesk", "Test Gross"}
    assert await namen(client, q="verspielt Muster") == []


async def test_filter(client):
    assert await namen(client, zeichen="ẞ") == ["Test Grotesk"]
    assert set(await namen(client, kategorie=["handschrift", "serifenlos"])) == {"Test Hand", "Test Grotesk"}
    assert await namen(client, kategorie=["handschrift", "ruhig"]) == []
    for falsch in ({"kategorie": "gibtsnicht"}, {"sortierung": "quer"}):
        assert (await client.get("/api/v1/schriften", params=falsch)).status_code == 422


async def test_sortieren_umkehren_und_springen(client):
    assert await namen(client, sortierung="groesse") == ["Test Gross", "Test Grotesk", "Test Hand"]
    assert await namen(client, sortierung="name", umgekehrt=True) == ["Test Hand", "Test Grotesk", "Test Gross"]
    assert (await client.get("/api/v1/schriften", params={"sortierung": "name"})).json()["sprung"] == {"T": 0}
    assert (await client.get("/api/v1/schriften")).json()["sprung"] == {}


async def test_vorschau_waehlt_den_naechsten_schnitt(client, tmp_path):
    ordner = tmp_path / "sammlung" / "ofl" / "testhand"
    schrift(ordner / "testhand-fett.ttf", "Test Hand Fett", "AB")
    angaben = (ordner / "METADATA.pb").read_text()
    (ordner / "METADATA.pb").write_text(angaben + 'fonts {\n  name: "Test Hand"\n  style: "italic"\n  weight: 700\n  filename: "testhand-fett.ttf"\n}\n')
    await client.post("/api/v1/bestand/einlesen")
    await warten(client)

    async def zeichen(**wunsch) -> int:
        antwort = await client.get("/vorschau/ofl/testhand.woff2", params=wunsch)
        return len(TTFont(io.BytesIO(antwort.content)).getBestCmap())
    assert await zeichen(staerke=400) > 60
    assert await zeichen(staerke=700, kursiv=True) == 2


async def test_tippfehler_bekommt_vorschlag(client):
    assert "Test Grotesk" in (await client.get("/api/v1/schriften", params={"q": "testgrotsek"})).json()["vorschlaege"]


async def test_beliebtheit_und_verbreitung_sind_zweierlei(client):
    assert await namen(client, sortierung="beliebt") == ["Test Grotesk", "Test Hand", "Test Gross"]
    assert await namen(client, sortierung="verbreitet") == ["Test Hand", "Test Grotesk", "Test Gross"]
    gross = (await client.get("/api/v1/schriften/ofl/testgross")).json()
    assert gross["rang"] == {"beliebtheit": None, "verbreitung": None}           # ohne Zahl nichts behaupten
    assert await namen(client, kategorie="sehr-beliebt", sortierung="name") == ["Test Grotesk", "Test Hand"]


async def test_faellt_eine_quelle_aus_bleibt_ihr_stand(client):
    def halb(r: httpx.Request) -> httpx.Response:
        return httpx.Response(500) if str(r.url) == nutzung.ABRUFE else quellen(r)
    client.app.state.dienst._transport = httpx.MockTransport(halb)
    assert (await client.post("/api/v1/bestand/nutzung")).status_code == 201
    auftrag = (await warten(client, "nutzung"))[0]
    assert auftrag["zustand"] == "fertig" and len(auftrag["ergebnis"]["fehler"]) == 1
    assert (await client.get(HAND)).json()["nutzung"] == {"beliebtheit": 10, "verbreitung": 700}


async def test_ausblenden_und_wieder_einblenden(client):
    assert (await client.put(HAND + "/ausgeblendet")).status_code == 204
    assert "Test Hand" not in await namen(client)
    assert await namen(client, ausgeblendet="nur") == ["Test Hand"]
    assert len(await namen(client, ausgeblendet="auch")) == 3
    assert (await client.get("/css/ofl/testhand.css")).status_code == 200        # eingebundene Seiten behalten sie
    assert (await client.post("/api/v1/bestand/einlesen")).status_code == 201
    await warten(client, "einlesen")
    assert "Test Hand" not in await namen(client)
    assert (await client.delete(HAND + "/ausgeblendet")).status_code == 204
    assert "Test Hand" in await namen(client)


async def test_einordnung_von_hand_ueberlebt_einlesen_und_neue_zahlen(client):
    await client.put(HAND + "/kategorien/weihnachten", json={"wert": 90})
    await client.delete(HAND + "/kategorien/verspielt")
    await client.delete(HAND + "/kategorien/sehr-beliebt")
    for weg in ("einlesen", "nutzung"):
        assert (await client.post(f"/api/v1/bestand/{weg}")).status_code == 201
        await warten(client)
        e = {x["kategorie"]: x["herkunft"] for x in (await client.get(HAND)).json()["einordnung"]}
        assert e["weihnachten"] == "hand" and "handschrift" in e and not {"verspielt", "sehr-beliebt"} & e.keys(), weg
    assert (await client.put(HAND + "/kategorien/gibtsnicht", json={"wert": 90})).status_code == 404


async def test_neues_einlesen_misst_nur_neue_dateien(client, tmp_path):
    familie(tmp_path / "sammlung", "testneu", "Test Neu", "SERIF", "Erika Beispiel")
    kaputt = tmp_path / "sammlung" / "ofl" / "testkaputt"
    kaputt.mkdir()
    (kaputt / "kaputt.ttf").write_bytes(b"keine Schrift")
    assert (await client.post("/api/v1/bestand/einlesen")).status_code == 201
    e = (await warten(client, "einlesen"))[0]["ergebnis"]
    assert (e["familien"], e["gemessen"], len(e["fehler"])) == (4, 1, 1)
    assert "Test Neu" in await namen(client)


async def test_ohne_ordner_bleibt_der_index_und_es_gibt_eine_klare_meldung(client, tmp_path):
    (tmp_path / "sammlung").rename(tmp_path / "weg")
    r = await client.post("/api/v1/bestand/einlesen")
    assert r.status_code == 409 and "nicht erreichbar" in r.json()["detail"]
    assert len(await namen(client)) == 3
    assert (await client.get("/datei/ofl/testhand/testhand.ttf")).status_code == 503


async def test_ausliefern(client, tmp_path):
    original = await client.get("/datei/ofl/testhand/testhand.ttf")
    assert original.content == (tmp_path / "sammlung/ofl/testhand/testhand.ttf").read_bytes()
    css = await client.get("/css/ofl/testhand.css")
    assert css.headers["access-control-allow-origin"] == "*" and 'font-family: "Test Hand"' in css.text
    adresse = re.search(r'url\("([^"]+)"\)', css.text)[1]
    web = await client.get(adresse)
    assert web.headers["content-type"] == "font/woff2" and "immutable" in web.headers["cache-control"]
    alt = await client.get(re.sub(r"/[0-9a-f]{10}/", "/0000000000/", adresse))
    assert "immutable" not in alt.headers["cache-control"]
    assert (await client.get("/lizenz/ofl/testhand")).text == "Testlizenz im Wortlaut"
    vorschau = TTFont(io.BytesIO((await client.get("/vorschau/ofl/testgross.woff2", params={"text": "一"})).content))
    assert 0x4E00 in vorschau.getBestCmap() and 0x4E01 not in vorschau.getBestCmap()


async def test_grosse_schrift_kommt_in_stuecken_ohne_luecke_und_mit_lizenz(client, tmp_path):
    css = (await client.get("/css/ofl/testgross.css")).text
    adressen = re.findall(r'url\("([^"]+)"\)', css)
    assert len(adressen) > 2 and css.count("unicode-range") == len(adressen)
    zeichen: list[int] = []
    for a in adressen:
        stueck = TTFont(io.BytesIO((await client.get(a)).content))
        assert stueck["name"].getDebugName(13) == "Testlizenz"
        zeichen += stueck.getBestCmap()
    assert sorted(zeichen) == sorted(TTFont(tmp_path / "sammlung/ofl/testgross/testgross.ttf").getBestCmap())


async def test_nur_bekannte_dateien(client):
    for weg in ("/datei/ofl/testhand/OFL.txt", "/web/ofl/testhand/testhand.ttf/0/gibtsnicht.woff2", "/css/ofl/gibtsnicht.css"):
        assert (await client.get(weg)).status_code == 404, weg
    # Ein Weg nach oben gehört keiner Adresse; ohne gebaute Oberfläche antwortet darauf deren Hinweisseite
    fremd = await client.get("/datei/ofl/testhand/..%2ftestgross%2ftestgross.ttf")
    assert fremd.status_code == 404 or fremd.headers["content-type"].startswith("text/html")


async def test_mit_anmeldung_bleibt_nur_die_auslieferung_offen(tmp_path, monkeypatch):
    monkeypatch.setenv("FONTIFY_ANMELDUNG", "kellerwolke")
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(quellen))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            for weg in ("schriften", "kategorien", "sprachen", "lizenzen", "bestand"):
                assert (await c.get(f"/api/v1/{weg}")).status_code == 401, weg
            assert (await c.post("/api/v1/bestand/einlesen")).status_code == 401
            assert (await c.get("/css/ofl/testhand.css")).status_code == 404         # offen, nur ist noch nichts eingelesen


async def test_neuer_ordner_wird_sofort_eingelesen(tmp_path):
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(quellen))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            assert "noch nicht eingestellt" in (await c.get("/api/v1/bestand")).json()["ordner_meldung"]
            ordner = sammlung(tmp_path / "sammlung")
            await app.state.geruest.einstellungen.aendern({"sammlung_ordner": str(ordner)})
            assert (await warten(c, "einlesen"))[0]["ergebnis"]["familien"] == 3


def test_farbige_schrift_mit_svg_laesst_sich_zuschneiden(tmp_path):
    """Bunte Zeichen als SVG in der Schrift: Ohne lxml scheitert das Zuschneiden, und die Probe bleibt leer."""
    weg = tmp_path / "bunt.ttf"
    schrift(weg, "Bunt", "AB")
    with TTFont(weg) as s:
        s["SVG "] = tabelle = newTable("SVG ")
        glyphe = s.getBestCmap()[ord("A")]
        nummer = s.getGlyphID(glyphe)
        tabelle.docList = [SVGDocument(f'<svg xmlns="http://www.w3.org/2000/svg"><path id="glyph{nummer}" d="M0 0h9v9z"/></svg>', nummer, nummer)]
        s.save(weg)
    umwandeln(weg, tmp_path / "bunt.woff2", (ord("A"),))
    with TTFont(tmp_path / "bunt.woff2") as s:
        assert "<path" in s["SVG "].docList[0].data
