# Fontify

Fontify sammelt Schriften, macht sie durchsuchbar und liefert sie an Webseiten im eigenen Netz aus. Symbole folgen.

- Liest einen unveränderten Klon einer Schriftensammlung ein und verändert dort nichts.
- Ordnet jede Schrift mehrfach ein: Art, Form, Stimmung, Einsatz, Anlass, Beliebtheit, Verbreitung.
- Findet Schriften auf Deutsch und Englisch: "verspielte Schriften für Kinderbücher", "kyrillische Handschrift".
- Liefert Originaldateien, fertiges CSS mit Web-Schriften, kleine Vorschauen und den Lizenztext.

Eine App auf dem [Appkern](https://github.com/HalloWelt42/appkern). Eine Kellerwolke und eine Leitstelle sind wahlweise.

## Einrichten

```bash
./einrichten.sh
```

Legt die Python-Umgebung an, holt die Pakete der Oberfläche und baut sie. Danach im Stellwerk starten (Eintrag
`stellwerk.toml`) und `http://127.0.0.1:8767` öffnen.

Die Schriften kommen aus einem Klon der Sammlung, an beliebigem Ort, etwa auf einem Netzlaufwerk:

```bash
git clone --depth 1 https://github.com/google/fonts.git
```

Den Ordner unter Einstellungen, Sammlung eintragen oder als `FONTIFY_SAMMLUNG_ORDNER` setzen. Fontify liest ihn dann von
selbst ein (rund 10 Sekunden auf einem schnellen Rechner) und holt einmal die Listen zu Beliebtheit und Verbreitung.

## Schnittstelle

Unter `/api/v1`, bei eingeschalteter Anmeldung geschützt:

| Adresse | Wirkung |
|---|---|
| `GET /schriften` | suchen und filtern: `q`, `kategorie`, `sprache`, `zeichen`, `lizenz`, `variabel`, `ausgeblendet`, `sortierung` |
| `GET /schriften/ofl/caveat` | alles über eine Schrift, mit Sprachen, Lizenz, Nutzungszahlen und Adressen |
| `PUT`, `DELETE /schriften/ofl/caveat/kategorien/notiz` | von Hand einordnen, geht den Regeln vor |
| `PUT`, `DELETE /schriften/ofl/caveat/ausgeblendet` | aus Katalog und Suche nehmen, wieder zeigen |
| `GET /kategorien`, `/sprachen`, `/lizenzen`, `/bestand` | Listen und Stand |
| `POST /bestand/einlesen`, `/bestand/nutzung` | Sammlung neu einlesen, Nutzungszahlen neu holen |

Ohne Anmeldung, nur lesend, für jede Seite im Netz:

| Adresse | Inhalt |
|---|---|
| `/css/ofl/caveat.css` | fertiges CSS, große Schriften in Stücken |
| `/datei/ofl/caveat/...` | Originaldatei |
| `/vorschau/ofl/caveat.woff2?text=...` | kleine Schrift für eine Probezeile |
| `/lizenz/ofl/caveat` | Lizenztext |

Innerhalb einer Gruppe gilt eine von mehreren Kategorien, zwischen den Gruppen müssen alle zutreffen.

## Beliebtheit und Verbreitung

Beides sind echte Zahlen aus öffentlichen Quellen. Verbreitung zählt, wie oft Webseiten eine Schrift im letzten Jahr
geladen haben. Beliebtheit zählt, wie oft Entwickler ihr Paket im letzten Monat heruntergeladen haben. Schriften ohne
Zahl bekommen weder Rang noch Kategorie.

## Entwickeln

| Teil | Befehl |
|---|---|
| Backend | `cd backend && .venv/bin/uvicorn app.main:app --port 8767 --reload` |
| Oberfläche | `cd frontend && npm run dev` (Port 9767, leitet `/api` ans Backend) |
| Tests | `cd backend && .venv/bin/python -m pytest` |
| Tests gegen die echte Sammlung | dasselbe mit `FONTIFY_TEST_SAMMLUNG=/weg/zur/sammlung` davor |
| Symbole | `python3 tools/symbole.py` nach einer Änderung an `frontend/public/symbol.svg` |
| Fassung | `tools/version.sh minor` für eine neue Fähigkeit; jeder Commit zählt sonst selbst hoch |
| Appkern | `tools/appkern.sh` hebt Oberfläche und Backend auf denselben neuesten Commit |
| Ausrollen | `tools/ausrollen.sh` (Angaben in `deploy/ausrollen.toml`) |

Der Verbundtest (`tests/test_verbund.py`) spricht mit einer echten Kellerwolke und braucht `backend/.env.test` (nicht
im Repo) mit `KELLERWOLKE_ADRESSE`, `KELLERWOLKE_SCHLUESSEL`, `KELLERWOLKE_KENNUNG`, `KELLERWOLKE_PASSWORT`: ein eigener
Zugang nur für Tests, nicht der der Entwicklungsinstanz. Aufräumen und Zurückziehen der Aktionen kommen aus
`appkern.testen`.

## Prüfungen

Vor jedem Commit (Hook in `tools/git-hooks`, eingerichtet von `einrichten.sh`): Fassung hochzählen, nur gerade
Zeichen, Stil ohne `!important`, ohne einseitige Streifen und ohne Regeln auf Klassen der Schale. Beim Ausrollen: Tests,
gleicher Appkern in Oberfläche und Backend, Fassungen, HTTP/2, deckende Symbole. Von Hand vor dem Vorzeigen:
`docs/ABNAHME.md`.

## Aufbau

| Ort | Inhalt |
|---|---|
| `backend/app/main.py`, `api.py`, `offen.py` | App, geschützte Schnittstelle, offene Auslieferung |
| `backend/app/ablauf/` | Einlesen, Nutzungszahlen, eigene Einordnung und Ausblenden |
| `backend/app/katalog/` | Suchindex (einziger Ort mit seinem SQL) und Suche |
| `backend/app/einordnung/` | Regeln der Kategorien (`regeln.toml`), eigener Nachtrag (`nachtrag.toml`) |
| `backend/app/ausgabe/` | Web-Schriften, Aufteilung großer Schriften, CSS |
| `backend/app/sammlung/` | liest Sammlung, Sprachen, Schriftdateien und Nutzungszahlen |
| `backend/app/modell/` | Begriffe und Lizenzen |
| `architektur/regeln.toml` | geprüfte Schichten |
| `frontend/` | Oberfläche, bisher mit dem Stand der Sammlung (Katalog kommt mit Stufe 2) |
