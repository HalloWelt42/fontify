"""Alles Eigene von außen: Favoriten, Themen, eigene Schriften, Pakete, die verbreitete CSS-Adresse und die Einrichtung."""

import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import httpx
import pytest
from fontTools.ttLib import TTFont
from hilfe import LATEIN, quellen, sammlung, schrift, warten

from app.beschaffung import dateien, github
from app.main import app_bauen

HAND, GROTESK = "ofl/testhand", "ofl/testgrotesk"
API = "/api/v1"
OFL = "This Font Software is licensed under the SIL Open Font License, Version 1.1."
SCHRIFTTYP = "font/ttf"


def netz(archiv: bytes = b""):
    """Nutzungszahlen und ein GitHub-Projekt mit einem passenden und einem unpassenden Archiv."""
    def antworten(r: httpx.Request) -> httpx.Response:
        weg = r.url.path
        if r.url.host == "api.github.com":
            if weg == "/repos/Muster/Probe":
                return httpx.Response(200, json={"full_name": "Muster/Probe", "name": "Probe", "default_branch": "main", "license": {"spdx_id": "OFL-1.1"}})
            if weg.endswith("/releases/latest"):
                return httpx.Response(200, json={"tag_name": "v2.1", "assets": [
                    {"name": n, "size": len(archiv), "browser_download_url": f"https://github.test/{n}"} for n in ("webfont-woff.zip", "Probe-2.1.zip", "pruefsumme.txt")]})
            return httpx.Response(404)
        if r.url.host == "github.test":
            return httpx.Response(200, content=archiv)
        return quellen(r)
    return httpx.MockTransport(antworten)


async def _dienst(tmp_path: Path, archiv: bytes = b""):
    app = app_bauen(tmp_path / "daten", transport=netz(archiv))
    async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FONTIFY_SAMMLUNG_ORDNER", str(sammlung(tmp_path / "sammlung")))
    archiv = _zip({"fonts/ttf/Probe.ttf": _schrift(tmp_path, "Probe Eins"), "OFL.txt": b"Wortlaut"})
    async for c in _dienst(tmp_path, archiv):
        await warten(c)
        yield c


def _schrift(ordner: Path, name: str, **mehr) -> bytes:
    datei = ordner / "bau.ttf"
    schrift(datei, name, mehr.pop("zeichen", LATEIN), **mehr)
    return datei.read_bytes()


def _als(inhalt: bytes, art: str) -> bytes:
    f, ziel = TTFont(io.BytesIO(inhalt)), io.BytesIO()
    f.flavor = art
    f.save(ziel)
    return ziel.getvalue()


def _zip(inhalt: dict[str, bytes]) -> bytes:
    ziel = io.BytesIO()
    with zipfile.ZipFile(ziel, "w") as z:
        for name, b in inhalt.items():
            z.writestr(name, b)
    return ziel.getvalue()


async def hoch(client, **dateien_: bytes) -> dict:
    r = await client.post(f"{API}/eigene/dateien", files=[("dateien", (n.replace("__", "."), b, SCHRIFTTYP)) for n, b in dateien_.items()])
    assert r.status_code == 201, r.text
    return r.json()


async def uebernehmen(client, stand: dict, lizenz: str | None = None) -> list[str]:
    r = await client.post(f"{API}/eigene/uebernehmen", json=[{"kennung": s["familie"]["kennung"], "lizenz": lizenz} for s in stand["schriften"]])
    assert r.status_code == 201, r.text
    return [f["kennung"] for f in r.json()]


async def suche(client, **filter_) -> dict:
    r = await client.get(f"{API}/schriften", params=filter_)
    assert r.status_code == 200, r.text
    return r.json()


def offen(antwort: httpx.Response) -> zipfile.ZipFile:
    assert antwort.status_code == 200, antwort.text
    return zipfile.ZipFile(io.BytesIO(antwort.content))


# --- Favoriten & Themen -----------------------------------------------------------------------------------------------

