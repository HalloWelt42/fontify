<script lang="ts">
  // Schrift zum Mitnehmen: Ziel, Stärken und Zeichen wählen; die Größe steht vor dem Laden da.
  import { abfrage, hole } from "appkern-oberflaeche";
  import { herunterladen, versuchen } from "../aktionen";
  import { groesse } from "../format";
  let { kennung, staerken }: { kennung: string; staerken: number[] } = $props();
  const ARTEN = [["web", "Web"], ["desktop", "Desktop"], ["komplett", "Komplett"]] as const;
  const HINWEIS = { web: "WOFF2, CSS & Musterblatt", desktop: "Originaldateien", komplett: "Beides" };
  let art = $state<"web" | "desktop" | "komplett">("web");
  let gewaehlt = $state<number[]>([]);
  let zeichen = $state<string[]>([]);
  let dazu = $state("");
  let saetze = $state<{ id: string; name: string }[]>([]);
  let angaben = $state<{ groesse: number; original: number } | null>(null);
  let rechnet = $state(false);
  let laedt = $state(false);
  void versuchen(async () => { saetze = await hole("/zeichensaetze"); });

  const um = <T,>(liste: T[], w: T) => (liste.includes(w) ? liste.filter((x) => x !== w) : [...liste, w]);
  const anfrage = $derived(abfrage({ art, staerke: gewaehlt.map(String), ...(art === "desktop" ? {} : { zeichen, dazu: zeichen.length ? dazu : "" }) }));
  $effect(() => {
    const weg = `/schriften/${kennung}/paket/angaben${anfrage}`;
    let gilt = true;
    rechnet = true;
    const takt = setTimeout(() => hole<NonNullable<typeof angaben>>(weg).then((a) => { if (gilt) { angaben = a; rechnet = false; } }, () => { if (gilt) { angaben = null; rechnet = false; } }), 250);
    return () => { gilt = false; clearTimeout(takt); };
  });
</script>

<h3 id="paket">Paket</h3>
<div class="seg">{#each ARTEN as [wert, titel] (wert)}<button class={["segteil", { an: art === wert }]} aria-pressed={art === wert} onclick={() => (art = wert)}>{titel}</button>{/each}</div>
<span class="unter">{HINWEIS[art]}</span>
{#if staerken.length > 1}
  <h3>Stärken</h3>
  <div class="chips"><button class={["chip", { an: !gewaehlt.length }]} aria-pressed={!gewaehlt.length} onclick={() => (gewaehlt = [])}>Alle</button>{#each staerken as s (s)}<button class={["chip", { an: gewaehlt.includes(s) }]} aria-pressed={gewaehlt.includes(s)} onclick={() => (gewaehlt = um(gewaehlt, s))}>{s}</button>{/each}</div>
{/if}
{#if art !== "desktop"}
  <h3>Zeichen</h3>
  <div class="chips"><button class={["chip", { an: !zeichen.length }]} aria-pressed={!zeichen.length} onclick={() => (zeichen = [])}>Alle</button>{#each saetze.filter((z) => z.id !== "alle") as z (z.id)}<button class={["chip", { an: zeichen.includes(z.id) }]} aria-pressed={zeichen.includes(z.id)} onclick={() => (zeichen = um(zeichen, z.id))}>{z.name}</button>{/each}</div>
  {#if zeichen.length}<label class="feld dazu"><input name="dazu" placeholder="Dazu, etwa @ → ♥" maxlength="200" bind:value={dazu} /></label>{/if}
{/if}
<button class="kn paket" disabled={laedt} onclick={async () => { laedt = true; await versuchen(() => herunterladen(`/schriften/${kennung}/paket${anfrage}`)); laedt = false; }}>
  <i class="fa-solid fa-box"></i>Paket laden<em class={{ rechnet }}>{angaben ? groesse(angaben.groesse) : ""}</em></button>
{#if angaben && art === "web" && angaben.original > angaben.groesse}<span class="unter">statt {groesse(angaben.original)} im Original</span>{/if}
