<script lang="ts">
  // Die Lizenzen der gewählten Icon-Font: Anteile, was für das Ganze gilt, Unverträgliches mit Ersatz zum Antippen.
  import { hole, seitenFehler } from "appkern-oberflaeche";
  import { versuchen } from "../aktionen";
  import { lizenzName, satzVon } from "../listen.svelte";
  import type { Satz, Symbol } from "../typen";
  import { tauschen } from "../werkstatt.svelte";
  import Bild from "./Bild.svelte";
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
  <h3>Lizenzen</h3>
  <ul>{#each p.anteile as a (a.lizenz)}<li class="li"><span>{a.name}</span><em>{a.anzahl}</em></li>{/each}</ul>
  {#if p.lizenz && !p.konflikte.length}<div class="hinweis"><i class="fa-solid fa-circle-info"></i><span>Das Ganze steht unter {p.name}</span></div>{/if}
  {#if !p.kommerziell}<div class="hinweis"><i class="fa-solid fa-triangle-exclamation"></i><span>Nur nicht kommerziell nutzbar</span></div>{/if}
  {#each p.konflikte as k (k.lizenz)}<div class="hinweis"><i class="fa-solid fa-triangle-exclamation"></i><span>{k.grund}</span></div>{/each}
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
