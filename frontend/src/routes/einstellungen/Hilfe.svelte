<script lang="ts">
  import { kopiert } from "$lib/aktionen";
  const OFFEN = [
    ["CSS einer Schrift", "/css/ofl/caveat.css"], ["Mehrere Schriften und Stärken in einer Zeile", "/css2?family=Caveat:wght@400;700&family=Lora"], ["Originaldatei", "/datei/ofl/caveat/Caveat%5Bwght%5D.ttf"], ["Kleine Vorschau als Web-Schrift", "/vorschau/ofl/caveat.woff2?text=Hallo"],
    ["Lizenztext einer Schrift", "/lizenz/ofl/caveat"], ["Symbol als SVG", "/symbol/lucide/house.svg?farbe=2f7df6&groesse=48"], ["Lizenztext", "/lizenztext/mit"]];
  const MCP = [["MCP über HTTP", "/api/v1/mcp"]];
  const API = [
    ["Schriften suchen", "/api/v1/schriften?q=verspielt&sprache=de"], ["Schriften nach dem Sinn suchen", "/api/v1/schriften?q=alte%20Zeitung&bedeutung=aehnlich"], ["Eine Schrift", "/api/v1/schriften/ofl/caveat"], ["Paket einer Schrift", "/api/v1/schriften/ofl/caveat/paket?art=web&zeichen=deutsch"], ["Paket aller Favoriten", "/api/v1/favoriten/paket?art=web"], ["Themen", "/api/v1/themen"], ["Kategorien", "/api/v1/kategorien"], ["Sprachen", "/api/v1/sprachen"], ["Lizenzen", "/api/v1/lizenzen"],
    ["Symbole suchen", "/api/v1/symbole?q=haus&stil=linie"], ["Symbole nach dem Sinn suchen", "/api/v1/symbole?q=Geld%20sparen&bedeutung=aehnlich"], ["Ein Symbol", "/api/v1/symbole/lucide/house"], ["Sets", "/api/v1/symbolsets"], ["Icon-Fonts", "/api/v1/schriftsaetze"], ["Eigene Mischungen", "/api/v1/mischungen"], ["Updates", "/api/v1/updates"], ["Bestand", "/api/v1/bestand"]];
</script>

