"""Updates gegen eine nachgestellte Quelle mit Git und die MCP-Werkzeuge, beides von außen über die Schnittstelle."""

import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fontTools.ttLib import TTFont
from hilfe import LATEIN, familie, quellen, sammlung, schrift, warten

from app.beschaffung.klon import KlonFehler, erneuern
from app.main import app_bauen

HAND, GROTESK, NEU = "ofl/testhand", "ofl/testgrotesk", "ofl/testneu"


def g(ordner: Path, *was: str) -> str:
    return subprocess.run(["git", "-C", str(ordner), "-c", "user.name=t", "-c", "user.email=t@example.org", *was], check=True, capture_output=True, text=True).stdout.strip()


def festschreiben(ordner: Path) -> str:
    g(ordner, "add", "-A")
    g(ordner, "commit", "-qm", "Stand")
    return g(ordner, "rev-parse", "HEAD")


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    quelle, klon = sammlung(tmp_path / "quelle"), tmp_path / "klon"
    g(quelle, "init", "-q", "-b", "main")
    for schluessel in ("uploadpack.allowFilter", "uploadpack.allowAnySHA1InWant"):
        g(quelle, "config", schluessel, "true")
    festschreiben(quelle)
    subprocess.run(["git", "clone", "-q", "--depth", "1", quelle.as_uri(), str(klon)], check=True)
    monkeypatch.setenv("FONTIFY_SAMMLUNG_ORDNER", str(klon))
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(quellen))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            await warten(c)
            app.state.geruest.einstellungen.stand.sammlung_quelle = quelle.as_uri()
            c.quelle, c.klon, c.app = quelle, klon, app
            yield c


def neuer_stand(quelle: Path) -> str:
    """Test Hand verliert das ß, bekommt ẞ und ein anderes A; Test Neu kommt dazu, Test Gross geht."""
    datei = quelle / HAND / "testhand.ttf"
    schrift(datei, "Test Hand", LATEIN.replace("ß", "") + "ẞ")
    f = TTFont(datei)
    f["glyf"]["z65"].coordinates[0] = (90, 0)
    f["hmtx"]["z66"] = (700, 50)
    f.save(datei)
    familie(quelle, "testneu", "Test Neu", "SERIF", "Nina Neu")
    (quelle / NEU / "bild.png").write_bytes(b"x")
    (quelle / GROTESK / "DESCRIPTION.en_us.html").write_text("<p>Calm</p>")
    for d in (quelle / "ofl" / "testgross").iterdir():
        d.unlink()
    return festschreiben(quelle)


async def nachgesehen(client) -> dict:
    assert (await client.post("/api/v1/updates/nachsehen")).status_code == 201
    assert {a["zustand"] for a in await warten(client, "updates_nachsehen")} == {"fertig"}
    return (await client.get("/api/v1/updates")).json()


async def test_ohne_neues_gibt_es_nichts_zu_tun(client):
    u = await nachgesehen(client)
    assert (u["moeglich"], u["wartet"], u["familien"], u["anzahl"], u["meldung"]) == (True, False, [], 0, "")
    assert (await client.post("/api/v1/updates/uebernehmen")).status_code == 409


async def test_zeigt_neuerungen_ohne_die_sammlung_anzufassen(client):
    vorher = g(client.klon, "rev-parse", "HEAD")
    neuer_stand(client.quelle)
    await client.put(f"/api/v1/schriften/{HAND}/favorit")
    t = (await client.post("/api/v1/themen", json={"name": "Haus", "rollen": [{"name": "Text", "familie": HAND}]})).json()
    u = await nachgesehen(client)
    je = {f["kennung"]: f for f in u["familien"]}
    assert {k: f["art"] for k, f in je.items()} == {HAND: "geaendert", GROTESK: "geaendert", NEU: "neu", "ofl/testgross": "entfaellt"}
    assert (je[HAND]["schriftdateien"], je[GROTESK]["schriftdateien"], u["anzahl"]) == (True, False, 4)
    assert je[HAND]["benutzt"] == [{"art": "favorit", "id": "", "name": ""}, {"art": "thema", "id": t["id"], "name": "Haus"}]

    blick = (await client.get(f"/api/v1/updates/{HAND}")).json()
    v = blick["schnitte"][0]["unterschied"]
    assert (v["anders"], v["breite"], v["neu"], v["weg"]) == ([ord("A")], [ord("B")], [ord("ẞ")], [ord("ß")])
    neu = (await client.get(f"/api/v1/updates/{NEU}")).json()
    assert (neu["gestalter"], neu["schnitte"][0]["neu"], neu["lizenz_neu"]) == ("Nina Neu", True, "ofl")
    assert (await client.get("/api/v1/updates/ofl/testgross")).json()["neuerung"]["art"] == "entfaellt"
    assert (await client.get(f"/neuerung/{NEU}.woff2")).status_code == 200
    assert (await client.get("/neuerung/ofl/gibtsnicht.woff2")).status_code == 404
    assert g(client.klon, "rev-parse", "HEAD") == vorher and g(client.klon, "status", "--porcelain") == ""


