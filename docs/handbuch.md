---
zweck: "Durchsucht eine große Schriftensammlung und Symbolsets, liefert Schriften für Webseiten aus und baut eigene Icon-Fonts und Schriften samt Lizenzliste."
geraet: [pi5b]
abhaengigkeiten: [appkern, vorbau]
daten:
  - "Netzlaufwerk: Klon der Schriftensammlung, der Ort steht als `SAMMLUNG_ORT` in der `.env`; geschrieben wird dort nur mit Git, wenn jemand ein Update übernimmt"
  - "pi5b: `{{wurzel}}/daten/fontify.sqlite` (Favoriten, Themen, eigene Farben, Ausgeblendetes, eigene Einordnungen, Einstellungen, Protokoll, eigene Icon-Fonts samt hochgeladener SVG, Pläne eigener Schriften, übersetzte Beschreibungen)"
  - "pi5b: `{{wurzel}}/daten/eigene/` (hochgeladene Schriften, solche aus GitHub-Projekten und in der Werkstatt gebaute)"
  - "pi5b: `{{wurzel}}/daten/festgehalten/` (Schriften, die trotz Update bleiben, wie sie sind; entfallene gibt es nur noch hier)"
  - "pi5b: `{{wurzel}}/daten/neuerungen/` (Ergebnis des letzten Nachsehens nach Updates), jederzeit löschbar, solange kein Update läuft"
  - "pi5b: `{{wurzel}}/daten/katalog.sqlite` und `{{wurzel}}/daten/symbole.sqlite` (Suchindex und Symbole), aus Sammlung und Symbolpaket neu aufbaubar"
  - "pi5b: `{{wurzel}}/daten/semantik.sqlite` (Embeddings der semantischen Suche), über die Leitstelle neu berechenbar"
  - "pi5b: `{{wurzel}}/daten/zwischenspeicher/` und `{{wurzel}}/daten/handlager/` (fertige Web-Schriften, benutzte Schriften der Sammlung), jederzeit löschbar"
sicherung:
  - "nach der Regel des Appkerns eine Kopie von `fontify.sqlite` nach `{{wurzel}}/sicherungen`, wöchentlich und vor dem Ausrollen (nur, wenn die jüngste älter als 24 Stunden ist), höchstens drei Stände; `daten/eigene` und `daten/festgehalten` sind darin nicht enthalten"
schluessel_orte:
  - "pi5b: `{{wurzel}}/zertifikate/`: Blattzertifikat mit Schlüssel aus der Hausstelle (vom Ausrollen)"
  - "Schlüssel der Leitstelle: pi5b `{{wurzel}}/.env` (FONTIFY_LEITSTELLE_SCHLUESSEL), Kopie auf dem Mac in `~/.config/leitstelle/fontify.schluessel`"
  - "Zugang zum Netzlaufwerk: gehört dem Gerät, siehe Grundlage NAS im Handbuch des Hauses"
einrichten: einrichten.sh
stand: 2934b31
---

# Fontify

## Zweck

Fontify macht Schriften und Symbole auffindbar: Volltextsuche auf Deutsch und Englisch, Filter nach Art, Stimmung, Einsatz,
Zeichen und Sprachen, eigene Probetexte. In der Werkstatt entstehen aus Symbolen verschiedener Sets und eigenen SVG eigene
Icon-Fonts und aus vorhandenen Schriften eigene; Lizenzen und Urheber kommen mit. Schriftdateien und CSS liefert Fontify unter fester Adresse aus.

Einmal in der Woche sieht Fontify bei der Quelle der Sammlung nach und meldet Neues als Zahl am Zahnrad. Übernommen wird erst auf der
Seite Updates: Git bringt den Klon auf den neuen Stand, danach liest Fontify neu ein. Bricht das ab, setzt "Update übernehmen" es fort.

Die semantische Suche und die Übersetzung der Beschreibungen rechnen über die Leitstelle. Die Embeddings entstehen einmal als Auftrag,
der nur weiterläuft, solange ein Rechner Ruhe hat; schon Gerechnetes ist sofort nutzbar.

## Was sie braucht

