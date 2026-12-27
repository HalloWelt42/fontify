<script lang="ts">
  // Schmaler Anfasser zwischen Seitenleiste und Inhalt: ziehen, Pfeiltasten, Doppelklick setzt die Vorgabe zurück.
  import { ansicht } from "../ansicht.svelte";
  let { name, seite }: { name: string; seite: "links" | "rechts" } = $props();
  const MIN = 170, HAUPT_MIN = 380, SCHRITT = 16;
  let griff: HTMLElement;
  let zieht = $state(false);

  const leiste = () => (seite === "links" ? griff.previousElementSibling : griff.nextElementSibling) as HTMLElement;
  function setzen(px: number) {
    const e = parseFloat(getComputedStyle(griff).getPropertyValue("--e")) || 1;
    const haupt = griff.parentElement!.querySelector(":scope > main")!.getBoundingClientRect().width;
    const jetzt = leiste().getBoundingClientRect().width;
    const erlaubt = Math.max(MIN * e, Math.min(px, jetzt + haupt - HAUPT_MIN));
    ansicht.breiten = { ...ansicht.breiten, [name]: Math.round(erlaubt / e) };
  }
  function beginnen(ev: PointerEvent) {
    if (ev.button) return;
    ev.preventDefault();
    griff.setPointerCapture(ev.pointerId);
    const start = ev.clientX, anfang = leiste().getBoundingClientRect().width, richtung = seite === "links" ? 1 : -1;
    zieht = true;
    const ziehen = (x: PointerEvent) => setzen(anfang + richtung * (x.clientX - start));
    const ende = () => { zieht = false; griff.removeEventListener("pointermove", ziehen); };
    griff.addEventListener("pointermove", ziehen);
    griff.addEventListener("lostpointercapture", ende, { once: true });
  }
  function taste(ev: KeyboardEvent) {
    const s = { ArrowLeft: -SCHRITT, ArrowRight: SCHRITT }[ev.key];
    if (!s) return;
    ev.preventDefault();
    setzen(leiste().getBoundingClientRect().width + (seite === "links" ? s : -s));
  }
  function zuruecksetzen() { const { [name]: _, ...rest } = ansicht.breiten; ansicht.breiten = rest; }
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
<div class={["griff", seite, { zieht }]} bind:this={griff} role="separator" aria-orientation="vertical" aria-label="Breite der Seitenleiste" title="Breite ziehen, Doppelklick setzt zurück"
  tabindex="0" onpointerdown={beginnen} onkeydown={taste} ondblclick={zuruecksetzen}></div>
