<script lang="ts">
  // Genau drei Tasten: Schrift kleiner, größer und eine für den Modus, die reihum weiterschaltet.
  import { anzeige, anzeigeSetzen, anzeigeStarten, schriftSchritt, SCHRIFTSTUFEN, type Thema } from "$lib/anzeige.svelte";
  anzeigeStarten();
  const REIHE: Thema[] = ["system", "dunkel", "hell"];
  const SYMBOL: Record<Thema, string> = { system: "fa-desktop", dunkel: "fa-moon", hell: "fa-sun" };
  const NAME: Record<Thema, string> = { system: "wie das System", dunkel: "dunkel", hell: "hell" };
  const naechstes = $derived(REIHE[(REIHE.indexOf(anzeige.thema) + 1) % REIHE.length]);
  const stufe = $derived(SCHRIFTSTUFEN.indexOf(anzeige.schrift));
</script>

<div class="dar">
  <button title="Schrift kleiner" aria-label="Schrift kleiner" disabled={stufe <= 0} onclick={() => schriftSchritt(-1)}><span class="klein">A</span></button>
  <button title="Schrift größer" aria-label="Schrift größer" disabled={stufe >= SCHRIFTSTUFEN.length - 1} onclick={() => schriftSchritt(1)}>A</button>
  <button title="Darstellung {NAME[anzeige.thema]}, weiter zu {NAME[naechstes]}" aria-label="Darstellung {NAME[anzeige.thema]}, weiter zu {NAME[naechstes]}" onclick={() => anzeigeSetzen({ thema: naechstes })}><i class="fa-solid {SYMBOL[anzeige.thema]}"></i></button>
</div>
