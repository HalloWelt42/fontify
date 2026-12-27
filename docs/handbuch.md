---
zweck: "Durchsucht eine große Schriftensammlung und Symbolsets, liefert Schriften für Webseiten aus und baut eigene Icon-Fonts samt Lizenzliste."
geraet: [pi5b]
abhaengigkeiten: [appkern, vorbau]
daten:
  - "NAS: Klon der Schriftensammlung, auf pi5b unter `/mnt/netzlaufwerk/fontify/fonts`; der Container liest ihn nur"
  - "pi5b: `{{wurzel}}/daten/fontify.sqlite` (Favoriten, Themen, eigene Farben, Ausgeblendetes, eigene Einordnungen, Einstellungen, Protokoll, eigene Icon-Fonts samt hochgeladener SVG)"
  - "pi5b: `{{wurzel}}/daten/eigene/` (hochgeladene Schriften und solche aus GitHub-Projekten)"
  - "pi5b: `{{wurzel}}/daten/katalog.sqlite` und `{{wurzel}}/daten/symbole.sqlite` (Suchindex und Symbole), aus Sammlung und Symbolpaket neu aufbaubar"
sicherung:
  - "nach der Regel des Appkerns eine Kopie von `fontify.sqlite` nach `{{wurzel}}/sicherungen`, wöchentlich und vor dem Ausrollen (nur, wenn die jüngste älter als 24 Stunden ist), höchstens drei Stände; `daten/eigene` ist darin nicht enthalten"
schluessel_orte:
  - "pi5b: `{{wurzel}}/zertifikate/`: Blattzertifikat mit Schlüssel aus der Hausstelle (vom Ausrollen)"
  - "pi5b: `Zugangsdatei des Geräts` (Rechte 600, root): Zugang zur Freigabe apps auf dem NAS, derselbe wie auf pi5"
einrichten: einrichten.sh
stand: 2029f0f
---

# Fontify

## Zweck

Fontify macht Schriften und Symbole auffindbar: Volltextsuche auf Deutsch und Englisch, Filter nach Art, Stimmung, Einsatz,
Zeichen und Sprachen, eigene Probetexte. In der Werkstatt entstehen aus Symbolen verschiedener Sets und eigenen SVG eigene
Icon-Fonts; Lizenzen und Urheber kommen mit. Schriftdateien und CSS liefert Fontify unter fester Adresse aus.

## Was sie braucht

- pi5b mit Docker und dem Vorbau (für den Namen fontify.pi5b.lan), Zertifikat aus der Hausstelle.
- Die Freigabe apps des NAS, auf pi5b unter `/mnt/netzlaufwerk` eingebunden (`/etc/fstab`, Paket cifs-utils).
- Den Klon der Schriftensammlung dort.
- Für den ersten Start Internet: Symbolpaket und Nutzungszahlen kommen aus dem Netz.

## Neu einrichten

Aus der Sicherung kommen Favoriten, Themen, Ausgeblendetes, eigene Einordnungen und Icon-Fonts zurück. Frisch beginnt Fontify leer und liest
Sammlung und Symbole selbst neu ein.

### 1. NAS einbinden

Auf pi5b `cifs-utils` installieren, die Zugangsdatei `Zugangsdatei des Geräts` von pi5 übernehmen (Rechte 600, root)
und die Zeile für `/mnt/netzlaufwerk` aus der `/etc/fstab` von pi5 übernehmen, dann `systemctl daemon-reload`.

Probe: `ls /mnt/netzlaufwerk` auf pi5b zeigt die Ordner der Apps.

### 2. Sammlung holen

Auf pi5b in `/mnt/netzlaufwerk/fontify` die Sammlung klonen:
`git -c core.fileMode=false clone --depth 1 https://github.com/google/fonts.git fonts`

Probe: `ls /mnt/netzlaufwerk/fontify/fonts` zeigt `ofl`, `apache` und `ufl`.

Ohne NAS entfallen Schritt 1 und 2: Den Ordner der Sammlung leer lassen und nach dem Start unter Einstellungen, Bestand
"Sammlung holen" wählen. Sie liegt dann in `{{wurzel}}/daten/sammlung` und braucht dort rund 3 GB.

### 3. Ausrollen

Vom Mac aus im Klon `tools/ausrollen.sh`. Wo die Sammlung liegt, steht im Verbundverzeichnis und kommt von dort in die `.env`.

Probe: `curl --cacert rootCA.pem {{adresse}}/api/v1/app` antwortet mit der Kennung `fontify`.

### 4. Name im Heimnetz

Den Vorbau von pi5b ausrollen (`Vorbau/tools/ausrollen-pi.sh vorbau-pi5b`).

Probe: `https://fontify.pi5b.lan` zeigt den Katalog.

## Sicherung und Rückspielen

Die Datenbank sichert die Regel des Appkerns nach `{{wurzel}}/sicherungen`. Zurückspielen: Datei nach
`{{wurzel}}/daten/fontify.sqlite` legen und neu starten. Eigene Schriften liegen als Dateien in `{{wurzel}}/daten/eigene`;
den Ordner von Hand mitnehmen oder die Schriften neu hinzufügen. Suchindex und Symbole entstehen neu.

Probe: Ausgeblendete Schriften und eigene Icon-Fonts sind wieder da.

## Wenn etwas klemmt

- Der Katalog ist leer oder Schriftdateien fehlen: Ist `/mnt/netzlaufwerk` auf pi5b eingebunden? Danach den Container neu starten,
  damit er den Ordner neu sieht.
- Symbole fehlen: Unter Einstellungen, Bestand das Symbolpaket holen; der Auftrag zeigt Fortschritt und Fehler.
