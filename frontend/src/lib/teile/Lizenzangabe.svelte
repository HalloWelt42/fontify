<script lang="ts">
  import type { Lizenz } from "../typen";
  let { lizenz, text }: { lizenz: Lizenz; text: string } = $props();
</script>

<h3>Lizenz</h3>
<b>{lizenz.name}</b>
<ul class="ok">
  {#each lizenz.de.erlaubt as z (z)}<li><i class="fa-solid fa-check"></i><span>{z}</span></li>{/each}
  {#each lizenz.de.bedingungen as z (z)}<li class="bedingung"><i class="fa-solid fa-circle-info"></i><span>{z}</span></li>{/each}
  {#each lizenz.de.verboten as z (z)}<li class="verboten"><i class="fa-solid fa-xmark"></i><span>{z}</span></li>{/each}
</ul>
{#if text}<a class="verweis" href={text} target="_blank" rel="noreferrer">Lizenztext</a>{/if}