async def test_uebernehmen_und_eine_schrift_behalten(client):
    alt = (await client.get(f"/datei/{HAND}/testhand.ttf")).content
    neu = neuer_stand(client.quelle)
    await nachgesehen(client)
    assert (await client.put(f"/api/v1/updates/{HAND}/festgehalten")).status_code == 204
    assert (await client.post("/api/v1/updates/uebernehmen")).status_code == 201
    assert {a["zustand"] for a in await warten(client)} == {"fertig"}
    assert g(client.klon, "rev-parse", "HEAD") == neu and g(client.klon, "status", "--porcelain") == ""
    namen = {t["name"] for t in (await client.get("/api/v1/schriften")).json()["treffer"]}
    assert namen == {"Test Hand", "Test Grotesk", "Test Neu"}
    # die festgehaltene ist überall die alte, die Seite Updates zeigt sie weiter an, ohne sie zu zählen
    assert (await client.get(f"/datei/{HAND}/testhand.ttf")).content == alt
    u = (await client.get("/api/v1/updates")).json()
    assert [(f["kennung"], f["festgehalten"], f["uebernommen"]) for f in u["familien"]] == [(HAND, True, True)] and (u["anzahl"], u["wartet"]) == (0, False)
    assert (await client.get(f"/api/v1/updates/{HAND}")).json()["schnitte"][0]["unterschied"]["anders"] == [ord("A")]
    # losgelassen folgt sie wieder der Sammlung
    assert (await client.delete(f"/api/v1/updates/{HAND}/festgehalten")).json()["art"] == "einlesen"
    await warten(client)
    assert (await client.get(f"/datei/{HAND}/testhand.ttf")).content != alt
    assert (await client.get("/api/v1/updates")).json()["familien"] == []


async def test_entfallene_schrift_bleibt_nur_festgehalten(client):
    gross = "ofl/testgross"
    neuer_stand(client.quelle)
    await nachgesehen(client)
    await client.put(f"/api/v1/updates/{gross}/festgehalten")
    await client.post("/api/v1/updates/uebernehmen")
    await warten(client)
    assert (await client.get(f"/api/v1/schriften/{gross}")).status_code == 200
    f, = (await client.get("/api/v1/updates")).json()["familien"]
    assert (f["kennung"], f["art"], f["uebernommen"]) == (gross, "entfaellt", True)
    assert (await client.get(f"/api/v1/updates/{gross}")).json()["neuerung"]["art"] == "entfaellt"
    assert (await client.delete(f"/api/v1/updates/{gross}/festgehalten")).json()["art"] == "einlesen"
    await warten(client)
    assert (await client.get(f"/api/v1/schriften/{gross}")).status_code == 404


async def test_festhalten_und_loslassen_vor_dem_update_aendert_nichts(client):
    neuer_stand(client.quelle)
    await nachgesehen(client)
    await client.put(f"/api/v1/updates/{HAND}/festgehalten")
    assert (await client.delete(f"/api/v1/updates/{HAND}/festgehalten")).json() is None
    assert (await client.put("/api/v1/updates/ofl/gibtsnicht/festgehalten")).status_code == 404


async def test_von_hand_veraendertes_wird_nie_ueberschrieben(client):
    neuer_stand(client.quelle)
    await nachgesehen(client)
    (client.klon / HAND / "OFL.txt").write_text("bleibt")              # nicht Teil des Updates: stört nicht
    (client.klon / HAND / "testhand.ttf").write_bytes(b"von Hand")
    vorher = g(client.klon, "rev-parse", "HEAD")
    await client.post("/api/v1/updates/uebernehmen")
    assert (await warten(client, "update"))[0]["zustand"] == "fehler"
    assert (client.klon / HAND / "testhand.ttf").read_bytes() == b"von Hand"
    assert g(client.klon, "rev-parse", "HEAD") == vorher and not (client.klon / NEU).exists()
    assert (await client.get("/api/v1/updates")).json()["wartet"]


async def test_abbruch_mitten_im_schreiben_laesst_sich_fortsetzen(client):
    neu = neuer_stand(client.quelle)
    pfade = g(client.klon, "ls-files").splitlines()

    async def still(_a, _m): ...

    async def abbruch():
        raise KlonFehler("Strom weg")
    with pytest.raises(KlonFehler):
        await erneuern(client.klon, client.quelle.as_uri(), neu, pfade, still, abbruch)
    (client.klon / HAND / "testhand.ttf").write_bytes(b"halb")
    (client.klon / NEU).mkdir()
    (client.klon / NEU / "testneu.ttf").write_bytes(b"halb")

    async def nichts(): ...
    await erneuern(client.klon, client.quelle.as_uri(), neu, pfade, still, nichts, fortsetzen=True)
    assert g(client.klon, "rev-parse", "HEAD") == neu and g(client.klon, "status", "--porcelain") == ""


async def test_quelle_antwortet_nicht(client):
    client.app.state.geruest.einstellungen.stand.sammlung_quelle = "file:///gibt/es/nicht"
    await client.post("/api/v1/updates/nachsehen")
    assert (await warten(client, "updates_nachsehen"))[0]["zustand"] == "fehler"
    assert (await client.get("/api/v1/updates")).json()["meldung"]


