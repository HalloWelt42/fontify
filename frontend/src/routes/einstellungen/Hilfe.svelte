<script lang="ts">
  import { kopiert } from "$lib/aktionen";
  const OFFEN = [
    ["CSS einer Schrift", "/css/ofl/caveat.css"], ["Originaldatei", "/datei/ofl/caveat/Caveat%5Bwght%5D.ttf"], ["Kleine Vorschau als Web-Schrift", "/vorschau/ofl/caveat.woff2?text=Hallo"],
    ["Lizenztext einer Schrift", "/lizenz/ofl/caveat"], ["Symbol als SVG", "/symbol/lucide/house.svg?farbe=2f7df6&groesse=48"], ["Lizenztext", "/lizenztext/mit"]];
  const API = [
    ["Schriften suchen", "/api/v1/schriften?q=verspielt&sprache=de"], ["Eine Schrift", "/api/v1/schriften/ofl/caveat"], ["Kategorien", "/api/v1/kategorien"], ["Sprachen", "/api/v1/sprachen"], ["Lizenzen", "/api/v1/lizenzen"],
    ["Symbole suchen", "/api/v1/symbole?q=haus&stil=linie"], ["Ein Symbol", "/api/v1/symbole/lucide/house"], ["Sets", "/api/v1/symbolsets"], ["Icon-Fonts", "/api/v1/schriftsaetze"], ["Bestand", "/api/v1/bestand"]];
</script>

<div class="rollen verw">
  <h2>Schriften</h2>
  <p>Die Suche versteht Namen, Stimmungen, Einsatzzwecke, Sprachen und Gestalter, auch zusammen: "verspielt handschrift türkisch". Filter links schränken weiter ein.</p>
  <p>Was dir nicht gefällt, blendest du mit dem durchgestrichenen Auge aus. Die Datei bleibt, eingebundene Seiten laufen weiter. Die Taste mit dem Auge über der Liste zeigt alles Ausgeblendete.</p>
  <p>Zum Einbinden kopierst du die CSS-Adresse in deine Seite. Der Browser lädt davon nur die Zeichen, die er braucht.</p>
  <h2>Symbole</h2>
  <p>Gesucht wird auf Deutsch und Englisch über alle Sets. Ein Klick auf ein Set schränkt ein, das Auge daneben schaltet es ganz ab. Beim Überfahren eines Symbols kopierst du sein SVG oder nimmst es mit Plus in deine Icon-Font.</p>
  <p>Die Taste / springt in die Suche, Escape leert sie.</p>
  <h2>Werkstatt</h2>
  <p>Hier passt du jedes Symbol an: Linie, Größe, Drehung, Farbe. Das Original bleibt erhalten. Eigene SVG ziehst du einfach ins Fenster.</p>
  <p>Jedes Symbol behält für immer seine Nummer. Entfernst du eines, zeigen eingebundene Seiten nie ein falsches.</p>
  <p>Bei Symbolen mit eigenen Farben werden Farbverläufe zu einer Fläche in der mittleren Farbe.</p>
  <h2>Lizenzen</h2>
  <p>Fontify prüft, ob sich die Lizenzen einer Icon-Font vertragen, und schlägt sonst Ersatz vor. Jedes Paket enthält die Liste der Urheber und die Lizenztexte. Das ist eine Hilfe, keine Rechtsberatung.</p>
  <h2>Offene Adressen</h2>
  <p class="unter">Ohne Anmeldung, nur lesend, von jeder Seite aus einbindbar</p>
  {@render tabelle(OFFEN)}
  <h2>API</h2>
  <p class="unter">Antworten kommen als JSON</p>
  {@render tabelle(API)}
</div>

{#snippet tabelle(zeilen: string[][])}
  {#each zeilen as [titel, weg] (weg)}<div class="zeile"><div class="adressen"><span>{titel}</span><code>{weg}</code></div><div class="rechts"><button class="kn nur" title="Adresse kopieren" aria-label="Adresse kopieren" onclick={() => kopiert(location.origin + weg, "Adresse")}><i class="fa-solid fa-copy"></i></button></div></div>{/each}
{/snippet}
