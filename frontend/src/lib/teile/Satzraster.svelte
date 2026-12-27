<script lang="ts">
  import { codepunkt } from "../format";
  import type { Satz } from "../typen";
  import Bild from "./Bild.svelte";
  let { satz, gewaehlt = "", onwahl }: { satz: Satz; gewaehlt?: string; onwahl: (id: string) => void } = $props();
  const streit = $derived(new Set(satz.pruefung.konflikte.flatMap((k) => k.zeichen)));
</script>

{#if satz.zeichen.length}
  <div class="mein">
    {#each satz.zeichen as z (z.id)}
      <button class={{ an: z.id === gewaehlt, streit: streit.has(z.id) }} title={z.name} onclick={() => onwahl(z.id)}><Bild svg={z.bild} alt={z.name} /><span>{codepunkt(z.zeichen)}</span></button>
    {/each}
  </div>
{/if}
