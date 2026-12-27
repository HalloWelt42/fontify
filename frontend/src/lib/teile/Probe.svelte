<script lang="ts">
  // Text in einer Schrift der Sammlung. Geladen wird erst, wenn die Zeile in die Nähe des Fensters kommt.
  import type { Treffer } from "../typen";
  import { vorschau } from "../vorschau";
  let { schrift, text, groesse, staerke = 400, kursiv = false, unterstrichen = false, umbruch = false }:
    { schrift: Pick<Treffer, "kennung" | "variabel" | "kursiv">; text: string; groesse: number; staerke?: number; kursiv?: boolean; unterstrichen?: boolean; umbruch?: boolean } = $props();
  const zeile = $derived(`calc(${Math.round(groesse * (umbruch ? 1.4 : 1.73))} * var(--e))`);
  let feld: HTMLElement;
  let nah = $state(false);
  let familie = $state("");
  let fehlt = $state(false);

  $effect(() => {
    const b = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) { nah = true; b.disconnect(); } }, { rootMargin: "500px 0px" });
    b.observe(feld);
    return () => b.disconnect();
  });
  $effect(() => {
    if (!nah) return;
    let gilt = true;
    // eine verstellbare Stärke folgt dem Regler ohne neues Laden
    vorschau(schrift.kennung, text, schrift.variabel ? 400 : staerke, kursiv && schrift.kursiv)
      .then((n) => { if (gilt) { familie = n; fehlt = false; } }, () => { if (gilt) fehlt = true; });
    return () => { gilt = false; };
  });
</script>

<p class={["probe", { umbruch, wartet: !familie && !fehlt }]} bind:this={feld} style:font-family={familie ? `"${familie}"` : null} style:font-size="calc({groesse} * var(--e))"
  style:line-height={zeile} style:height={umbruch ? null : zeile} style:font-weight={staerke}
  style:font-style={kursiv && !schrift.kursiv ? "italic" : null} style:text-decoration={unterstrichen ? "underline" : null}>{fehlt ? "Vorschau nicht verfügbar" : text}</p>
