// Was sich dieser Browser über die Bedienung merkt: Probetext, Regler, gewählte Icon-Font, Breite der Seitenleisten,
// eigene Texte der Musterseiten.
import { MediaQuery } from "svelte/reactivity";

const SCHLUESSEL = "fontify_ansicht";

const SCHMAL = "(max-width: 699px)";
export const telefon = new MediaQuery(SCHMAL);

export const PROBETEXTE: [string, string][] = [
  ["Zwölf Boxkämpfer jagen Viktor quer über den Deich", "Alle Buchstaben"],
  ["Falsches Üben von Xylophonmusik quält jeden größeren Zwerg", "Alle Buchstaben, Umlaute"],
  ["The quick brown fox jumps over the lazy dog", "Englisch"],
  ["Portez ce vieux whisky au juge blond qui fume", "Französisch"],
  ["Příliš žluťoučký kůň úpěl ďábelské ódy", "Tschechisch"],
  ["ABCDEFGHIJKLMNOPQRSTUVWXYZ ÄÖÜ", "Großbuchstaben"],
  ["abcdefghijklmnopqrstuvwxyz äöüß", "Kleinbuchstaben"],
  ["0123456789 1.234,56 € 12:30 Uhr 24.12.", "Zahlen"],
  ["Franz jagt im Taxi", "Kurz"],
  ["Herbstfest im Garten", "Überschrift"],
  ["Als die Blätter fielen, suchte der kleine Igel ein Bett für den Winter.", "Fließtext"],
  ["Il1| O0 {}[]() => != && \"Text\"; // Kommentar", "Code"],
];
export type Hintergrund = "" | "hell" | "dunkel";

const vorgabe = {
  probetext: matchMedia(SCHMAL).matches ? "Franz jagt im Taxi" : PROBETEXTE[0][0], schriftgroesse: 30, staerke: 400, kursiv: false, unterstrichen: false,
  symbolgroesse: 50, linie: 2, farbe: "", hintergrund: "" as Hintergrund, dicht: false, satz: "", mischung: "",
  breiten: {} as Record<string, number>,   // gezogene Seitenleisten in Bildpunkten des Entwurfs
  mustertexte: {} as Record<string, string>, mustergroesse: 100,
  mischtexte: {} as Record<string, string>, mischgroesse: 52, herkunft: true,
};
function gemerkt(): Partial<typeof vorgabe> {
  try { return JSON.parse(localStorage.getItem(SCHLUESSEL) ?? "{}"); } catch { return {}; }
}
export const ansicht = $state({ ...vorgabe, ...gemerkt() });

/** Schreibt jede Änderung mit; die Schale ruft es einmal auf. */
export function ansichtMerken(): void {
  $effect(() => {
    const text = JSON.stringify(ansicht);
    try { localStorage.setItem(SCHLUESSEL, text); } catch { /* gilt dann nur bis zum Neuladen */ }
  });
}

/** Breite einer Seitenleiste als CSS-Wert; ohne gezogene Breite gilt die Vorgabe der Ansicht */
export const breite = (name: string) => (ansicht.breiten[name] ? `calc(${ansicht.breiten[name]} * var(--e))` : null);
