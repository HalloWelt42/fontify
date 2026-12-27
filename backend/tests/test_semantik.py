"""Semantische Suche und Übersetzung von außen, mit einer nachgestellten Leitstelle."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from hilfe import quellen, sammlung, warten
from test_symbole import quelle

from app.ablauf import semantikdienst
from app.main import app_bauen
from app.sinn.naehe import Raum, packen
from app.sinn.regeln import sinnregeln

LEITSTELLE = "https://leitstelle.test"
SINN = {"notgroschen": 0, "piggy": 0, "wohnen": 1, "home": 1, "krakelig": 2, "handschrift": 2, "smile": 3}
ERFUNDEN = 7                                 # diese Richtung steht für alles ohne bekannten Sinn


class Leitstelle:
    """Gleicher Sinn, gleiche Richtung. Zählt mit, was sie rechnen musste."""

    def __init__(self) -> None:
        self.eingebettet: list[str] = []
        self.gefragt: list[str] = []
        self.antwort: dict | str = {"begriffe": ["home", "piggy bank"], "kategorien": ["handschrift"]}
        self.weg = False
        self.haengt = False

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != "leitstelle.test":
            antwort = quelle().handler(request) if "registry" in str(request.url) or request.url.path == "/p.tgz" else quellen(request)
            return antwort
        if self.weg:
            return httpx.Response(502, json={"error": {"code": "dienst_fehler", "message": "kaputt"}})
        if self.haengt:
            await asyncio.sleep(60)
        if request.url.path.endswith("/embeddings"):
            texte = json.loads(request.content)["input"]
            self.eingebettet += texte
            return httpx.Response(200, json={"model": "m", "data": [{"index": i, "embedding": self._richtung(t)} for i, t in enumerate(texte)]})
        if request.url.path.endswith("/chat/completions"):
            koerper = json.loads(request.content)
            self.gefragt.append(koerper["messages"][-1]["content"])
            text = self.antwort if isinstance(self.antwort, str) else json.dumps(self.antwort)
            return httpx.Response(200, json={"choices": [{"message": {"content": text}, "finish_reason": "stop"}]})
        return httpx.Response(200, json={"data": []})

    @staticmethod
    def _richtung(text: str) -> list[float]:
        v = [0.0] * 8
        for wort, achse in SINN.items():
            if wort in text.casefold():
                v[achse] = 1.0
        if not any(v):
            v[ERFUNDEN] = 1.0
        return v


@pytest.fixture
async def ls() -> Leitstelle:
    return Leitstelle()


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ls: Leitstelle):
    ordner = sammlung(tmp_path / "sammlung")
    (ordner / "ofl" / "testgross" / "DESCRIPTION.en_us.html").write_text("<p>A calm serif \u201cfor books\u201d.</p>", encoding="utf-8")
    monkeypatch.setenv("FONTIFY_SAMMLUNG_ORDNER", str(ordner))
    monkeypatch.setenv("FONTIFY_LEITSTELLE_ADRESSE", LEITSTELLE)
    monkeypatch.setenv("FONTIFY_LEITSTELLE_SCHLUESSEL", "nur-im-test")
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(ls))
    async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        c.app = app
        assert (await c.post("/api/v1/symbolpaket")).status_code == 201
        assert {a["zustand"] for a in await warten(c)} == {"fertig"}
        yield c


async def rechnen(client) -> dict:
    assert (await client.post("/api/v1/semantik")).status_code == 201
    return (await warten(client, "embeddings"))[0]


async def symbole(client, **anfrage) -> dict:
    r = await client.get("/api/v1/symbole", params=anfrage)
    assert r.status_code == 200, r.text
    return r.json() | {"namen": [f"{t['satz']}:{t['name']}" for t in r.json()["treffer"]]}


async def test_findet_nach_dem_sinn_erst_wenn_gefragt(client):
    assert (await rechnen(client))["zustand"] == "fertig"
    assert (await symbole(client, q="Notgroschen"))["namen"] == []
    r = await symbole(client, q="Notgroschen", bedeutung="aehnlich")
    assert (r["namen"], r["woertlich"], r["gesamt"], r["je_satz"]) == (["lucide:piggy-bank"], 0, 1, {"lucide": 1})


async def test_fragt_wie_getippt_und_gross_geschrieben(client, ls):
    await rechnen(client)
    ls.eingebettet.clear()
    assert (await symbole(client, q="unser  notgroschen", bedeutung="aehnlich"))["namen"] == ["lucide:piggy-bank"]
    assert ls.eingebettet == ["unser notgroschen", "Unser Notgroschen"]
    await symbole(client, q="unser notgroschen", bedeutung="aehnlich")
    assert len(ls.eingebettet) == 2          # gemerkt


async def test_aehnliches_folgt_den_woertlichen_treffern_ohne_doppelte(client):
    await rechnen(client)
    woertlich = (await symbole(client, q="piggy"))["namen"]
    r = await symbole(client, q="piggy", bedeutung="aehnlich")
    assert r["namen"][:len(woertlich)] == woertlich == ["lucide:piggy-bank"]
    assert len(set(r["namen"])) == len(r["namen"]) == r["gesamt"]
    seiten = [n for ab in range(3) for n in (await symbole(client, q="wohnen", bedeutung="aehnlich", ab=ab, anzahl=1))["namen"]]
    assert seiten == (await symbole(client, q="wohnen", bedeutung="aehnlich", anzahl=3))["namen"]


async def test_filter_und_ausgeschaltete_sets_gelten_auch_fuer_aehnliches(client):
    await rechnen(client)
    assert {n.split(":")[0] for n in (await symbole(client, q="wohnen", bedeutung="aehnlich", satz="mdi"))["namen"]} == {"mdi"}
    await client.put("/api/v1/symbolsets/lucide/aus")
    assert (await symbole(client, q="Notgroschen", bedeutung="aehnlich"))["namen"] == []


async def test_ki_nennt_bildbegriffe_und_merkt_sie_sich(client, ls):
    await rechnen(client)
    r = await symbole(client, q="Feierabend daheim", bedeutung="ki")
    assert r["begriffe"] == ["home", "piggy bank"]
    assert "lucide:home" in r["namen"] and "lucide:piggy-bank" in r["namen"]
    assert (await symbole(client, q=" feierabend  Daheim", bedeutung="ki"))["begriffe"] == r["begriffe"]
    assert ls.gefragt == ["Feierabend daheim"]


async def test_stoerung_laesst_die_woertlichen_treffer_stehen(client, ls):
    await rechnen(client)
    ls.weg = True
    r = await symbole(client, q="piggy", bedeutung="aehnlich")
    assert (r["namen"], r["hinweis"]) == (["lucide:piggy-bank"], semantikdienst.GERADE_NICHT)
    ls.weg, ls.antwort = False, "kein JSON"
    assert (await symbole(client, q="piggy", bedeutung="ki"))["hinweis"] == semantikdienst.GERADE_NICHT


async def test_schriften_nach_sinn_und_mit_ki(client):
    await rechnen(client)

    async def suchen(**a) -> dict:
        return (await client.get("/api/v1/schriften", params=a)).json()
    assert (await suchen(q="krakelig"))["treffer"] == []
    r = await suchen(q="krakelig", bedeutung="aehnlich")
    assert ([t["name"] for t in r["treffer"]], r["woertlich"]) == (["Test Hand"], 0)
    r = await suchen(q="wie von Kindern gemalt", bedeutung="ki")
    assert ([t["name"] for t in r["treffer"]], r["begriffe"]) == (["Test Hand"], ["handschrift"])
    assert (await suchen(q="krakelig", bedeutung="aehnlich", kategorie="serifenlos"))["treffer"] == []


async def test_rechnet_nur_was_fehlt_und_nach_modellwechsel_alles(client, ls):
    erst = (await rechnen(client))["ergebnis"]
    assert erst["schriften"] == 3 and erst["symbole"] > 0
    assert not any("haus" == t for t in ls.eingebettet), "Marken haben keinen Sinn"
    assert (await client.get("/api/v1/semantik")).json() == {"an": True, "schriften": 3, "symbole": erst["symbole"], "fertig": True}
    ls.eingebettet.clear()
    assert (await rechnen(client))["ergebnis"] == {"schriften": 0, "symbole": 0}
    assert ls.eingebettet == []
    await client.app.state.geruest.einstellungen.aendern({"modell_embeddings": "anderes"})
    assert (await client.get("/api/v1/semantik")).json()["fertig"] is False
    assert (await rechnen(client))["ergebnis"] == erst


async def test_beginnt_von_selbst_und_nach_abbruch_nicht_wieder(client, ls):
    dienst = client.app.state.semantik
    ls.haengt = True
    await dienst.bei_bedarf_rechnen()
    for _ in range(100):
        a = next(x for x in (await client.get("/api/v1/auftraege")).json()["eintraege"] if x["art"] == "embeddings")
        if a["zustand"] == "laeuft":
            break
        await asyncio.sleep(0.02)
    assert (await client.post("/api/v1/bestand/einlesen")).status_code == 201
    assert (await warten(client, "einlesen"))[0]["zustand"] == "fertig", "Embeddings halten andere Aufträge nicht auf"
    assert (await client.post(f"/api/v1/auftraege/{a['id']}/abbrechen")).status_code == 200
    assert (await warten(client, "embeddings"))[0]["zustand"] == "abgebrochen"


async def test_abgebrochenes_bleibt_liegen_bis_sich_etwas_aendert(client):
    dienst = client.app.state.semantik
    await dienst.ablage.stand_setzen(semantikdienst.ABGEBROCHEN, await dienst._bestand())
    await dienst.bei_bedarf_rechnen()
    assert not [a for a in (await client.get("/api/v1/auftraege")).json()["eintraege"] if a["art"] == "embeddings"]


async def test_uebersetzt_einmal_und_bis_sich_das_original_aendert(client, ls):
    weg = "/api/v1/schriften/ofl/testgross"
    assert (await client.get(weg)).json()["beschreibung_de"] == ""
    ls.antwort = "Eine ruhige Serifenschrift \u201efür Bücher\u201c \u2013 schön."
    beide = await asyncio.gather(*(client.post(f"{weg}/uebersetzung") for _ in range(2)))
    assert [r.json()["text"] for r in beide] == ['Eine ruhige Serifenschrift "für Bücher" - schön.'] * 2
    assert len(ls.gefragt) == 1
    assert (await client.get(weg)).json()["beschreibung_de"] == beide[0].json()["text"]
    await client.app.state.dienst.eigenes.uebersetzung_merken("ofl/testgross", "alt", "veraltet")
    assert (await client.get(weg)).json()["beschreibung_de"] == ""
    ls.weg = True
    r = await client.post(f"{weg}/uebersetzung")
    assert (r.status_code, r.json()["detail"]) == (503, "Leitstelle: kaputt")


async def test_abgeschaltet_bleibt_die_wortsuche(client):
    await rechnen(client)
    await client.app.state.geruest.einstellungen.aendern({"semantik": False})
    assert (await symbole(client, q="Notgroschen", bedeutung="aehnlich"))["namen"] == []
    assert (await client.get("/api/v1/semantik")).json()["an"] is False
    assert (await client.post("/api/v1/semantik")).status_code == 409


def test_naehe_kennt_schwelle_reihenfolge_und_fremde_laengen():
    raum = Raum(["a", "b", "c"], semantikdienst_tabelle([[1, 0], [0.9, 0.4], [0, 1]]))
    frage = packen([[1, 0]])
    assert [s for s, _ in raum.naechste(frage, 0.5, 5)] == ["a", "b"]
    assert [s for s, _ in raum.naechste(packen([[0, 1], [1, 0]]), 0.5, 1)] == ["c"]
    assert raum.naechste(packen([[1, 0, 0]]), 0.0, 5) == []
    assert Raum([], raum.tabelle[:0]).naechste(frage, 0, 5) == []


def semantikdienst_tabelle(vektoren):
    import numpy as np
    return np.stack([np.frombuffer(b, dtype=np.int8) for b in packen(vektoren)])


def test_anweisungen_enthalten_die_kategorien():
    assert "{kategorien}" in sinnregeln().anweisung.schriften
