<script lang="ts">
  // Was die Lizenzprüfung ergab: Anteile, unter welcher Lizenz das Ganze steht, was sich nicht verträgt.
  import type { Pruefung } from "../typen";
  let { pruefung: p }: { pruefung: Pruefung } = $props();
</script>

<h3>Lizenzen</h3>
<ul>{#each p.anteile as a (a.lizenz)}<li class="li"><span>{a.name}</span><em>{a.anzahl}</em></li>{/each}</ul>
{#if p.lizenz && !p.konflikte.length}<div class="hinweis"><i class="fa-solid fa-circle-info"></i><span>Das Ganze steht unter {p.name}</span></div>{/if}
{#if !p.kommerziell}<div class="hinweis"><i class="fa-solid fa-triangle-exclamation"></i><span>Nur nicht kommerziell nutzbar</span></div>{/if}
{#each p.konflikte as k (k.lizenz)}<div class="hinweis"><i class="fa-solid fa-triangle-exclamation"></i><span>{k.grund}</span></div>{/each}