- pi5b mit Docker und dem Vorbau (für den Namen fontify.pi5b.lan), Zertifikat aus der Hausstelle.
- Einen Ort für die Schriftensammlung (gut 4 GB), im Haus ein Netzlaufwerk.
- Wahlweise die Leitstelle mit einem Embedding-Modell und einem Sprachmodell; ohne sie sucht Fontify nach Wörtern.
- Für den ersten Start Internet: Symbolpaket und Nutzungszahlen kommen aus dem Netz.

## Neu einrichten

Aus der Sicherung kommen Favoriten, Themen, Ausgeblendetes, eigene Einordnungen und Icon-Fonts zurück. Frisch beginnt Fontify leer und liest
Sammlung und Symbole selbst neu ein.

### 1. Netzlaufwerk einbinden

Das Netzlaufwerk nach dem Handbuch des Hauses (Grundlage NAS) auf dem Gerät einbinden.

Probe: `ls` auf den eingebundenen Ordner zeigt die Ordner der Apps.

### 2. Sammlung holen

Die Sammlung in den Ordner klonen, den `SAMMLUNG_ORT` nennt:
`git -c core.fileMode=false clone --depth 1 https://github.com/google/fonts.git fonts`

Probe: `ls` auf den Klon zeigt `ofl`, `apache` und `ufl`.

Ohne Netzlaufwerk entfallen Schritt 1 und 2: Den Ordner der Sammlung leer lassen und nach dem Start unter Einstellungen, Bestand
"Sammlung holen" wählen. Sie liegt dann in `{{wurzel}}/daten/sammlung` und braucht dort gut 4 GB.

### 3. Ausrollen

Vom Mac aus im Klon `tools/ausrollen.sh`. Wo die Sammlung liegt, steht im Verbundverzeichnis und kommt von dort in die `.env`.

Probe: `curl --cacert rootCA.pem {{adresse}}/api/v1/app` antwortet mit der Kennung `fontify`.

### 4. Name im Heimnetz

Den Vorbau von pi5b ausrollen (`Vorbau/tools/ausrollen-pi.sh vorbau-pi5b`).

Probe: `https://fontify.pi5b.lan` zeigt den Katalog.

### 5. Leitstelle eintragen (wahlweise)

In der Leitstelle eine Anwendung mit den Fähigkeiten text und einbettung anlegen, dann Adresse und Schlüssel als
`FONTIFY_LEITSTELLE_ADRESSE` und `FONTIFY_LEITSTELLE_SCHLUESSEL` in die `{{wurzel}}/.env` schreiben und neu starten, oder beides
unter Einstellungen, Verbindungen eintragen. Fontify rechnet die Embeddings von selbst.

Probe: Einstellungen, Bestand nennt unter "Semantische Suche" die Zahl der Embeddings.

## Sicherung und Rückspielen

Die Datenbank sichert die Regel des Appkerns nach `{{wurzel}}/sicherungen`. Zurückspielen: Datei nach
`{{wurzel}}/daten/fontify.sqlite` legen und neu starten. Eigene Schriften liegen als Dateien in `{{wurzel}}/daten/eigene`;
den Ordner von Hand mitnehmen oder die Schriften neu hinzufügen. In der Werkstatt gebaute lassen sich dort aus ihrem Plan neu bauen,
ihre Adressen ändern sich dann. Behaltene Schriften liegen in `{{wurzel}}/daten/festgehalten`; ohne den Ordner folgen sie
wieder der Sammlung. Suchindex und Symbole entstehen neu.

Probe: Ausgeblendete Schriften und eigene Icon-Fonts sind wieder da.

## Wenn etwas klemmt

- "Der Ordner der Sammlung ist kein Git-Klon": Schritt 2 neu ausführen, sonst sind keine Updates möglich.
- Ein Update meldet geänderte Dateien: Im Klon hat jemand von Hand etwas geändert. Fontify überschreibt das nicht; die Datei
  zurücksetzen und noch einmal übernehmen.
- Der Katalog ist leer oder Schriftdateien fehlen: Ist das Netzlaufwerk eingebunden? Danach den Container neu starten,
  damit er den Ordner neu sieht.
- "Embeddings rechnen" steht still: Der Auftrag wartet, bis ein Rechner Ruhe hat. Bricht er ab, versucht Fontify es nach einer Stunde
  wieder; von Hand abgebrochen beginnt er erst über Einstellungen, Bestand neu.
- Symbole fehlen: Unter Einstellungen, Bestand das Symbolpaket holen; der Auftrag zeigt Fortschritt und Fehler.
