<script lang="ts">
  // Schale nach Entwurf 03: Kopf mit Bereichen, Suche und Darstellung; am Telefon die Bereiche unten. Davor Einrichtung und
  // Anmeldung aus dem Appkern, solange die App sie braucht.
  import "@fontsource/barlow/400.css";
  import "@fontsource/barlow/500.css";
  import "@fontsource/barlow/600.css";
  import "@fortawesome/fontawesome-free/css/all.min.css";
  import "appkern-oberflaeche/marken.css";
  import "appkern-oberflaeche/rahmen.css";
  import "appkern-oberflaeche/anmeldung.css";
  import "appkern-oberflaeche/auswahl.css";
  import "$lib/marken.css";
  import "$lib/stil.css";
  import { onNavigate } from "$app/navigation";
  import { page } from "$app/state";
  import { Anmeldung, ausrichtenStarten, auftraege, auftraegeVerfolgen, Einrichtung, einzelton, fassungVerfolgen, sitzung, sitzungStarten } from "appkern-oberflaeche";
  import { onMount, type Snippet } from "svelte";
  import { ansichtMerken } from "$lib/ansicht.svelte";
  import { farbeVerfolgen } from "$lib/farbe.svelte";
  import Darstellung from "$lib/teile/Darstellung.svelte";
  import Suche from "$lib/teile/Suche.svelte";
  import Meldungen from "$lib/teile/Meldungen.svelte";
  import { updates, updatesVerfolgen } from "$lib/updates.svelte";

  let { children }: { children: Snippet } = $props();
  ansichtMerken();
  onNavigate(() => einzelton.anhalten());
  onMount(() => {
    const enden = [fassungVerfolgen(__APP_FASSUNG__), farbeVerfolgen(), ausrichtenStarten()];
    void sitzungStarten();
    return () => enden.forEach((e) => e?.());
  });
  const drin = $derived(!!sitzung.app && !sitzung.app.einrichtung_noetig && (sitzung.angemeldet || sitzung.app.anmeldung === "ohne"));
  $effect(() => { if (drin) return auftraegeVerfolgen(); });
  $effect(() => { if (drin) return updatesVerfolgen(); });

  const BEREICHE = [["/schriften", "fa-font", "Schriften"], ["/symbole", "fa-icons", "Symbole"], ["/themen", "fa-swatchbook", "Themen"], ["/werkstatt", "fa-screwdriver-wrench", "Werkstatt"]];
  // Am Telefon sucht, sieht und merkt man; die Werkstatt steht dort unter "Mehr"
  const FUSS = [["/schriften", "fa-font", "Schriften"], ["/symbole", "fa-icons", "Symbole"], ["/schriften?meine=favorit", "fa-star", "Favoriten"], ["/themen", "fa-swatchbook", "Themen"]];
  const favoriten = $derived(page.url.pathname === "/schriften" && page.url.searchParams.get("meine") === "favorit");
  const anFuss = (pfad: string) => (pfad.includes("?") ? favoriten : an(pfad) && !favoriten);
  const an = (pfad: string) => page.url.pathname.startsWith(pfad);
  const offen = $derived(auftraege.laufen + auftraege.warten);
  const neues = $derived(updates.stand?.anzahl ?? 0);
  const verwaltung = $derived(offen ? { zahl: offen, weg: "/einstellungen?gruppe=auftraege", titel: `Einstellungen, ${offen} Aufträge offen` }
    : { zahl: neues, weg: "/einstellungen", titel: neues ? `Einstellungen, ${neues} ${neues === 1 ? "Update" : "Updates"}` : "Einstellungen" });
</script>

<svelte:head><title>{BEREICHE.find(([p]) => an(p))?.[2] ?? (an("/updates") ? "Updates" : "Einstellungen")} - Fontify</title></svelte:head>

{#if !sitzung.geladen}
  <div class="nichts"><i class="fa-solid fa-font"></i></div>
{:else if !sitzung.app}
  <div class="nichts"><i class="fa-solid fa-plug-circle-xmark"></i><p>Fontify antwortet nicht. Sobald der Dienst wieder läuft, geht es von selbst weiter.</p></div>
{:else if sitzung.app.einrichtung_noetig}
  <Einrichtung />
{:else if !drin}
  <Anmeldung />
{:else}
  <div class="app" data-rahmen="app">
    <header class="kopf" data-rahmen="kopf">
      <a class="marke" href="/schriften"><img src="/symbol-klein.svg" alt="" />Fontify</a>
      <nav class="haupt-nav">{#each BEREICHE as [pfad, symbol, titel] (pfad)}<a class={{ an: an(pfad) }} href={pfad} title={titel}><i class="fa-solid {symbol}"></i><span>{titel}</span></a>{/each}</nav>
      <Suche />
      <Darstellung />
      <a class={["zr zahl-an", { an: an("/einstellungen") || an("/updates") }]} href={verwaltung.weg} title={verwaltung.titel} aria-label={verwaltung.titel}><i class="fa-solid fa-gear"></i>{#if verwaltung.zahl}<em>{verwaltung.zahl}</em>{/if}</a>
    </header>
    <Meldungen />
    <div data-rahmen="inhalt">{@render children()}</div>
    <nav class="fuss" data-rahmen="fuss">
      {#each FUSS as [pfad, symbol, titel] (pfad)}<a class={{ an: anFuss(pfad) }} href={pfad}><i class="fa-solid {symbol}"></i><span>{titel}</span></a>{/each}
      <a class={["zahl-an", { an: an("/einstellungen") || an("/werkstatt") || an("/updates") }]} href="/einstellungen"><i class="fa-solid fa-gear"></i><span>Mehr</span>{#if verwaltung.zahl}<em>{verwaltung.zahl}</em>{/if}</a>
    </nav>
  </div>
{/if}
