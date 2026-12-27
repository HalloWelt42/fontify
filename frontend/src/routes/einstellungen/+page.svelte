<script lang="ts">
  // Verwaltung: Bestand, Aufträge, Protokoll, die Einstellungen der App und die Hilfe. Welche Seite offen ist, steht in der Adresse.
  import { page } from "$app/state";
  import { einstellungen, einstellungenLaden } from "appkern-oberflaeche";
  import { versuchen } from "$lib/aktionen";
  import { breite } from "$lib/ansicht.svelte";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import { updates } from "$lib/updates.svelte";
  import Auftraege from "./Auftraege.svelte";
  import Bestand from "./Bestand.svelte";
  import Felder from "./Felder.svelte";
  import Hilfe from "./Hilfe.svelte";
  import Protokoll from "./Protokoll.svelte";
  void versuchen(einstellungenLaden);
  const gruppe = $derived(page.url.searchParams.get("gruppe") ?? "bestand");
  const gruppen = $derived([...new Set(einstellungen.felder.map((f) => f.gruppe ?? "Allgemein"))]);
  // am Telefon liegen die Gruppen nebeneinander; die offene soll zu sehen sein
  let leiste: HTMLElement;
  $effect(() => { if (gruppe && gruppen) leiste.querySelector(".an")?.scrollIntoView({ block: "nearest", inline: "center" }); });
  const FEST = [["bestand", "fa-database", "Bestand"], ["auftraege", "fa-list-check", "Aufträge"], ["protokoll", "fa-clock-rotate-left", "Protokoll"], ["hilfe", "fa-circle-question", "Hilfe & API"]];
</script>

<div class="leib links" style:--links={breite("verwaltung")}>
  <aside bind:this={leiste}>
    <h3>Verwaltung</h3>
    <a class="li nur-telefon" href="/werkstatt"><i class="fa-solid fa-screwdriver-wrench"></i><span>Werkstatt</span></a>
    {#each FEST as [wert, symbol, titel] (wert)}<a class={["li", { an: gruppe === wert }]} href="/einstellungen?gruppe={wert}"><i class="fa-solid {symbol}"></i><span>{titel}</span></a>{/each}
    <a class="li" href="/updates"><i class="fa-solid fa-rotate"></i><span>Updates</span>{#if updates.stand?.anzahl}<em>{updates.stand.anzahl}</em>{/if}</a>
    <h3>Einstellungen</h3>
    {#each gruppen as g (g)}<a class={["li", { an: gruppe === g }]} href="/einstellungen?gruppe={encodeURIComponent(g)}"><i class="fa-solid fa-sliders"></i><span>{g}</span>{#if einstellungen.felder.some((f) => (f.gruppe ?? "Allgemein") === g && f.name in einstellungen.entwurf)}<em>geändert</em>{/if}</a>{/each}
  </aside>
  <Anfasser name="verwaltung" seite="links" />
  <main>
    {#if gruppe === "bestand"}<Bestand />{:else if gruppe === "auftraege"}<Auftraege />{:else if gruppe === "protokoll"}<Protokoll />{:else if gruppe === "hilfe"}<Hilfe />{:else}<Felder {gruppe} />{/if}
  </main>
</div>
