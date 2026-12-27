<script lang="ts">
  // Die eine Suche im Kopf: im Katalog für Schriften, sonst für Symbole. Der Text steht in der Adresse (q). "/" springt
  // hinein, Escape leert. Enter und der Zauberstab lassen ein Sprachmodell die Eingabe deuten (ki).
  import { goto } from "$app/navigation";
  import { page } from "$app/state";
  import { schriften, semantik, semantikLaden, symbole } from "$lib/listen.svelte";
  import { mit, setzen } from "$lib/ort";
  let feld: HTMLInputElement;
  let text = $state("");
  let takt: ReturnType<typeof setTimeout> | undefined;
  const ziel = $derived(/^\/(symbole|werkstatt$)/.test(page.url.pathname) ? "/symbole" : "/schriften");
  const liste = $derived(ziel === "/symbole" ? symbole : schriften);
  const ki = $derived(page.url.pathname === ziel && page.url.searchParams.has("ki"));
  const inEinstellungen = $derived(page.url.pathname.startsWith("/einstellungen"));
  $effect(() => { if (!inEinstellungen) void semantikLaden(true); });

  $effect(() => {
    const q = page.url.searchParams.get("q") ?? "";
    if (document.activeElement !== feld || !takt) text = q;
  });
  function suchen(mitKi = false) {
    clearTimeout(takt);
    takt = undefined;
    const neu = { q: text.trim(), ki: mitKi && semantik.an && text.trim() ? "1" : null };
    if (page.url.pathname === ziel) void setzen({ ...neu, wahl: null });
    else if (neu.q) void goto(mit(neu, ziel), { keepFocus: true });
  }
  function tippen() { clearTimeout(takt); takt = setTimeout(() => suchen(), 220); }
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
    onkeydown={(e) => { if (e.key === "Enter") suchen(true); if (e.key === "Escape") { text = ""; suchen(); } }} />
  {#if text}<button title="Suche leeren" aria-label="Suche leeren" onclick={() => { text = ""; suchen(); feld.focus(); }}><i class="fa-solid fa-xmark"></i></button>
    {#if semantik.an}<button class={{ an: ki }} title="Mit KI suchen (Enter)" aria-label="Mit KI suchen" onclick={() => suchen(true)}><i class="fa-solid {ki && liste.deutet ? 'fa-circle-notch fa-spin' : 'fa-wand-magic-sparkles'}"></i></button>{/if}{/if}
</label>
