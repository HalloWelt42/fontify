<img src="frontend/static/symbol.svg" alt="" width="96">

# Fontify

Fontify sammelt Schriften und Symbole, macht sie durchsuchbar und liefert sie an Webseiten im eigenen Netz aus. In der
Werkstatt entstehen daraus eigene Icon-Fonts und eigene Schriften.

- Liest einen unveränderten Klon einer Schriftensammlung ein. Er bleibt unverändert, neue Stände holt nur Git.
- Sieht regelmäßig nach Updates, zeigt alt und neu übereinander und übernimmt erst nach deiner Zustimmung. Einzelne Schriften lassen sich festhalten.
- Ordnet jede Schrift mehrfach ein: Art, Form, Stimmung, Einsatz, Anlass, Beliebtheit, Verbreitung.
- Findet Schriften auf Deutsch und Englisch: "verspielte Schriften für Kinderbücher", "kyrillische Handschrift".
- Sucht auf Wunsch semantisch: "Geld sparen" findet das Sparschwein, freie Sätze deutet ein Sprachmodell. Übersetzt Beschreibungen ins Deutsche.
- Liefert Originaldateien, fertiges CSS mit Web-Schriften, kleine Vorschauen und den Lizenztext.
- Durchsucht über 600.000 Symbole aus rund 300 Sets gemeinsam oder je Set, auf Deutsch und Englisch.
- Baut Icon-Fonts aus beliebigen Sets und eigenen SVG: Linie, Größe, Drehung und Farbe je Symbol, als WOFF2, SVG oder Sprite.
- Baut eigene Schriften aus vorhandenen: mischen, zuschneiden, umbenennen, feste Schnitte aus variablen, Umrisse als UFO.
- Merkt Favoriten und Themen: Schriften mit ihren Rollen, gezeigt auf fünf Musterseiten, eingebunden mit einer CSS-Zeile.
- Nimmt eigene Schriften auf, hochgeladen oder aus einem GitHub-Projekt, und liest deren Lizenz aus der Datei.
- Packt Schriften für Web und Desktop, auf Wunsch nur mit den Stärken und Zeichen, die gebraucht werden.
- Prüft, ob sich die Lizenzen einer Icon-Font oder gemischten Schrift vertragen, schlägt Ersatz vor und legt Urheber und Lizenztexte bei.
- Lässt sich per MCP an eine KI anbinden: Schriften und Symbole suchen, Favoriten merken, Themen pflegen.

![Schriften: Probezeilen mit Filtern und Einzelheiten zur gewählten Schrift](docs/bilder/schriften.webp)

| Symbole | Themen | Werkstatt |
|---|---|---|
| ![Symbolsuche über alle Sets](docs/bilder/symbole.webp) | ![Ein Thema auf der Musterseite Buch](docs/bilder/themen.webp) | ![Eigene Icon-Font in der Werkstatt](docs/bilder/werkstatt.webp) |

![Eigene Schrift aus drei vorhandenen, jede in ihrer Farbe](docs/bilder/schriftwerkstatt.webp)

<img src="docs/bilder/telefon.webp" alt="Schriften am Telefon" width="260">

