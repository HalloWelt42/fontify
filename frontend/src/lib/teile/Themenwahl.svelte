<script lang="ts">
  // In welchen Themen steckt die Schrift? Ein Klick nimmt sie auf oder heraus; ein neues Thema entsteht gleich mit ihr.
  import { versuchen } from "../aktionen";
  import { anlegen, ROLLEN, themen, themenLaden, umschalten } from "../themen.svelte";
  import Menue from "./Menue.svelte";
  let { kennung, klasse = "", text = "", links = false }: { kennung: string; klasse?: string; text?: string; links?: boolean } = $props();
  let name = $state("");
  if (!themen.geladen) void versuchen(themenLaden);
  const drin = $derived(new Set(themen.alle.filter((t) => t.rollen.some((r) => r.familie === kennung)).map((t) => t.id)));
  async function neu(e: SubmitEvent) {
    e.preventDefault();
    if (name.trim() && (await versuchen(() => anlegen(name.trim(), [{ name: ROLLEN[0], familie: kennung, staerke: 400 }])))) name = "";
  }
</script>

<Menue symbol="fa-swatchbook" titel="Zu Thema" {klasse} {text} {links} an={drin.size > 0}>
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div onclick={(e) => e.stopPropagation()}>
    {#each themen.alle as t (t.id)}
      <button class="li" role="menuitemcheckbox" aria-checked={drin.has(t.id)} onclick={() => versuchen(() => umschalten(t, kennung))}><i class="fa-{drin.has(t.id) ? 'solid fa-square-check' : 'regular fa-square'}"></i><span>{t.name}</span><em>{t.rollen.length}</em></button>
    {/each}
    {#if themen.alle.length}<hr />{/if}
    <form class="feld" onsubmit={neu}><input name="thema" placeholder="Neues Thema" maxlength="60" bind:value={name} /><button title="Anlegen" aria-label="Anlegen" disabled={!name.trim()}><i class="fa-solid fa-plus"></i></button></form>
  </div>
</Menue>
