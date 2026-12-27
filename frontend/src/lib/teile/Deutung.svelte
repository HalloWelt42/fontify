<script lang="ts">
  // Wie das Sprachmodell die Eingabe verstanden hat: Begriffe zum Anklicken. Die Zeile steht ab dem Absenden, damit nichts springt.
  let { deutet, begriffe, hinweis, name = (b) => b, onwahl }:
    { deutet: boolean; begriffe: string[]; hinweis: string; name?: (begriff: string) => string; onwahl: (begriff: string) => unknown } = $props();
</script>

<div class="deutung" aria-live="polite"><i class="fa-solid {deutet ? 'fa-circle-notch fa-spin' : 'fa-wand-magic-sparkles'}"></i>
  {#if deutet}<span>Deutet die Eingabe</span>
  {:else}{#each begriffe as b (b)}<button class="kn" onclick={() => onwahl(b)}>{name(b)}</button>{:else}<span>{hinweis || "Nichts Passendes gefunden"}</span>{/each}{/if}
</div>
