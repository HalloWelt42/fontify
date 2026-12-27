// Was sich dieser Browser über die Bedienung merkt: Probetext, Regler, gewählte Icon-Font.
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
export const PALETTE = ["#2f7df6", "#12a67c", "#ffc53d", "#ff6b4a", "#8a4dff"];
export type Hintergrund = "" | "hell" | "dunkel";

const vorgabe = {
  probetext: matchMedia(SCHMAL).matches ? "Franz jagt im Taxi" : PROBETEXTE[0][0], schriftgroesse: 30, staerke: 400, kursiv: false, unterstrichen: false,
  symbolgroesse: 50, linie: 2, farbe: "", hintergrund: "" as Hintergrund, dicht: false, satz: "",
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
