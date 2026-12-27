// Die beiden großen Listen und was nur einmal geladen wird.
import { hole, json } from "appkern-oberflaeche";
import { Liste } from "./liste.svelte";
import type { Einordnung, Ergebnis, Gruppe, Lizenz, Schrift, Semantikstand, Setliste, Symbol, Symbolergebnis, Symbolset, Treffer } from "./typen";

/** Was die semantische Suche gerade kann. Einmal geladen, nach einem Besuch der Einstellungen neu. */
export const semantik = $state<Semantikstand>({ an: false, schriften: 0, symbole: 0, fertig: false });
let geladen: Promise<boolean> | null = null;
export function semantikLaden(frisch = false): Promise<boolean> {
  if (frisch) geladen = null;
  geladen ??= hole<Semantikstand>("/semantik").then((s) => { Object.assign(semantik, s); return s.an; }, () => { geladen = null; return false; });
  return geladen;
}

export const schriften = new Liste<Treffer, Ergebnis>("/schriften", 60, semantikLaden);
export const symbole = new Liste<Symbol, Symbolergebnis>("/symbole", 120, semantikLaden);

export const stamm = $state<{ gruppen: Gruppe[]; lizenzen: Lizenz[]; setliste: Setliste }>({ gruppen: [], lizenzen: [], setliste: { gruppen: {}, sets: [] } });
const kategorien = $derived(new Map(stamm.gruppen.flatMap((g) => g.kategorien.map((k) => [k.id, k.de]))));
const sets = $derived(new Map<string, Symbolset>(stamm.setliste.sets.map((s) => [s.kennung, s])));
/** Die ersten Kategorien zum Anzeigen; Rang und Verbreitung sagen nichts über den Stil und stehen gesondert. */
export function stilbegriffe(einordnung: Einordnung[], anzahl: number): string[] {
  const rang = new Set(stamm.gruppen.filter((g) => g.id === "beliebtheit" || g.id === "verbreitung").flatMap((g) => g.kategorien.map((k) => k.id)));
  return einordnung.filter((k) => !rang.has(k.kategorie)).slice(0, anzahl).map((k) => kategorieName(k.kategorie));
}
export const kategorieName = (id: string) => kategorien.get(id) ?? id;
export const satzVon = (kennung: string) => sets.get(kennung);
export const lizenzName = (id: string) => stamm.lizenzen.find((l) => l.id === id)?.name ?? id;

export async function lizenzenLaden(): Promise<void> {
  if (!stamm.lizenzen.length) stamm.lizenzen = await hole<Lizenz[]>("/lizenzen");
}
export async function gruppenLaden(): Promise<void> { stamm.gruppen = await hole<Gruppe[]>("/kategorien"); }
export async function setsLaden(): Promise<void> { stamm.setliste = await hole<Setliste>("/symbolsets"); }

const gemerkt = new Map<string, Schrift>();
export async function schrift(kennung: string, frisch = false): Promise<Schrift> {
  const da = gemerkt.get(kennung);
  if (da && !frisch) return da;
  const s = await hole<Schrift>(`/schriften/${kennung}`);
  gemerkt.set(kennung, s);
  return s;
}

/** Aus dem Katalog nehmen oder zurückholen; eingebundene Seiten merken davon nichts. */
export async function ausblenden(kennung: string, weg: boolean): Promise<void> {
  await hole(`/schriften/${kennung}/ausgeblendet`, { method: weg ? "PUT" : "DELETE" });
  gemerkt.delete(kennung);
}

export async function favorit(kennung: string, an: boolean): Promise<void> {
  await hole(`/schriften/${kennung}/favorit`, { method: an ? "PUT" : "DELETE" });
  gemerkt.delete(kennung);
  schriften.treffer = schriften.treffer.map((t) => (t.kennung === kennung ? { ...t, favorit: an } : t));
  const alt = schriften.antwort;
  if (alt) schriften.antwort = { ...alt, je_meine: { ...alt.je_meine, favorit: alt.je_meine.favorit + (an ? 1 : -1) } };
}
/** Von Hand gesetzt bleibt sie bei jedem neuen Einlesen */
export async function einordnen(kennung: string, kategorie: string, an: boolean): Promise<void> {
  await hole(`/schriften/${kennung}/kategorien/${kategorie}`, an ? { method: "PUT", ...json({ wert: 80 }) } : { method: "DELETE" });
  gemerkt.delete(kennung);
}
const UEBERSETZEN_MS = 310_000;              // sehr lange Beschreibungen brauchen Minuten; das Backend gibt vorher auf
/** Übersetzt die Beschreibung; beim ersten Mal rechnet das Sprachmodell einige Sekunden. */
export async function uebersetzen(kennung: string): Promise<string> {
  const { text } = await hole<{ text: string }>(`/schriften/${kennung}/uebersetzung`, { method: "POST", zeitgrenzeMs: UEBERSETZEN_MS });
  const da = gemerkt.get(kennung);
  if (da) gemerkt.set(kennung, { ...da, beschreibung_de: text });
  return text;
}
export const vergessen = (kennung: string) => gemerkt.delete(kennung);
