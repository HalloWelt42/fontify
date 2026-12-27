<script lang="ts">
  // Umschalter der Werkstatt: Icon-Font aus Symbolen oder eigene Schrift aus vorhandenen.
  import { page } from "$app/state";
  const WEGE = [["/werkstatt", "Icon-Font"], ["/werkstatt/schrift", "Schrift"]];
</script>

<nav class="seg werkstattwahl" aria-label="Was entsteht">{#each WEGE as [weg, titel] (weg)}<a class={{ an: page.url.pathname === weg }} aria-current={page.url.pathname === weg ? "page" : undefined} href={weg}>{titel}</a>{/each}</nav>