async def test_favoriten_merken_filtern_vergessen(client):
    assert (await client.put(f"{API}/schriften/{HAND}/favorit")).status_code == 204
    e = await suche(client, meine="favorit")
    assert ([t["name"] for t in e["treffer"]], e["treffer"][0]["favorit"], e["je_meine"]) == (["Test Hand"], True, {"favorit": 1, "eigen": 0})
    assert (await client.get(f"{API}/schriften/{HAND}")).json()["favorit"] is True
    await client.delete(f"{API}/schriften/{HAND}/favorit")
    assert (await suche(client, meine="favorit"))["gesamt"] == 0
    assert (await client.put(f"{API}/schriften/ofl/fehlt/favorit")).status_code == 404


async def test_thema_mit_rollen_css_und_paket(client):
    rollen = [{"name": "Überschrift", "familie": HAND, "staerke": 700}, {"name": "Fließtext", "familie": GROTESK, "staerke": 400}]
    t = (await client.post(f"{API}/themen", json={"name": "Mein Buch", "rollen": rollen})).json()
    assert [(r["schriftname"], r["marke"]) for r in t["rollen"]] == [("Test Hand", "ueberschrift"), ("Test Grotesk", "fliesstext")]
    assert (await client.get(f"{API}/schriften/{HAND}")).json()["themen"] == [t["id"]]
    css = (await client.get(t["css"])).text
    assert css.count("@font-face") >= 2 and "--schrift-ueberschrift: 'Test Hand'" in css.replace('"', "'") and "--staerke-ueberschrift: 700;" in css
    with offen(await client.get(f"{API}/themen/{t['id']}/paket")) as z:
        assert {"mein-buch/mein-buch.css", "mein-buch/musterblatt.html", "mein-buch/LIZENZEN.txt", "mein-buch/lizenzen/test-hand.txt"} <= set(z.namelist())
        assert "--schrift-fliesstext" in z.read("mein-buch/mein-buch.css").decode()
    t = (await client.patch(f"{API}/themen/{t['id']}", json={"rollen": rollen[:1]})).json()
    assert (t["name"], len(t["rollen"])) == ("Mein Buch", 1)
    assert (await client.patch(f"{API}/themen/{t['id']}", json={"rollen": [{"name": "X", "familie": "ofl/fehlt"}]})).status_code == 404
    await client.delete(f"{API}/themen/{t['id']}")
    assert (await client.get(f"{API}/themen")).json() == []
    assert (await client.get(t["css"])).status_code == 404


async def test_eigene_farben(client):
    vorher = (await client.get(f"{API}/farben")).json()
    assert (await client.put(f"{API}/farben/123abc")).json() == [*vorher, "#123abc"] == (await client.put(f"{API}/farben/123abc")).json()
    assert (await client.delete(f"{API}/farben/123abc")).json() == vorher
    assert (await client.put(f"{API}/farben/rot")).status_code == 422


async def test_zahlen_einer_gruppe_zaehlen_ohne_ihre_auswahl(client):
    e = await suche(client, kategorie="handschrift")
    assert (e["gesamt"], e["je_kategorie"]["handschrift"], e["je_kategorie"]["serifenlos"]) == (1, 1, 1)


# --- Eigene Schriften -------------------------------------------------------------------------------------------------

