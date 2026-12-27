<script lang="ts">
  // Fünf Aufbauten mit bis zu drei Schriften: Überschrift, Fließtext, Notiz. Fehlt eine Rolle, springt eine andere ein.
  import type { Seite } from "../mustertexte";
  import type { RolleSicht } from "../typen";
  import Textstelle from "./Textstelle.svelte";
  let { seite, rollen, groesse }: { seite: Seite; rollen: RolleSicht[]; groesse: number } = $props();
  const rolle = (marke: string, stelle: number) => rollen.find((r) => r.marke === marke) ?? rollen[stelle] ?? rollen.at(-1);
  const stil = $derived([["u", rolle("ueberschrift", 0)], ["t", rolle("fliesstext", 1)], ["n", rolle("notiz", 2)]]
    .map(([k, r]) => { const x = r as RolleSicht | undefined; return x ? `--${k}: "${x.schriftname.replaceAll('"', "")}", sans-serif; --${k}s: ${x.staerke};` : ""; }).join(" "));
</script>

<div class="muster {seite}" style="{stil} --g: {groesse / 100}">
  {#if seite === "buch"}
    <Textstelle art="h1" stelle="titel" /><Textstelle stelle="absatz1" /><Textstelle stelle="absatz2" /><Textstelle stelle="absatz3" /><Textstelle art="q" stelle="notiz" /><small>12</small>
  {:else if seite === "web"}
    <div class="navi"><Textstelle art="h2" stelle="marke" /><p>Hof</p><p>Termine</p><p>Laden</p></div>
    <div class="held"><Textstelle art="h1" stelle="titel" /><Textstelle stelle="vorspann" /><span class="wtaste"><Textstelle stelle="taste" /></span></div>
    <div class="drei"><div><Textstelle art="h2" stelle="wort1" /><Textstelle stelle="satz1" /></div><div><Textstelle art="h2" stelle="wort2" /><Textstelle stelle="satz2" /></div><div><Textstelle art="h2" stelle="wort3" /><Textstelle stelle="satz3" /></div></div>
  {:else if seite === "plakat"}
    <Textstelle art="h1" stelle="titel" /><Textstelle art="q" stelle="einladung" /><div class="unten"><Textstelle stelle="termin" /><Textstelle stelle="ort" /></div>
  {:else if seite === "artikel"}
    <Textstelle art="h1" stelle="titel" /><Textstelle art="q" stelle="unterzeile" /><div class="spalten"><Textstelle stelle="absatz1" /><Textstelle stelle="absatz2" /><Textstelle stelle="absatz3" /></div>
  {:else}
    <Textstelle art="q" stelle="einladung" /><Textstelle art="h1" stelle="titel" /><Textstelle stelle="termin" /><Textstelle stelle="ort" />
  {/if}
</div>
