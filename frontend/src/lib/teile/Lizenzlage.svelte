<script lang="ts">
  // Die Lizenzen der gewählten Icon-Font: Anteile, was für das Ganze gilt, Unverträgliches mit Ersatz zum Antippen.
  import { hole, seitenFehler } from "appkern-oberflaeche";
  import { versuchen } from "../aktionen";
  import { lizenzName, satzVon } from "../listen.svelte";
  import type { Satz, Symbol } from "../typen";
  import { tauschen } from "../werkstatt.svelte";
  import Bild from "./Bild.svelte";
  import Lizenzergebnis from "./Lizenzergebnis.svelte";
  let { satz }: { satz: Satz } = $props();
  const p = $derived(satz.pruefung);
  let ersatz = $state<{ zeichen: string; vorschlaege: Symbol[] }[]>([]);
  let fehler = $state("");
  const streit = $derived(p.konflikte.map((k) => k.zeichen.join()).join());

  $effect(() => {
    if (!streit) { ersatz = []; return; }
    hole<typeof ersatz>(`/schriftsaetze/${satz.id}/ersatz`).then((e) => { ersatz = e; fehler = ""; }, (f) => (fehler = seitenFehler(f)));
  });
</script>

{#if p.anteile.length}
  <Lizenzergebnis pruefung={p} />
  {#if fehler}<span class="fehler">{fehler}</span>{/if}
  {#each ersatz as e (e.zeichen)}
    {const z = $derived(satz.zeichen.find((x) => x.id === e.zeichen))}
    {#if z && e.vorschlaege.length}
      <div class="ersatz"><span>{z.name} ersetzen</span>
        {#each e.vorschlaege as v (v.satz)}
          <button title="{satzVon(v.satz)?.name ?? v.satz}, {lizenzName(satzVon(v.satz)?.lizenz ?? '')}" onclick={() => versuchen(() => tauschen(z.id, `${v.satz}:${v.name}`))}><Bild svg={v.svg} alt={v.name} /></button>
        {/each}
      </div>
    {/if}
  {/each}
{/if}