async def test_hochladen_pruefen_uebernehmen_loeschen(client, tmp_path):
    stand = await hoch(client, Meine__ttf=_schrift(tmp_path, "Meine Mono", lizenz=OFL), kaputt__ttf=b"nichts")
    [s] = stand["schriften"]
    assert (s["familie"]["name"], s["familie"]["lizenz"], s["familie"]["eigen"]["lizenz_aus"], stand["fehler"]) == ("Meine Mono", "ofl", "datei", ["kaputt.ttf"])
    assert s["bild"]["pfad"].startswith("M") and s["bild"]["breite"] > 0
    assert (await suche(client, meine="eigen"))["gesamt"] == 0, "erst nach der Übernahme im Katalog"
    [k] = await uebernehmen(client, stand)
    assert (await client.get(f"{API}/eigene/bereit")).json()["schriften"] == []
    [t] = (await suche(client, q="Meine Mono", meine="eigen"))["treffer"]
    assert t["eigen"] and "feste-breite" in {x["kategorie"] for x in t["kategorien"]}
    assert "Meine Mono" in (await client.get(f"/css/{k}.css")).text
    await client.put(f"{API}/schriften/{k}/favorit")
    # ein neues Einlesen der Sammlung behält sie
    await client.post(f"{API}/bestand/einlesen")
    await warten(client, "einlesen")
    assert (await suche(client, meine="eigen"))["gesamt"] == 1
    assert (await client.delete(f"{API}/schriften/{k}")).status_code == 204
    assert (await suche(client))["je_meine"] == {"favorit": 0, "eigen": 0}
    assert list((tmp_path / "daten" / "eigene").iterdir()) == []
    assert (await client.delete(f"{API}/schriften/{HAND}")).status_code in (404, 405), "die Sammlung bleibt unberührt"


async def test_lizenz_ohne_angabe_bleibt_sichtbar_und_laesst_sich_setzen(client, tmp_path):
    [k] = await uebernehmen(client, await hoch(client, a__ttf=_schrift(tmp_path, "Ohne Angabe", lizenz="")))
    assert (await client.get(f"{API}/schriften/{k}")).json()["lizenz"]["id"] == "unbekannt"
    assert (await client.patch(f"{API}/schriften/{k}", json={"lizenz": "gibtsnicht"})).status_code == 422
    assert (await client.patch(f"{API}/schriften/{k}", json={"lizenz": "mit"})).status_code == 204
    s = (await client.get(f"{API}/schriften/{k}")).json()
    assert (s["lizenz"]["id"], s["familie"]["eigen"]["lizenz_aus"]) == ("mit", "hand")


async def test_archiv_buendelt_familien_und_nimmt_das_beste_format(client, tmp_path):
    normal = _schrift(tmp_path, "Paket", lizenz=OFL)
    inhalt = {"web/Paket-Regular.woff2": _als(normal, "woff2"), "ttf/Paket-Regular.ttf": normal, "ttf/Paket-Bold.ttf": _schrift(tmp_path, "Paket", art="Bold", staerke=700),
              "ttf/Paket-Schmal.ttf": _schrift(tmp_path, "Paket", breite=3), "../../boese.ttf": _schrift(tmp_path, "Boese"), "liesmich.md": b"x", "OFL.txt": b"Wortlaut"}
    stand = await hoch(client, paket__zip=_zip(inhalt))
    je = {s["familie"]["name"]: [x["datei"] for x in s["familie"]["schnitte"]] for s in stand["schriften"]}
    assert je == {"Boese": ["boese.ttf"], "Paket": ["Paket-Regular.ttf", "Paket-Bold.ttf"], "Paket Condensed": ["Paket-Schmal.ttf"]}
    assert not list(tmp_path.glob("**/boese.ttf")) or all("bereit" in str(p) for p in tmp_path.glob("**/boese.ttf"))
    weg = stand["schriften"][0]["familie"]["kennung"].split("/")[1]
    assert (await client.delete(f"{API}/eigene/bereit/{weg}")).status_code == 204
    assert len((await client.get(f"{API}/eigene/bereit")).json()["schriften"]) == 2


async def test_webschrift_wird_ausgepackt_und_variabel_geht_vor(client, tmp_path):
    variabel, einzeln = _schrift(tmp_path, "Vari", achse=True), _schrift(tmp_path, "Vari", art="Bold", staerke=700)
    stand = await hoch(client, vari__zip=_zip({"a/Vari[wght].woff2": _als(variabel, "woff2"), "b/Vari-Bold.ttf": einzeln}))
    [f] = [s["familie"] for s in stand["schriften"]]
    assert ([s["datei"] for s in f["schnitte"]], f["achsen"][0]["name"]) == (["Vari-wght.ttf"], "wght")


