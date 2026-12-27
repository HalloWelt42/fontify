<script lang="ts">
  // Die eine Suche im Kopf: im Katalog für Schriften, sonst für Symbole. Der Text steht in der Adresse (q). "/" springt
  // hinein, Escape leert.
  import { goto } from "$app/navigation";
  import { page } from "$app/state";
  import { mit, setzen } from "$lib/ort";
  let feld: HTMLInputElement;
  let text = $state("");
  let takt: ReturnType<typeof setTimeout> | undefined;
  const ziel = $derived(/^\/(symbole|werkstatt$)/.test(page.url.pathname) ? "/symbole" : "/schriften");

  $effect(() => {
    const q = page.url.searchParams.get("q") ?? "";
    if (document.activeElement !== feld || !takt) text = q;
  });
  function suchen() {
    clearTimeout(takt);
    takt = undefined;
    if (page.url.pathname === ziel) void setzen({ q: text.trim(), wahl: null });
    else if (text.trim()) void goto(mit({ q: text.trim() }, ziel), { keepFocus: true });
  }
  function tippen() { clearTimeout(takt); takt = setTimeout(suchen, 220); }
  function taste(e: KeyboardEvent) {
    if (e.key !== "/" || e.metaKey || e.ctrlKey || (e.target as HTMLElement).matches("input, textarea, [contenteditable]")) return;
    e.preventDefault();
    feld.select();
  }
</script>

<svelte:window onkeydown={taste} />
<label class="suche"><i class="fa-solid fa-magnifying-glass"></i>
  <input type="search" name="suche" bind:this={feld} bind:value={text} oninput={tippen} autocomplete="off" spellcheck="false"
    placeholder={ziel === "/symbole" ? "Symbol suchen" : "Schrift, Stimmung, Sprache"} aria-label={ziel === "/symbole" ? "Symbol suchen" : "Schrift suchen"}
    onkeydown={(e) => { if (e.key === "Enter") suchen(); if (e.key === "Escape") { text = ""; suchen(); } }} />
  {#if text}<button title="Suche leeren" aria-label="Suche leeren" onclick={() => { text = ""; suchen(); feld.focus(); }}><i class="fa-solid fa-xmark"></i></button>{/if}
</label>