Eine App auf dem [Appkern](https://github.com/HalloWelt42/appkern). Eine Kellerwolke und eine Leitstelle sind wahlweise.
Semantische Suche und Übersetzung rechnen über die Leitstelle; ohne sie sucht Fontify nach Wörtern.

## Einrichten

```bash
./einrichten.sh
```

Legt die Python-Umgebung an, holt die Pakete der Oberfläche und baut sie. Danach im Stellwerk starten (Eintrag
`stellwerk.toml`) und `http://127.0.0.1:8767` öffnen.

Die Schriftensammlung holt Fontify selbst: Einstellungen, Bestand, "Sammlung holen" (gut 4 GB, braucht `git`). Oder du
legst einen Klon an einen Ort deiner Wahl, etwa auf ein Netzlaufwerk:

```bash
git clone --depth 1 https://github.com/google/fonts.git
```

Dann den Ordner unter Einstellungen, Sammlung eintragen oder als `FONTIFY_SAMMLUNG_ORDNER` setzen. Fontify liest ihn dann von
selbst ein (rund 10 Sekunden auf einem schnellen Rechner) und holt einmal die Listen zu Beliebtheit und Verbreitung.

## Schnittstelle

Unter `/api/v1`, bei eingeschalteter Anmeldung geschützt:

| Adresse | Wirkung |
|---|---|
| `GET /schriften` | suchen und filtern: `q`, `kategorie`, `sprache`, `zeichen`, `lizenz`, `variabel`, `ausgeblendet`, `sortierung`, `umgekehrt`, `bedeutung` (`aehnlich` oder `ki`) |
| `GET /schriften/ofl/caveat` | alles über eine Schrift, mit Sprachen, Lizenz, Nutzungszahlen und Adressen |
| `PUT`, `DELETE /schriften/ofl/caveat/kategorien/notiz` | von Hand einordnen, geht den Regeln vor |
| `PUT`, `DELETE /schriften/ofl/caveat/ausgeblendet` | aus Katalog und Suche nehmen, wieder zeigen |
| `PUT`, `DELETE /schriften/ofl/caveat/favorit` | als Favorit merken, vergessen |
| `GET /schriften/ofl/caveat/paket` | ZIP: `art` (web, desktop, komplett), `staerke`, `stil`, `zeichen`, `dazu`; Größe vorab unter `/paket/angaben` |
| `GET /favoriten/paket`, `/themen/{id}/paket` | ZIP aller Favoriten, eines Themas |
| `GET`, `POST /themen`, `GET`, `PATCH`, `DELETE /themen/{id}` | Themen mit ihren Rollen |
| `POST /eigene/dateien`, `GET`, `POST /eigene/github` | Schriften hochladen, GitHub-Projekt ansehen und laden |
| `GET /eigene/bereit`, `POST /eigene/uebernehmen` | Angeliefertes ansehen, in den Katalog übernehmen |
| `PATCH`, `DELETE /schriften/eigen/{id}` | Lizenz einer eigenen Schrift ändern, Schrift löschen |
| `GET /farben`, `PUT`, `DELETE /farben/2f7df6` | eigene Farben für Symbole |
| `POST /sammlung` | Schriftensammlung holen, wenn kein Ordner eingestellt ist |
| `GET /kategorien`, `/sprachen`, `/lizenzen`, `/bestand` | Listen und Stand |
| `POST /bestand/einlesen`, `/bestand/nutzung` | Sammlung neu einlesen, Nutzungszahlen neu holen |
| `GET /symbole` | Symbole suchen: `q`, `satz`, `gruppe`, `lizenz`, `stil` |
| `GET /symbole/lucide/house`, `/symbolsets` | ein Symbol mit Lizenz, alle Sets |
| `PUT`, `DELETE /symbolsets/lucide/aus` | ein Set aus- und einschalten |
| `GET`, `POST /symbolpaket` | Stand des Symbolpakets, neueste Version holen (rund 170 MB) |
| `GET`, `POST /schriftsaetze`, `GET`, `PATCH`, `DELETE /schriftsaetze/{id}` | Icon-Fonts anlegen, ansehen, umbenennen, löschen |
| `POST /schriftsaetze/{id}/zeichen`, `/svg` | Symbole aufnehmen, eigenes SVG hochladen |
| `PATCH`, `DELETE /schriftsaetze/{id}/zeichen/{zeichen}` | Symbol bearbeiten, entfernen |
| `GET /schriftsaetze/{id}/ersatz` | Ersatz für Symbole, deren Lizenz nicht passt |
| `GET /schriftsaetze/{id}/paket?art=schrift` | ZIP, auch `svg` und `sprite` |
| `GET`, `POST /mischungen`, `GET`, `PATCH`, `DELETE /mischungen/{id}` | eigene Schriften planen: Teile, Stärken, Zeichen |
| `GET /mischungen/{id}/probe.woff2?text=...`, `/ersatz` | Vorschau nach heutigem Plan, Ersatz bei unpassender Lizenz |
| `POST /mischungen/{id}/bauen`, `GET /mischungen/{id}/umrisse` | Schrift bauen und in den Katalog stellen, Umrisse als UFO |
| `GET /updates`, `POST /updates/nachsehen`, `/updates/uebernehmen` | was es Neues gibt, jetzt nachsehen, Update übernehmen |
| `GET /updates/ofl/caveat` | bisherige und neue Fassung im Vergleich |
| `PUT`, `DELETE /updates/ofl/caveat/festgehalten` | Schrift behalten, wie sie ist, oder wieder der Sammlung folgen lassen |
| `POST /schriften/ofl/caveat/uebersetzung` | Beschreibung ins Deutsche übersetzen, einmal gerechnet und gemerkt |
| `GET`, `POST /semantik` | Stand der Embeddings, fehlende rechnen |
| `POST /mcp` | MCP-Werkzeuge für eine KI |

Andere Apps mit einem App-Schlüssel und eine KI über MCP dürfen lesen, Favoriten merken und Themen anlegen oder ändern. Löschen,
Hochladen, Bauen und Updates gehen nur in der Oberfläche.

Ohne Anmeldung, nur lesend, für jede Seite im Netz:

| Adresse | Inhalt |
|---|---|
| `/css/ofl/caveat.css` | fertiges CSS, große Schriften in Stücken |
| `/css2?family=Caveat:wght@400;700&family=Lora` | mehrere Schriften und Stärken in einer Adresse, in der verbreiteten Schreibweise |
| `/thema/{id}.css` | alle Schriften eines Themas, dazu je Rolle eine CSS-Variable |
| `/datei/ofl/caveat/...` | Originaldatei |
| `/vorschau/ofl/caveat.woff2?text=...` | kleine Schrift für eine Probezeile |
| `/neuerung/ofl/caveat.woff2?text=...` | dasselbe aus der Fassung, die ein Update bringen würde |
| `/lizenz/ofl/caveat` | Lizenztext |
| `/symbol/lucide/house.svg?farbe=2f7df6&groesse=48` | ein Symbol |
| `/iconfont/{id}/{name}.css` | eigene Icon-Font zum Einbinden |
| `/lizenztext/mit` | Text einer Lizenz |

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
| Symbole | `python3 tools/symbole.py` nach einer Änderung an `frontend/static/symbol.svg` |
| Altbestand | `tools/altbestand.py ADRESSE --github name/projekt "Name"` holt Schriften und merkt sie; erst mit `--los` wirklich |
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
| `backend/app/main.py`, `api.py`, `eigenes_api.py`, `symbol_api.py`, `misch_api.py`, `update_api.py`, `offen.py` | App, geschützte Schnittstelle, offene Auslieferung |
| `backend/app/rechte.py`, `mcp_werkzeuge.py` | was andere Apps dürfen, Werkzeuge für eine KI |
| `backend/app/ablauf/` | Einlesen, Nutzungszahlen, Eigenes, Symbole, Werkstatt, Updates, semantische Suche und Übersetzung |
| `backend/app/katalog/` | Suchindex (einziger Ort mit seinem SQL) und Suche |
| `backend/app/einordnung/` | Regeln der Kategorien (`regeln.toml`), eigener Nachtrag (`nachtrag.toml`) |
| `backend/app/ausgabe/` | Web-Schriften, Aufteilung großer Schriften, CSS, Zuschnitt, Pakete |
| `backend/app/sammlung/` | liest Sammlung, Sprachen, Schriftdateien und Nutzungszahlen, vergleicht zwei Fassungen |
| `backend/app/beschaffung/` | eigene Schriften: Dateien prüfen, GitHub, Klon der Sammlung und seine Updates, Festgehaltenes, Ablage |
| `backend/app/symbole/` | Symbolpaket holen und einlesen, Bestand und Suche der Symbole (`symbole.toml`: Gruppen, deutsche Wörter) |
| `backend/app/sinn/` | Embeddings ablegen und vergleichen, Schwellen und Anweisungen an das Sprachmodell (`sinn.toml`) |
| `backend/app/werkstatt/` | Umrisse, Bearbeiten, Icon-Font, Mischen von Schriften, Pakete, Prüfung der Lizenzen |
| `backend/app/modell/` | Begriffe, Lizenzen (`lizenzen.toml`) und ihre Texte |
| `architektur/regeln.toml` | geprüfte Schichten |
| `frontend/` | Oberfläche mit SvelteKit: Seiten unter `src/routes`, Bausteine, Farben und Stil unter `src/lib` |

## Lizenz

**Nicht-kommerzielle Nutzung** - siehe [LICENSE](LICENSE)

Erlaubt: private Nutzung, Installation, persönliche Anpassungen, Teilen mit Quellenangabe

Verboten: kommerzielle Nutzung, Verkauf, Einbindung in kommerzielle Produkte

Schriften und Symbole behalten ihre eigenen Lizenzen, Fontify zeigt sie an jeder Schrift und jedem Set.
