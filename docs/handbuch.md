---
zweck: "Durchsucht eine große Schriftensammlung und Symbolsets, liefert Schriften für Webseiten aus und baut eigene Icon-Fonts und Schriften samt Lizenzliste."
geraet: [pi5b]
abhaengigkeiten: [appkern, vorbau]
daten:
  - "Netzlaufwerk: Klon der Schriftensammlung, der Ort steht als `SAMMLUNG_ORT` in der `.env`; der Container liest ihn nur"
  - "pi5b: `{{wurzel}}/daten/fontify.sqlite` (Favoriten, Themen, eigene Farben, Ausgeblendetes, eigene Einordnungen, Einstellungen, Protokoll, eigene Icon-Fonts samt hochgeladener SVG, Pläne eigener Schriften)"
  - "pi5b: `{{wurzel}}/daten/eigene/` (hochgeladene Schriften, solche aus GitHub-Projekten und in der Werkstatt gebaute)"
  - "pi5b: `{{wurzel}}/daten/katalog.sqlite` und `{{wurzel}}/daten/symbole.sqlite` (Suchindex und Symbole), aus Sammlung und Symbolpaket neu aufbaubar"
  - "pi5b: `{{wurzel}}/daten/zwischenspeicher/` und `{{wurzel}}/daten/handlager/` (fertige Web-Schriften, benutzte Schriften der Sammlung), jederzeit löschbar"
sicherung:
  - "nach der Regel des Appkerns eine Kopie von `fontify.sqlite` nach `{{wurzel}}/sicherungen`, wöchentlich und vor dem Ausrollen (nur, wenn die jüngste älter als 24 Stunden ist), höchstens drei Stände; `daten/eigene` ist darin nicht enthalten"
schluessel_orte:
  - "pi5b: `{{wurzel}}/zertifikate/`: Blattzertifikat mit Schlüssel aus der Hausstelle (vom Ausrollen)"
  - "Zugang zum Netzlaufwerk: gehört dem Gerät, siehe Grundlage NAS im Handbuch des Hauses"
einrichten: einrichten.sh
stand: 394a697
---

# Fontify

## Zweck

Fontify macht Schriften und Symbole auffindbar: Volltextsuche auf Deutsch und Englisch, Filter nach Art, Stimmung, Einsatz,
Zeichen und Sprachen, eigene Probetexte. In der Werkstatt entstehen aus Symbolen verschiedener Sets und eigenen SVG eigene
Icon-Fonts und aus vorhandenen Schriften eigene; Lizenzen und Urheber kommen mit. Schriftdateien und CSS liefert Fontify unter fester Adresse aus.

## Was sie braucht

- pi5b mit Docker und dem Vorbau (für den Namen fontify.pi5b.lan), Zertifikat aus der Hausstelle.
- Einen Ort für die Schriftensammlung (gut 4 GB), im Haus ein Netzlaufwerk.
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

## Sicherung und Rückspielen

Die Datenbank sichert die Regel des Appkerns nach `{{wurzel}}/sicherungen`. Zurückspielen: Datei nach
`{{wurzel}}/daten/fontify.sqlite` legen und neu starten. Eigene Schriften liegen als Dateien in `{{wurzel}}/daten/eigene`;
den Ordner von Hand mitnehmen oder die Schriften neu hinzufügen. In der Werkstatt gebaute lassen sich dort aus ihrem Plan neu bauen,
ihre Adressen ändern sich dann. Suchindex und Symbole entstehen neu.

Probe: Ausgeblendete Schriften und eigene Icon-Fonts sind wieder da.

## Wenn etwas klemmt

- Der Katalog ist leer oder Schriftdateien fehlen: Ist das Netzlaufwerk eingebunden? Danach den Container neu starten,
  damit er den Ordner neu sieht.
- Symbole fehlen: Unter Einstellungen, Bestand das Symbolpaket holen; der Auftrag zeigt Fortschritt und Fehler.
