<script lang="ts">
  // Die gemischte Schrift in drei Textgrößen und als Zeichentafel. Jeder Teil hat seine Farbe; was keine Schrift mitbringt, bleibt blass.
  import { untrack } from "svelte";
  import { ansicht } from "../ansicht.svelte";
  import { probe } from "../mischung.svelte";
  import { bezeichnende } from "../zeichen";
  import type { Mischung } from "../typen";
  let { m, staerke, kursiv }: { m: Mischung; staerke: number; kursiv: boolean } = $props();

  const TEXTE = { kopf: "Rechnung 4711 & Lieferung am 24.12.2026", zeile: "Wer zahlt 1.280 Euro für 36 Bücher?",
    absatz: "Am 3. Oktober kamen 128 Gäste & 14 Hunde zum Herbstfest in den Garten. Fragen? Schreib an fest@garten.example, wir antworten in 2 Tagen." };
  const STELLEN = Object.keys(TEXTE) as (keyof typeof TEXTE)[];
  const GRUND = [..."AÄBCDEFGHIJKLMNOÖPQRSTUÜVWXYZaäbcdefghijklmnoöpqrsßtuüvwxyz0123456789&@?!.,;:()€%§"];
  const JE_TEIL = 40;                          // so viele weitere Zeichen zeigt die Tafel von jedem Teil
  const texte = $derived({ ...TEXTE, ...ansicht.mischtexte });

  const in_ = (bereiche: [number, number][], c: number) => bereiche.some(([von, bis]) => c >= von && c <= bis);
  const herkunft = (z: string) => m.teile.findIndex((t) => in_(t.zeichen, z.codePointAt(0)!));
  const tafel = $derived([...GRUND, ...new Set(m.teile.slice(1).flatMap((t) => bezeichnende(t.zeichen, JE_TEIL, GRUND)))].map((z) => ({ z, teil: herkunft(z) })).filter((x) => x.teil >= 0));
  const zeichen = $derived([...new Set([...Object.values(texte).join(""), ...tafel.map((x) => x.z)])].filter((z) => z !== " " && herkunft(z) >= 0).sort().join(""));

  // Jede Fassung bekommt ihren eigenen Namen; die alte bleibt stehen, bis die neue da ist
  let familie = $state("");
  let fehler = $state("");
  let rechnet = $state(false);
  let letzte: FontFace | undefined;
  let zaehler = 0;
  $effect(() => {
    const [stand, s, k, text] = [m.abdruck, staerke, kursiv, zeichen];
    const n = ++zaehler;
    if (!stand || !text) return;
    const spaet = setTimeout(() => { rechnet = true; }, 350);   // schnelle Antworten flackern nicht
    const takt = setTimeout(async () => {
      try {
        const neu = new FontFace(`Mischprobe-${n}`, await probe(untrack(() => m), s, k, text + " "));
        await neu.load();
        if (n !== zaehler) return;
        document.fonts.add(neu);
        familie = neu.family;
        if (letzte) document.fonts.delete(letzte);
        letzte = neu;
        fehler = "";
      } catch (f) { if (n === zaehler) fehler = f instanceof Error ? f.message : String(f); }
      finally { clearTimeout(spaet); if (n === zaehler) rechnet = false; }
    }, 60);
    return () => { clearTimeout(takt); clearTimeout(spaet); };
  });
  $effect(() => () => { zaehler++; if (letzte) document.fonts.delete(letzte); });

  const klasse = (teil: number) => (teil < 0 ? "fehlt" : teil && ansicht.herkunft ? `teil-${teil}` : "");
  /** Setzt den Text in Stücken gleicher Herkunft; beim Schreiben gehört der Inhalt dem Feld. */
  const inhalt = (stelle: keyof typeof TEXTE) => (el: HTMLElement) => {
    $effect(() => {
      const stuecke: [string, string][] = [];
      for (const z of texte[stelle]) {
        const k = z === " " ? (stuecke.at(-1)?.[0] ?? "") : klasse(herkunft(z));
        if (stuecke.at(-1)?.[0] === k) stuecke.at(-1)![1] += z;
        else stuecke.push([k, z]);
      }
      if (document.activeElement !== el) el.replaceChildren(...stuecke.map(([k, t]) => Object.assign(document.createElement("span"), { className: k, textContent: t })));
    });
  };
  function fertig(stelle: keyof typeof TEXTE, el: HTMLElement) {
    const neu = el.textContent?.trim() ?? "";
    const { [stelle]: _, ...rest } = ansicht.mischtexte;
    ansicht.mischtexte = neu && neu !== TEXTE[stelle] ? { ...rest, [stelle]: neu } : { ...rest };
  }
</script>

{#if !tafel.length || (fehler && !familie)}
  <div class="misch"><div class="nichts"><i class="fa-solid fa-font"></i><p>{fehler || m.hindernis || "Noch kein Zeichen gewählt"}</p></div></div>
{:else}
  {#if fehler}<div class="hinweis mischfehler"><i class="fa-solid fa-triangle-exclamation"></i><span>{fehler}</span></div>{/if}
  {#if !familie}<div class="mischwartet" role="status" aria-label="Vorschau wird gebaut"><i class="fa-solid fa-spinner fa-spin"></i></div>{/if}
  <div class={["misch", { wartet: !familie, rechnet }]} aria-busy={rechnet} style:font-family={`"${familie}"`} style:--m="calc({ansicht.mischgroesse} * var(--e))">
    {#each STELLEN as stelle (stelle)}
      <div class="textstelle m-{stelle}" contenteditable="plaintext-only" role="textbox" tabindex="0" aria-label="Text ändern" title="Text anklicken & ändern" spellcheck="false" {@attach inhalt(stelle)} onblur={(e) => fertig(stelle, e.currentTarget)}
        onkeydown={(e) => { if (e.key === "Enter" || e.key === "Escape") { e.preventDefault(); e.currentTarget.blur(); } }}></div>
    {/each}
  </div>
  <div class={["zeichentafel", { wartet: !familie, rechnet }]} style:font-family={`"${familie}"`}>{#each tafel as { z, teil } (z)}<span class={klasse(teil)} title={m.teile[teil].schriftname}>{z}</span>{/each}</div>
{/if}
