<script lang="ts">
  // Icon-Font wechseln oder anlegen.
  import { versuchen } from "../aktionen";
  import { anlegen, waehlen, werkstatt } from "../werkstatt.svelte";
  import Menue from "./Menue.svelte";
  let { ongewaehlt = () => {} }: { ongewaehlt?: () => void } = $props();
  let name = $state("");
  const neu = async (e: SubmitEvent) => {
    e.preventDefault();
    if (name.trim() && (await versuchen(() => anlegen(name.trim())))) { name = ""; ongewaehlt(); }
  };
</script>

<Menue symbol="fa-layer-group" titel="Icon-Font wechseln oder anlegen" klasse="kn nur">
  {#each werkstatt.saetze as s (s.id)}
    <button class={["li", { an: s.id === werkstatt.satz?.id }]} onclick={async () => { if (await versuchen(() => waehlen(s.id))) ongewaehlt(); }}><span>{s.name}</span><em>{s.anzahl}</em></button>
  {/each}
  {#if werkstatt.saetze.length}<hr />{/if}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
  <form class="feld" onsubmit={neu} onclick={(e) => e.stopPropagation()}><input name="icon-font" placeholder="Neue Icon-Font" maxlength="60" bind:value={name} /><button title="Anlegen" aria-label="Anlegen" disabled={!name.trim()}><i class="fa-solid fa-plus"></i></button></form>
</Menue>