async def test_falsche_lieferungen_werden_erklaert(client):
    for name, inhalt, wort in (("a.zip", b"kein Archiv", "auspacken"), ("b.zip", _zip({"x.txt": b"x"}), "keine lesbare Schrift")):
        r = await client.post(f"{API}/eigene/dateien", files=[("dateien", (name, inhalt, "application/zip"))])
        assert r.status_code == 422 and wort in r.json()["detail"]
    for kennung in ("..", "00000000-0000-0000-0000-000000000000"):
        assert (await client.delete(f"{API}/eigene/bereit/{kennung}")).status_code in (404, 405)


async def test_github_ansehen_laden_uebernehmen(client):
    a = (await client.get(f"{API}/eigene/github", params={"adresse": "https://github.com/Muster/Probe/tree/main"})).json()
    assert (a["version"], a["lizenz"], [d["name"] for d in a["dateien"]]) == ("v2.1", "ofl", ["Probe-2.1.zip", "webfont-woff.zip", github.QUELLARCHIV])
    assert (await client.post(f"{API}/eigene/github", json={"adresse": "Muster/Probe", "datei": "http://boese"})).status_code == 422
    assert (await client.post(f"{API}/eigene/github", json={"adresse": "Muster/Probe", "datei": "Probe-2.1.zip"})).status_code == 201
    [auftrag] = await warten(client, "github")
    assert auftrag["zustand"] == "fertig", auftrag
    stand = (await client.get(f"{API}/eigene/bereit")).json()
    eigen = stand["schriften"][0]["familie"]["eigen"]
    assert (eigen["projekt"], eigen["version"], eigen["lizenz_aus"]) == ("Muster/Probe", "v2.1", "github")
    [k] = await uebernehmen(client, stand)
    assert (await client.get((await client.get(f"{API}/schriften/{k}")).json()["adressen"]["lizenztext"])).text == "Wortlaut"
    assert (await client.get(f"{API}/eigene/github", params={"adresse": "Muster/Fehlt"})).status_code == 422


# --- Pakete & Adressen ------------------------------------------------------------------------------------------------

async def test_paket_mit_zuschnitt_ist_kleiner_und_traegt_die_lizenz(client):
    weg = f"{API}/schriften/{HAND}/paket"
    ganz, klein = [(await client.get(f"{weg}/angaben", params=p)).json() for p in ({}, {"zeichen": "englisch"})]
    assert klein["groesse"] < ganz["groesse"] and klein["original"] == ganz["original"]
    with offen(await client.get(weg, params={"zeichen": "englisch", "dazu": "ß"})) as z:
        [datei] = [n for n in z.namelist() if n.endswith(".woff2")]
        zeichen = TTFont(io.BytesIO(z.read(datei))).getBestCmap()
        assert ord("a") in zeichen and ord("ß") in zeichen and ord("ä") not in zeichen
        assert z.read("test-hand/lizenzen/test-hand.txt").decode() == "Testlizenz im Wortlaut"
        assert "zugeschnitten" in z.read("test-hand/LIZENZEN.txt").decode()
        assert f"schriften/{Path(datei).name}" in z.read("test-hand/test-hand.css").decode()
    with offen(await client.get(weg, params={"art": "komplett"})) as z:
        assert {"test-hand/desktop/testhand.ttf", "test-hand/web/test-hand.css"} <= set(z.namelist())
    assert (await client.get(weg, params={"zeichen": "klingonisch"})).status_code == 422


