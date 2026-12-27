<script lang="ts">
  // Eine Stelle der Musterseite: direkt anklicken und überschreiben. Leer geräumt kommt der Mustertext zurück.
  import { ansicht } from "../ansicht.svelte";
  import { MUSTERTEXTE } from "../mustertexte";
  let { stelle, art = "p" }: { stelle: keyof typeof MUSTERTEXTE; art?: "h1" | "h2" | "p" | "q" } = $props();
  const text = $derived(ansicht.mustertexte[stelle] ?? MUSTERTEXTE[stelle]);
  function fertig(e: Event & { currentTarget: HTMLElement }) {
    const neu = e.currentTarget.textContent?.trim() ?? "";
    const { [stelle]: _, ...rest } = ansicht.mustertexte;
    ansicht.mustertexte = neu && neu !== MUSTERTEXTE[stelle] ? { ...rest, [stelle]: neu } : rest;
    e.currentTarget.textContent = neu || MUSTERTEXTE[stelle];
  }
  // Der Inhalt gehört beim Schreiben dem Feld; gesetzt wird er nur, wenn er sich von außen ändert
  const inhalt = (el: HTMLElement) => { $effect(() => { if (el.textContent !== text && document.activeElement !== el) el.textContent = text; }); };
</script>

<svelte:element this={art} class="textstelle" contenteditable="plaintext-only" role="textbox" tabindex="0" aria-label="Text ändern" spellcheck="false" {@attach inhalt} onblur={fertig}
  onkeydown={(e: KeyboardEvent & { currentTarget: HTMLElement }) => { if (e.key === "Enter" || e.key === "Escape") { e.preventDefault(); e.currentTarget.blur(); } }}></svelte:element>
