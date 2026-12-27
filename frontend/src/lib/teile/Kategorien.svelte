<script lang="ts">
  // Einordnung einer Schrift, von Hand änderbar: x nimmt eine Kategorie weg, das Feld ergänzt eine.
  import { versuchen } from "../aktionen";
  import { einordnen, kategorieName, stamm } from "../listen.svelte";
  import type { Einordnung } from "../typen";
  let { kennung, einordnung, ongeaendert }: { kennung: string; einordnung: Einordnung[]; ongeaendert: () => unknown } = $props();
  const FEST = new Set(["beliebtheit", "verbreitung"]);      // kommen aus den Nutzungszahlen
  const waehlbar = $derived(stamm.gruppen.filter((g) => !FEST.has(g.id)).flatMap((g) => g.kategorien.map((k) => ({ ...k, gruppe: g.de }))));
  const bekannt = $derived(new Set(waehlbar.map((k) => k.id)));
  const da = $derived(einordnung.filter((e) => bekannt.has(e.kategorie)));
  let text = $state("");
  let offen = $state(false);
  let feld = $state<HTMLInputElement>();
  const vorschlaege = $derived.by(() => {
    const vorhanden = new Set(da.map((e) => e.kategorie)), q = text.trim().toLowerCase();
    return waehlbar.filter((k) => !vorhanden.has(k.id) && (!q || k.de.toLowerCase().includes(q))).slice(0, 7);
  });
  async function setzen(id: string, an: boolean) {
    if (!(await versuchen(() => einordnen(kennung, id, an)))) return;
    text = "";
    await ongeaendert();
  }
</script>

<div class="chips">
  {#each da as e (e.kategorie)}<span class="chip">{kategorieName(e.kategorie)}<button title="{kategorieName(e.kategorie)} entfernen" aria-label="{kategorieName(e.kategorie)} entfernen" onclick={() => setzen(e.kategorie, false)}><i class="fa-solid fa-xmark"></i></button></span>{/each}
  <span class="neu"><button class={["chip", { an: offen }]} aria-expanded={offen} onclick={() => { offen = !offen; if (offen) setTimeout(() => feld?.focus()); }}><i class="fa-solid fa-plus"></i>Kategorie</button></span>
</div>
{#if offen}
  <label class="feld katfeld"><input name="kategorie" placeholder="Kategorie suchen" autocomplete="off" bind:this={feld} bind:value={text}
    onkeydown={(e) => { if (e.key === "Enter" && vorschlaege[0]) void setzen(vorschlaege[0].id, true); if (e.key === "Escape") offen = false; }} /></label>
  <ul class="katliste">{#each vorschlaege as k (k.id)}<li><button class="li" onclick={() => setzen(k.id, true)}><span>{k.de}</span><em>{k.gruppe}</em></button></li>{/each}</ul>
{/if}
