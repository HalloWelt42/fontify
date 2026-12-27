// Hell, dunkel oder wie das System, und die Schriftgröße. Derselbe Schlüssel und dieselben Werte wie im Appkern
// (lib/anzeige.svelte.ts), dessen Funktionen nur seine eigene Schale nutzen kann.
export type Thema = "hell" | "dunkel" | "system";
export type Schriftstufe = "mittel" | "gross" | "sehr-gross";
export const SCHRIFTSTUFEN: Schriftstufe[] = ["mittel", "gross", "sehr-gross"];
const SCHLUESSEL = "appkern_anzeige";
export const anzeige = $state<{ thema: Thema; schrift: Schriftstufe }>({ thema: "system", schrift: "mittel" });

function anwenden(): void {
  const dunkel = anzeige.thema === "dunkel" || (anzeige.thema === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dunkel ? "dunkel" : "hell";
  document.documentElement.dataset.schrift = anzeige.schrift;
}

export function anzeigeStarten(): void {
  try {
    const g = JSON.parse(localStorage.getItem(SCHLUESSEL) ?? "{}");
    if (["hell", "dunkel", "system"].includes(g.thema)) anzeige.thema = g.thema;
    if (SCHRIFTSTUFEN.includes(g.schrift)) anzeige.schrift = g.schrift;
  } catch { /* Vorgabe bleibt */ }
  anwenden();
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", anwenden);
}

export function anzeigeSetzen(wert: Partial<typeof anzeige>): void {
  Object.assign(anzeige, wert);
  try { localStorage.setItem(SCHLUESSEL, JSON.stringify(anzeige)); } catch { /* gilt dann nur bis zum Neuladen */ }
  anwenden();
}
export function schriftSchritt(um: 1 | -1): void {
  const neu = SCHRIFTSTUFEN[SCHRIFTSTUFEN.indexOf(anzeige.schrift) + um];
  if (neu) anzeigeSetzen({ schrift: neu });
}
