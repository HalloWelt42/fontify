<script lang="ts">
  // Beschreibung einer Schrift. Die deutsche Fassung entsteht beim ersten Öffnen und bleibt gespeichert; bis dahin steht das Original da.
  import { untrack } from "svelte";
  import { versuchen } from "../aktionen";
  import { semantikLaden, uebersetzen } from "../listen.svelte";
  let { kennung, original, deutsch }: { kennung: string; original: string; deutsch: string } = $props();
  const LANG = 300;                          // ab so vielen Zeichen ist der Platz fest, damit beim Übersetzen nichts springt
  let text = $state(untrack(() => deutsch));
  let zeigt = $state<"de" | "original">(untrack(() => (deutsch ? "de" : "original")));
  let kann = $state(false);
  let laeuft = $state(false);
  let offen = $state(false);
  let absatz = $state<HTMLElement>();
  let gekuerzt = $state(false);

  async function holen(melden: boolean) {
    laeuft = true;
    const arbeit = async () => { text = await uebersetzen(kennung); zeigt = "de"; };
    if (melden) await versuchen(arbeit);
    else await arbeit().catch(() => undefined);   // von selbst begonnen: Das Original bleibt einfach stehen
    laeuft = false;
  }
  void semantikLaden().then((an) => { kann = an; if (an && !text) void holen(false); });
  $effect(() => {
    void [zeigt, text];
    if (!absatz) return;
    const messen = () => { if (absatz && !offen) gekuerzt = absatz.scrollHeight > absatz.clientHeight + 1; };
    const beobachter = new ResizeObserver(messen);
    beobachter.observe(absatz);
    messen();
    return () => beobachter.disconnect();
  });
</script>

<div class="beschreibung">
  <div class="bkopf"><h3>Beschreibung</h3>
    {#if laeuft}<span class="unter" title="Übersetzt"><i class="fa-solid fa-circle-notch fa-spin"></i><span>Übersetzt</span></span>{/if}
    {#if text || kann}<div class="seg"><button class={{ an: zeigt === "de" }} aria-pressed={zeigt === "de"} disabled={laeuft} onclick={() => { if (text) zeigt = "de"; else void holen(true); }}>Deutsch</button><button class={{ an: zeigt === "original" }} aria-pressed={zeigt === "original"} onclick={() => (zeigt = "original")}>Original</button></div>{/if}</div>
  <p class={{ offen, lang: original.length > LANG }} bind:this={absatz}>{zeigt === "de" ? text : original}</p>
  {#if gekuerzt || offen}<button class="mehr" aria-expanded={offen} onclick={() => (offen = !offen)}>{offen ? "Weniger" : "Mehr"}<i class="fa-solid {offen ? 'fa-chevron-up' : 'fa-chevron-down'}"></i></button>{/if}
</div>
