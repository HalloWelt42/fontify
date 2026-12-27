<script lang="ts">
  import { versuchen } from "../aktionen";
  import { favorit } from "../listen.svelte";
  let { kennung, an, ongeaendert = () => {} }: { kennung: string; an: boolean; ongeaendert?: (an: boolean) => void } = $props();
  const titel = $derived(an ? "Aus den Favoriten nehmen" : "Zu den Favoriten");
</script>

<button class={["stern", { an }]} title={titel} aria-label={titel} aria-pressed={an}
  onclick={async (e) => { e.stopPropagation(); const neu = !an; if (await versuchen(() => favorit(kennung, neu))) ongeaendert(neu); }}><i class="fa-{an ? 'solid' : 'regular'} fa-star"></i></button>