async def test_variable_schrift_laesst_sich_verengen_und_feststellen(client, tmp_path):
    [k] = await uebernehmen(client, await hoch(client, v__ttf=_schrift(tmp_path, "Vari", achse=True)))
    for staerken, achsen, css in (([400, 700], (400, 700), "font-weight: 400 700"), ([700], None, "font-weight: 700")):
        with offen(await client.get(f"{API}/schriften/{k}/paket", params={"staerke": staerken})) as z:
            f = TTFont(io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith(".woff2")))))
            assert ((f["fvar"].axes[0].minValue, f["fvar"].axes[0].maxValue) if "fvar" in f else None) == achsen
            assert css in z.read("vari/vari.css").decode()


async def test_alle_favoriten_auf_einmal(client):
    assert (await client.get(f"{API}/favoriten/paket")).status_code == 422
    for k in (HAND, GROTESK):
        await client.put(f"{API}/schriften/{k}/favorit")
    with offen(await client.get(f"{API}/favoriten/paket", params={"art": "desktop"})) as z:
        assert {"favoriten/testhand.ttf", "favoriten/testgrotesk.ttf"} <= set(z.namelist())


async def test_verbreitete_adressen(client, tmp_path):
    await uebernehmen(client, await hoch(client, v__ttf=_schrift(tmp_path, "Vari", achse=True)))
    r = await client.get("/css2?family=Vari:wght@300..600&family=test+hand:ital,wght@0,400;1,700&display=block")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/css")
    assert "font-weight: 300 600" in r.text and "Test Hand" in r.text and "font-display: block" in r.text
    assert (await client.get(re.search(r'url\("?(/web/[^")]+)', r.text)[1])).status_code == 200
    assert {"Test Hand", "Test Grotesk"} <= set(re.findall(r"font-family: [\"']([^\"']+)", (await client.get("/css?family=Test+Hand:400,700i|Test+Grotesk")).text))
    for falsch in ("/css2?family=Fehlt", "/css2?family=Vari:wght@fett", "/css2?family=Vari:ital,wght@1", "/css?family=Vari:schraeg"):
        assert (await client.get(falsch)).status_code == 400, falsch
    e = await suche(client, q="https://fonts.example/css2?family=Test+Grotesk:wght@400&display=swap")
    assert e["treffer"][0]["name"] == "Test Grotesk"


def test_lizenz_aus_der_datei():
    assert [dateien.lizenz_erkennen(t) for t in (OFL, "Apache License 2.0", "http://scripts.sil.org/OFL", "Alle Rechte vorbehalten")] == ["ofl", "apache", "ofl", ""]


# --- Einrichtung ohne vorhandenen Ordner ------------------------------------------------------------------------------

async def test_ohne_sammlung_nutzbar(tmp_path, monkeypatch):
    monkeypatch.delenv("FONTIFY_SAMMLUNG_ORDNER", raising=False)
    async for c in _dienst(tmp_path):
        [k] = await uebernehmen(c, await hoch(c, a__ttf=_schrift(tmp_path, "Allein")))
        assert [t["kennung"] for t in (await suche(c, q="allein"))["treffer"]] == [k]
        assert (await c.get(f"/css/{k}.css")).status_code == 200


@pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt")
async def test_sammlung_holen(tmp_path, monkeypatch):
    monkeypatch.delenv("FONTIFY_SAMMLUNG_ORDNER", raising=False)
    quelle = sammlung(tmp_path / "quelle")
    git = ["git", "-C", str(quelle), "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false"]
    for befehl in (["init", "-q"], ["add", "."], ["commit", "-qm", "Stand"]):
        subprocess.run([*git, *befehl], check=True)
    from app.beschaffung import klon
    echt = klon.holen
    monkeypatch.setattr(klon, "holen", lambda _q, ziel, melden: echt(quelle.as_uri(), ziel, melden))
    async for c in _dienst(tmp_path):
        assert (await c.post(f"{API}/sammlung")).status_code == 201
        [a] = await warten(c, "sammlung")
        assert a["zustand"] == "fertig", a
        await warten(c, "einlesen")
        b = (await c.get(f"{API}/bestand")).json()
        assert (b["familien"], b["ordner"]) == (3, str(tmp_path / "daten" / "sammlung")), json.dumps(b)
