<script lang="ts">
  // Farbe eines Symbols: feste Wahl (Textfarbe, Originalfarben), eigene Farben, ganze Palette, jede freie Farbe.
  import { onMount } from "svelte";
  import { versuchen } from "../aktionen";
  import { farbeMerken, farben, farbenLaden } from "../farben.svelte";
  import { PALETTE, STUFEN } from "../palette";
  interface Fest { wert: string; titel: string; bunt?: boolean }
  let { wert, onwahl, feste, gesperrt = false }: { wert: string; onwahl: (farbe: string) => void; feste: Fest[]; gesperrt?: boolean } = $props();
  const HEX = /^#[0-9a-f]{6}$/;
  let tafel: HTMLElement, taste: HTMLElement;
  let offen = $state(false);
  const frei = $derived(HEX.test(wert) ? wert : (farben.meine[0] ?? PALETTE[8].toene[4]));
  const gemerkt = $derived(farben.meine.includes(wert));
  onMount(() => void versuchen(farbenLaden));

  // Die Tafel liegt über allem und bleibt im Fenster, auch neben schmalen Seitenleisten
  function legen() {
    const t = taste.getBoundingClientRect(), b = tafel.getBoundingClientRect(), rand = 8;
    tafel.style.left = `${Math.max(rand, Math.min(t.left, innerWidth - b.width - rand))}px`;
    tafel.style.top = `${Math.max(rand, Math.min(t.bottom + 6, innerHeight - b.height - rand))}px`;
  }
  function umschalten() { tafel.togglePopover(); if (offen) legen(); }
  function eingeben(e: Event & { currentTarget: HTMLInputElement }) {
    const text = "#" + e.currentTarget.value.trim().toLowerCase().replace(/^#/, "").replace(/^(.)(.)(.)$/, "$1$1$2$2$3$3");
    if (HEX.test(text)) onwahl(text); else e.currentTarget.value = frei;
  }
  const Pipette = (globalThis as { EyeDropper?: new () => { open(): Promise<{ sRGBHex: string }> } }).EyeDropper;
  async function aufnehmen() { try { onwahl((await new Pipette!().open()).sRGBHex.toLowerCase()); } catch { /* abgebrochen */ } }
</script>

<svelte:window onresize={() => { if (offen) legen(); }} />
<span class="farbwahl">
  {#each feste as f (f.wert)}{@render feld(f.wert, f.titel, f.wert === wert, f.bunt)}{/each}
  {#each farben.meine.slice(0, 8) as f (f)}{@render feld(f, f, f === wert)}{/each}
  <button class={["kn", { an: offen }]} bind:this={taste} disabled={gesperrt} aria-expanded={offen} onclick={umschalten}><i class="fa-solid fa-palette"></i>Palette</button>
</span>
<div class="farbtafel" popover="auto" bind:this={tafel} ontoggle={(e) => { offen = e.newState === "open"; if (offen) legen(); }}>
  <h3>Meine Farben</h3>
  <div class="meine-farben">{#each farben.meine as f (f)}{@render feld(f, f, f === wert)}{/each}
    <button class="dazu" title="{frei} merken" aria-label="{frei} merken" disabled={gemerkt || !HEX.test(wert)} onclick={() => versuchen(() => farbeMerken(wert, true))}><i class="fa-solid fa-plus"></i></button></div>
  <h3>Palette</h3>
  <div class="palette">{#each PALETTE as r (r.name)}<div>{#each r.toene as f, i (f)}{@render feld(f, `${r.name} ${STUFEN[i]}, ${f}`, f === wert)}{/each}<span class="luecke"></span>{#each r.kraeftig as f, i (i)}{@render feld(f, `${r.name} kräftig, ${f}`, f === wert)}{/each}</div>{/each}</div>
  <div class="freie-farbe"><input type="color" name="freie-farbe" aria-label="Freie Farbe" title="Freie Farbe" value={frei} oninput={(e) => onwahl(e.currentTarget.value)} />
    <label class="feld"><input name="farbwert" aria-label="Farbwert" maxlength="7" spellcheck="false" value={frei} onchange={eingeben} /></label>
    {#if Pipette}<button class="kn nur" title="Farbe vom Bildschirm aufnehmen" aria-label="Farbe vom Bildschirm aufnehmen" onclick={aufnehmen}><i class="fa-solid fa-eye-dropper"></i></button>{/if}
    <button class="kn" disabled={!HEX.test(wert)} onclick={() => versuchen(() => farbeMerken(wert, !gemerkt))}><i class="fa-{gemerkt ? 'solid' : 'regular'} fa-star"></i>{gemerkt ? "Entfernen" : "Merken"}</button></div>
</div>

{#snippet feld(f: string, titel: string, an: boolean, bunt = false)}
  <button class={["farbe", { an, original: bunt }]} style:--farbe={HEX.test(f) ? f : "var(--f-text)"} title={titel} aria-label={titel} aria-pressed={an} disabled={gesperrt} onclick={() => onwahl(f)}>{#if an}<i class="fa-solid fa-check"></i>{/if}</button>
{/snippet}
