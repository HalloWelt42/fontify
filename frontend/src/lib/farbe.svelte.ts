// Die Textfarbe der Seite als Wert, für Symbole, die als Bild gezeigt werden und die Farbe nicht erben können.
const stand = $state({ farbe: "" });

function lesen(): void { stand.farbe = getComputedStyle(document.documentElement).getPropertyValue("--f-text").trim(); }

export function farbeVerfolgen(): () => void {
  lesen();
  const beobachter = new MutationObserver(lesen);
  beobachter.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => beobachter.disconnect();
}
export const textfarbe = () => stand.farbe;

/** Textfarbe eines Modus, unabhängig vom gerade gewählten */
export function farbeIn(modus: string): string {
  if (!modus) return stand.farbe;
  const probe = Object.assign(document.createElement("i"), { hidden: true });
  probe.dataset.theme = modus;
  document.body.append(probe);
  const farbe = getComputedStyle(probe).getPropertyValue("--f-text").trim();
  probe.remove();
  return farbe;
}
