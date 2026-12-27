<script lang="ts">
  // Taste mit aufklappender Liste; schließt bei Wahl, Klick daneben und Escape.
  import type { Snippet } from "svelte";
  let { symbol, titel, links = false, an = false, klasse = "", text = "", children }:
    { symbol: string; titel: string; links?: boolean; an?: boolean; klasse?: string; text?: string; children: Snippet } = $props();
  let offen = $state(false);
  let wurzel: HTMLElement;
</script>

<svelte:window onclick={(e) => { if (offen && !wurzel.contains(e.target as Node)) offen = false; }} onkeydown={(e) => { if (e.key === "Escape") offen = false; }} />
<span class="menue" bind:this={wurzel}>
  <button type="button" class={[klasse, { an: an || offen }]} title={titel} aria-label={titel} aria-expanded={offen} onclick={() => (offen = !offen)}><i class="fa-solid {symbol}"></i>{#if text}<span>{text}</span>{/if}</button>
  {#if offen}
    <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
    <div class={["menue-liste", { links }]} onclick={() => (offen = false)}>{@render children()}</div>
  {/if}
</span>