async def test_zeitplan(client):
    updates, jetzt = client.app.state.updates, datetime.now(UTC)
    assert updates.faellig(jetzt)                                       # noch nie nachgesehen
    await nachgesehen(client)
    assert not updates.faellig(jetzt + timedelta(days=6)) and updates.faellig(jetzt + timedelta(days=8))
    updates.geruest.einstellungen.stand.updates_nachsehen = "aus"
    assert not updates.faellig(jetzt + timedelta(days=800))


def test_vergleich_findet_aenderungen_zwischen_den_enden(tmp_path: Path):
    """Bei verstellbarer Stärke können beide Enden gleich sein und nur die Mitte anders (so bei einer echten Schrift gesehen)."""
    from fontTools.ttLib.tables.TupleVariation import TupleVariation

    from app.sammlung.unterschied import vergleichen
    alt, neu = tmp_path / "alt.ttf", tmp_path / "neu.ttf"
    schrift(alt, "Test", LATEIN, achse=True)
    f = TTFont(alt)
    punkte = len(f["glyf"]["z65"].coordinates) + 4
    f["gvar"].variations["z65"] = [TupleVariation({"wght": (0, .375, 1)}, [(40, 0)] * (punkte - 4) + [(0, 0)] * 4)]
    f.save(neu)
    u = vergleichen(alt, neu)
    assert (u.anders, u.breite, u.staerke) == ([ord("A")], [], 650)


# --- MCP ----------------------------------------------------------------------------------------------------------------


async def ruf(client, werkzeug: str, /, **angaben) -> str:
    r = (await client.post("/api/v1/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": werkzeug, "arguments": angaben}})).json()
    return r["result"]["content"][0]["text"]


async def test_mcp_kennt_nur_erlaubtes(client):
    r = (await client.post("/api/v1/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})).json()
    assert {w["name"] for w in r["result"]["tools"]} == {"schriften_suchen", "schrift_kategorien", "schrift", "schrift_merken", "themen", "thema_anlegen",
                                                         "thema_aendern", "symbole_suchen", "symbol"}


async def test_mcp_schriften_und_themen(client):
    assert f"Test Hand [{HAND}]" in await ruf(client, "schriften_suchen", suche="verspielte Handschrift")
    assert "handschrift (" in await ruf(client, "schrift_kategorien")
    assert f"/css/{HAND}.css" in await ruf(client, "schrift", schrift="Test Hand")
    assert "Favorit" in await ruf(client, "schrift_merken", schrift=HAND)
    assert "Test Hand" in await ruf(client, "schriften_suchen", nur_favoriten=True)
    angelegt = await ruf(client, "thema_anlegen", name="Buch", rollen=[{"name": "Überschrift", "familie": "Test Hand", "staerke": 700}])
    kennung = (await client.get("/api/v1/themen")).json()[0]["id"]
    assert kennung in angelegt and "Buch" in await ruf(client, "themen")
    assert "Heft" in await ruf(client, "thema_aendern", thema=kennung, name="Heft")
    assert (await client.get("/api/v1/themen")).json()[0]["rollen"][0]["familie"] == HAND
    for name, angaben in (("schrift", {"schrift": "Gibtsnicht"}), ("symbol", {"symbol": "lucide:house"}), ("schriften_suchen", {"kategorien": ["quatsch"]}),
                          ("thema_aendern", {"thema": "x"})):
        assert (await ruf(client, name, **angaben)).startswith("Nicht gefunden")
    assert await ruf(client, "symbole_suchen", suche="Haus") == "Kein Symbol gefunden."


async def test_andere_apps_lesen_merken_und_pflegen_themen_sonst_nichts(client, monkeypatch):
    from appkern.anmeldung import Konto
    anmeldung = client.app.state.geruest.anmeldung
    echt = anmeldung.pruefen

    async def als_app(token):
        konto = await echt(token)
        return konto.model_copy(update={"app": "probe"}) if isinstance(konto, Konto) else konto
    monkeypatch.setattr(anmeldung, "pruefen", als_app)
    assert (await client.get("/api/v1/schriften")).status_code == 200
    assert (await client.put(f"/api/v1/schriften/{HAND}/favorit")).status_code == 204
    t = (await client.post("/api/v1/themen", json={"name": "Haus"})).json()
    assert (await client.patch(f"/api/v1/themen/{t['id']}", json={"name": "Hof"})).status_code == 200
    for methode, weg in (("DELETE", f"/themen/{t['id']}"), ("POST", "/updates/nachsehen"), ("POST", "/updates/uebernehmen"), ("PUT", f"/updates/{HAND}/festgehalten"),
                         ("POST", "/bestand/einlesen"), ("POST", "/eigene/github"), ("PUT", f"/schriften/{HAND}/ausgeblendet"), ("POST", "/symbolpaket"), ("POST", "/mischungen")):
        assert (await client.request(methode, f"/api/v1{weg}", json={})).status_code == 403, weg
