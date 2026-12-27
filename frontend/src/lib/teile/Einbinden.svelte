<script lang="ts">
  // Code zum Einbinden, je Reiter ein Weg, mit Taste zum Kopieren.
  import { kopiert } from "../aktionen";
  let { wege }: { wege: { titel: string; code: string }[] } = $props();
  let gewaehlt = $state(0);
  const weg = $derived(wege[Math.min(gewaehlt, wege.length - 1)]);
</script>

<h3>Einbinden</h3>
{#if wege.length > 1}<div class="seg">{#each wege as w, i (w.titel)}<button class={["segteil", { an: w === weg }]} onclick={() => (gewaehlt = i)}>{w.titel}</button>{/each}</div>{/if}
<code>{weg.code}</code>
<button class="kn" onclick={() => kopiert(weg.code, weg.titel)}><i class="fa-solid fa-copy"></i>Kopieren</button>
