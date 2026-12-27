<script lang="ts" module>
  export type Fassung = "alt" | "beide" | "neu";
</script>
<script lang="ts">
  // Bisherige und neue Fassung einer Schrift übereinander, genau an den Zeichen, die sich ändern.
  import { ansicht } from "../ansicht.svelte";
  import { codepunkt, menge } from "../format";
  import type { Neuerungsblick, Schnittvergleich } from "../typen";
  import { vorschau } from "../vorschau";
  import { bezeichnende } from "../zeichen";
  let { blick, schnitt, staerke, fassung }: { blick: Neuerungsblick; schnitt: Schnittvergleich; staerke: number; fassung: Fassung } = $props();

  const GROSS = 48, KLEIN = 96;                 // so viele Zeichen zeigt ein Abschnitt höchstens
  const u = $derived(schnitt.unterschied);
  // Eine Schrift für ein anderes Schriftsystem zeigt zuerst dessen Zeichen, danach die lateinischen
  const EIGENES: [number, number][] = [[0x530, 0x1dff], [0x2c80, 0x2dff], [0x3040, 0xa6ff], [0xa800, 0xab2f], [0xab70, 0xd7ff], [0x10000, 0x1cfff]];
  const probe = $derived.by(() => {
    const eigen = bezeichnende(blick.zeichen.flatMap(([v, b]) => EIGENES.map(([ev, eb]): [number, number] => [Math.max(v, ev), Math.min(b, eb)]).filter(([x, y]) => x <= y)), KLEIN / 2);
    return [...eigen, ...bezeichnende(blick.zeichen, KLEIN - eigen.length, eigen)];
  });
  const sichtbar = (liste: number[]) => liste.filter((c) => !/[\p{C}\p{Z}\p{M}]/u.test(String.fromCodePoint(c)));
  const abschnitte = $derived((schnitt.neu
    ? [{ titel: "Zeichen", klein: true, alt: false, neu: true, zeichen: probe.map((z) => z.codePointAt(0)!) }]
    : [{ titel: "Anders gezeichnet", klein: false, alt: true, neu: true, zeichen: sichtbar(u.anders) },
       { titel: "Andere Laufweite", klein: false, alt: true, neu: true, zeichen: sichtbar(u.breite.filter((c) => !u.anders.includes(c))) },
       { titel: "Neu dazu", klein: true, alt: false, neu: true, zeichen: sichtbar(u.neu) },
       { titel: "Entfällt", klein: true, alt: true, neu: false, zeichen: sichtbar(u.weg) }]).filter((a) => a.zeichen.length));
  const grenze = (klein: boolean) => (klein ? KLEIN : GROSS);

  // Eine neue Schrift ohne lateinische Buchstaben zeigt statt des Probetextes ihre eigenen Zeichen
  const hat = (z: string) => blick.zeichen.some(([von, bis]) => z.codePointAt(0)! >= von && z.codePointAt(0)! <= bis);
  const satz = $derived(!schnitt.neu || [...ansicht.probetext].filter((z) => z !== " ").every(hat) ? ansicht.probetext : probe.slice(0, 24).join(" "));

  let ohne = $state(false);
  const kennung = $derived(blick.neuerung.kennung);
  /** Setzt die Schriftart, sobald ihre kleine Datei da ist; bis dahin bleibt der Platz leer. */
  const gesetzt = (welche: "vorschau" | "neuerung", text: string) => (el: HTMLElement) => {
    let gilt = true;
    el.style.visibility = "hidden";
    vorschau(kennung, text, schnitt.staerke, schnitt.kursiv, welche).then((name) => { if (gilt) { el.style.fontFamily = `"${name}"`; el.style.visibility = ""; } }, () => { if (gilt) ohne = true; });
    return () => { gilt = false; };
  };
</script>

{#snippet lagen(text: string, alle: string, alt: boolean, neu: boolean)}
  {const beide = $derived(alt && neu)}
  {#if alt && (!beide || fassung !== "neu")}<p class={{ alt: beide && fassung === "beide" }} {@attach gesetzt("vorschau", alle)}>{text}</p>{/if}
  {#if neu && (!beide || fassung !== "alt")}<p class={{ neu: beide && fassung === "beide" }} {@attach gesetzt("neuerung", alle)}>{text}</p>{/if}
{/snippet}

<div class="rollen vergleich" style:font-weight={staerke} style:font-style={schnitt.kursiv ? "italic" : "normal"}>
  {#if ohne}<span class="unter">Die Vorschau lässt sich gerade nicht laden.</span>{/if}
  {#each abschnitte as a (a.titel)}
    {const gezeigt = $derived(a.zeichen.slice(0, grenze(a.klein)))}
    {const alle = $derived(gezeigt.map((c) => String.fromCodePoint(c)).join(""))}
    <section><h3>{a.titel}</h3>
      <div class={["zeichen", { klein: a.klein }]}>{#each gezeigt as c (c)}<div class="zk" title="U+{codepunkt(c).toUpperCase()}">{@render lagen(String.fromCodePoint(c), alle, a.alt, a.neu)}</div>{/each}</div>
      {#if a.zeichen.length > gezeigt.length}<span class="unter">und {menge(a.zeichen.length - gezeigt.length, "weiteres Zeichen", "weitere Zeichen")}</span>{/if}</section>
  {/each}
  <section><h3>Im Text</h3><div class="vgl">{@render lagen(satz, satz, !schnitt.neu, true)}</div></section>
</div>

<style>
  .vergleich { padding: 32px clamp(12px, 5%, 90px); color: var(--f-probe); display: grid; gap: 34px; align-content: start; font-synthesis: none; }
  h3 { margin: 0 0 10px; font-size: calc(16 * var(--e)); font-style: normal; }
  .unter { font-weight: 500; font-style: normal; display: block; margin-top: 8px; }
  .zeichen { display: grid; grid-template-columns: repeat(auto-fill, minmax(calc(150 * var(--e)), 1fr)); gap: 8px; }
  .zeichen.klein { grid-template-columns: repeat(auto-fill, minmax(calc(74 * var(--e)), 1fr)); }
  .zk { height: calc(180 * var(--e)); background: var(--f-flaeche); border-radius: 4px; display: grid; place-items: center; font-size: calc(112 * var(--e)); line-height: 1.2; overflow: hidden; isolation: isolate; }
  .klein .zk { height: calc(74 * var(--e)); font-size: calc(40 * var(--e)); }
  .zk p, .vgl p { grid-area: 1 / 1; }
  .zk p { white-space: nowrap; }
  .vgl { display: grid; font-size: calc(44 * var(--e)); line-height: 1.25; isolation: isolate; background: var(--f-grund); }
  .vgl p { overflow-wrap: anywhere; min-width: 0; }
  .alt { color: var(--f-bisher); }
  .neu { color: var(--f-neu); mix-blend-mode: var(--f-mischen); }
  @media (max-width: 699px) {
    .vergleich { padding: 16px 12px 24px; gap: 24px; }
    .zeichen { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .zeichen.klein { grid-template-columns: repeat(5, minmax(0, 1fr)); }
    .zk { height: calc(120 * var(--e)); font-size: calc(76 * var(--e)); }
    .klein .zk { height: calc(62 * var(--e)); font-size: calc(32 * var(--e)); }
    .vgl { font-size: calc(30 * var(--e)); }
  }
</style>
