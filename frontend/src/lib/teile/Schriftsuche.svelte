<script lang="ts">
  // Kleine Suche zum Auswählen einer Schrift, jede in sich selbst geschrieben. Ohne Eingabe: Favoriten, sonst Beliebtes.
  import { abfrage, hole } from "appkern-oberflaeche";
  import type { Ergebnis, Treffer } from "../typen";
  import Probe from "./Probe.svelte";
  let { onwahl, gewaehlt = "" }: { onwahl: (t: Treffer) => void; gewaehlt?: string } = $props();
  let text = $state("");
  let treffer = $state.raw<Treffer[]>([]);
  $effect(() => {
    const q = text.trim();
    let gilt = true;
    const holen = (mehr: object) => hole<Ergebnis>("/schriften" + abfrage({ q, anzahl: 30, ...mehr }));
    const takt = setTimeout(async () => {
      try {
        let e = await holen(q ? {} : { meine: "favorit" });
        if (!q && !e.gesamt) e = await holen({ sortierung: "beliebt" });
        if (gilt) treffer = e.treffer;
      } catch { if (gilt) treffer = []; }
    }, q ? 200 : 0);
    return () => { gilt = false; clearTimeout(takt); };
  });
  const feld = (f: HTMLInputElement) => { if (matchMedia("(hover: hover)").matches) f.focus(); };
</script>

<div class="schriftsuche">
  <label class="feld"><i class="fa-solid fa-magnifying-glass"></i><input name="schriftsuche" placeholder="Schrift suchen" autocomplete="off" bind:value={text} {@attach feld} /></label>
  <ul>{#each treffer as t (t.kennung)}<li><button class={["wahlzeile", { an: t.kennung === gewaehlt }]} title={t.name} onclick={() => onwahl(t)}><Probe schrift={t} text={t.name} groesse={21} /></button></li>{:else}<li class="unter">Keine Schrift passt dazu.</li>{/each}</ul>
</div>
