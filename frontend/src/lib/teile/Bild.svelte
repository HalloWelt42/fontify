<script lang="ts">
  // Ein Symbol als eigenes Bild: So kann nichts darin die Seite verändern, und gleiche Kennungen in zwei Symbolen stören
  // einander nicht. `farbe` gilt, wo das Symbol der Textfarbe folgt; `linie` ist die Linienbreite im Raster 24.
  import { textfarbe } from "../farbe.svelte";

  let { svg, farbe = "", linie = 2, groesse = 0, alt = "" }: { svg: string; farbe?: string; linie?: number; groesse?: number; alt?: string } = $props();

  const quelle = $derived.by(() => {
    let text = svg.replace("<svg", `<svg color="${farbe || textfarbe()}"`);
    if (linie !== 2) {
      const hoehe = Number(/viewBox="\S+ \S+ \S+ ([\d.]+)"/.exec(svg)?.[1] ?? 24);
      text = text.replace(">", `><style>[stroke-width]{stroke-width:${(linie * hoehe) / 24}px}</style>`);
    }
    return `data:image/svg+xml,${encodeURIComponent(text)}`;
  });
</script>

<img src={quelle} {alt} draggable="false" style:width={groesse ? `${groesse}px` : null} style:height={groesse ? `${groesse}px` : null} />