<div class="rollen verw">
  <h2>Schriften</h2>
  <p>Die Suche versteht Namen, Stimmungen, Einsatzzwecke, Sprachen und Gestalter, auch zusammen: "verspielt handschrift türkisch". Filter links schränken weiter ein.</p>
  <p>Was dir nicht gefällt, blendest du mit dem durchgestrichenen Auge aus. Die Datei bleibt, eingebundene Seiten laufen weiter. Die Taste mit dem Auge über der Liste zeigt alles Ausgeblendete.</p>
  <p>Zum Einbinden kopierst du die CSS-Adresse in deine Seite. Der Browser lädt davon nur die Zeichen, die er braucht.</p>
  <p>Der Stern merkt eine Schrift als Favorit. Kategorien änderst du rechts von Hand: Das x nimmt eine weg, "Kategorie" ergänzt eine. Deine Änderung bleibt auch bei jedem neuen Einlesen.</p>
  <p>Ein Paket enthält Schriftdateien, Lizenz und beim Web auch CSS und ein Musterblatt. Wählst du nur "Deutsch", wird die Datei deutlich kleiner, fremde Zeichen fehlen dann aber.</p>
  <p>Die schmalen Streifen neben den Seitenleisten lassen sich ziehen. Ein Doppelklick stellt die alte Breite wieder her.</p>
  <h2>Eigene Schriften</h2>
  <p>Über das Plus in der Liste lädst du Dateien hoch oder holst die Schrift eines GitHub-Projekts. Bis zum Übernehmen steht sie nur zur Ansicht da. Die Lizenz liest Fontify aus der Datei, ändern kannst du sie jederzeit.</p>
  <p>Löschen lässt sich nur Eigenes, und zwar auf der Seite der Schrift. Die Sammlung selbst bleibt unverändert.</p>
  <h2>Themen</h2>
  <p>Ein Thema fasst Schriften mit ihren Rollen zusammen, etwa Überschrift, Fließtext und Notiz. Fünf Musterseiten zeigen, wie sie zusammen wirken; jeden Text darauf kannst du anklicken und ändern. Eine einzige CSS-Zeile bindet das ganze Thema ein und folgt späteren Änderungen.</p>
  <h2>Symbole</h2>
  <p>Gesucht wird auf Deutsch und Englisch über alle Sets. Ein Klick auf ein Set schränkt ein, das Auge daneben schaltet es ganz ab. Beim Überfahren eines Symbols kopierst du sein SVG oder nimmst es mit Plus in deine Icon-Font.</p>
  <p>Die Taste / springt in die Suche, Escape leert sie.</p>
  <h2>Semantische Suche</h2>
  <p>Ist die Leitstelle eingerichtet, findet die Suche auch, was dem Sinn nach passt. Unter den Worttreffern steht dann "Ähnliche Bedeutung": Zu "Geld sparen" kommen Geldbörse, Münzen und Tresor.</p>
  <p>Für freie Sätze drückst du Enter oder den Zauberstab. Ein Sprachmodell nennt dann passende Bildbegriffe, bei Schriften passende Kategorien. Ein Klick auf einen Begriff sucht nur danach.</p>
  <p>Beschreibungen übersetzt Fontify beim ersten Öffnen einer Schrift und merkt sie sich. "Original" zeigt den ursprünglichen Text.</p>
  <h2>Werkstatt: Icon-Font</h2>
  <p>Hier passt du jedes Symbol an: Linie, Größe, Drehung, Farbe. Eigene Farben merkst du dir in der Palette, sie gelten auch bei den Symbolen. Das Original bleibt erhalten. Eigene SVG ziehst du einfach ins Fenster.</p>
  <p>Jedes Symbol behält für immer seine Nummer. Entfernst du eines, zeigen eingebundene Seiten nie ein falsches.</p>
  <p>Bei Symbolen mit eigenen Farben werden Farbverläufe zu einer Fläche in der mittleren Farbe.</p>
  <h2>Werkstatt: Schrift</h2>
  <p>Eine eigene Schrift beginnt mit einer Grundschrift. Aus bis zu fünf weiteren nimmst du einzelne Zeichen oder ganze Gruppen dazu, etwa die Ziffern. Liefern zwei dasselbe Zeichen, gilt die untere in der Liste.</p>
  <p>"Angleichen" macht die Zeichen so hoch wie in der Grundschrift. Bei "Stärken" wählst du feste Schnitte, oder du lässt die Schrift variabel. Das geht nur mit einer einzigen variablen Schrift, ohne Zeichen aus anderen.</p>
  <p>Nach dem Bauen steht sie bei deinen eigenen Schriften im Katalog. Baust du sie später neu, bleiben ihre Adressen gleich. Löschst du den Plan, bleibt die gebaute Schrift.</p>
  <p>Die Umrisse gibt es als UFO, ein offenes Format, das Programme zum Zeichnen von Schriften lesen.</p>
  <h2>Updates</h2>
  <p>Einmal in der Woche sieht Fontify nach, ob es in der Sammlung oder bei den Symbolen Neues gibt. Die Zahl am Zahnrad sagt, wie viel. Übernommen wird erst, wenn du auf der Seite Updates zustimmst. Wie oft nachgesehen wird, stellst du unter Sammlung ein.</p>
  <p>Dort siehst du die bisherige und die neue Schrift übereinander. Mit "Behalten" bleibt eine Schrift genau so, wie sie ist, auch auf allen Seiten, die sie einbinden. Mit "Erneuern" folgt sie wieder der Sammlung.</p>
  <h2>Lizenzen</h2>
  <p>Fontify prüft, ob sich die Lizenzen einer Icon-Font oder einer gemischten Schrift vertragen, und schlägt sonst Ersatz vor. Jedes Paket enthält die Liste der Urheber und die Lizenztexte. Das ist eine Hilfe, keine Rechtsberatung.</p>
  <h2>Offene Adressen</h2>
  <p class="unter">Ohne Anmeldung, nur lesend, von jeder Seite aus einbindbar</p>
  {@render tabelle(OFFEN)}
  <h2>KI anbinden (MCP)</h2>
  <p>Unter dieser Adresse kann eine KI Schriften und Symbole suchen, Favoriten merken und Themen anlegen oder ändern. Löschen, Hochladen, Bauen und Updates bleiben dir vorbehalten. Dasselbe gilt für andere Apps mit einem App-Schlüssel.</p>
  {@render tabelle(MCP)}
  <h2>API</h2>
  <p class="unter">Antworten kommen als JSON</p>
  {@render tabelle(API)}
</div>

{#snippet tabelle(zeilen: string[][])}
  {#each zeilen as [titel, weg] (weg)}<div class="zeile"><div class="adressen"><span>{titel}</span><code>{weg}</code></div><div class="rechts"><button class="kn nur" title="Adresse kopieren" aria-label="Adresse kopieren" onclick={() => kopiert(location.origin + weg, "Adresse")}><i class="fa-solid fa-copy"></i></button></div></div>{/each}
{/snippet}
