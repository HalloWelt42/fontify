// Die eigenen Schriften der Werkstatt: Übersicht, die gerade offene und alles, was man mit ihr tut.
import { hole, json, token } from "appkern-oberflaeche";
import { ansicht } from "./ansicht.svelte";
import type { Mischung, MischungKurz, Teil, TeilSicht, Wahl } from "./typen";

type Plan = { name: string; teile: Teil[]; staerken: number[]; kursiv: boolean; zeichen: string[] };
export const mischer = $state<{ alle: MischungKurz[]; eine: Mischung | null; gruppen: Wahl[]; saetze: Wahl[]; geladen: boolean }>(
  { alle: [], eine: null, gruppen: [], saetze: [], geladen: false });

let offen: Partial<Plan> = {};                 // geändert, aber noch nicht gespeichert
let takt: ReturnType<typeof setTimeout> | undefined;
let nummer = 0;

function zeigen(m: Mischung): void {
  mischer.eine = m;
  ansicht.mischung = m.id;
  const kurz = { id: m.id, name: m.name, geaendert: m.geaendert, anzahl: m.teile.length };
  mischer.alle = mischer.alle.some((x) => x.id === m.id) ? mischer.alle.map((x) => (x.id === m.id ? kurz : x)) : [kurz, ...mischer.alle];
}

export async function mischerLaden(): Promise<void> {
  [mischer.alle, mischer.gruppen, mischer.saetze] = await Promise.all([hole<MischungKurz[]>("/mischungen"), hole<Wahl[]>("/zeichengruppen"), hole<Wahl[]>("/zeichensaetze")]);
  const id = mischer.alle.find((m) => m.id === ansicht.mischung)?.id ?? mischer.alle[0]?.id;
  if (id) await oeffnen(id);
  else mischer.eine = null;
  mischer.geladen = true;
}
export async function oeffnen(id: string): Promise<void> {
  await sichern();
  zeigen(await hole<Mischung>(`/mischungen/${id}`));
}
export async function beginnen(name: string, familie: string): Promise<void> {
  await sichern();
  zeigen(await hole<Mischung>("/mischungen", { method: "POST", ...json({ name, familie }) }));
}
export async function loeschen(id: string): Promise<void> {
  clearTimeout(takt);
  offen = {};
  await hole(`/mischungen/${id}`, { method: "DELETE" });
  await mischerLaden();
}

/** Nur was den Plan ausmacht, ohne die Angaben zur Ansicht. */
const teil = ({ familie, gruppen, einzeln, groesse, kursiv, achsen }: TeilSicht | Teil): Teil => ({ familie, gruppen, einzeln, groesse, kursiv, achsen });
export const neuerTeil = (familie: string, gruppen: string[] = []): Teil => ({ familie, gruppen, einzeln: "", groesse: null, kursiv: false, achsen: {} });

/** Zeigt eine Änderung sofort und speichert sie; beim Ziehen am Regler erst nach kurzer Ruhe. */
export function aendern(was: Partial<Plan>, melden: (f: unknown) => void, warten = 0): void {
  const m = mischer.eine;
  if (!m) return;
  offen = { ...offen, ...was };
  const { teile, ...rest } = was;
  mischer.eine = { ...m, ...rest, ...(teile ? { teile: teile.map((t, i) => ({ ...(m.teile.find((x) => x.familie === t.familie) ?? m.teile[i] ?? m.teile[0]), ...t })) } : {}) };
  clearTimeout(takt);
  takt = setTimeout(() => void sichern().catch(melden), warten);
}
export async function sichern(): Promise<void> {
  clearTimeout(takt);
  const m = mischer.eine;
  if (!m || !Object.keys(offen).length) return;
  const was = offen, n = ++nummer;
  offen = {};
  try {
    const neu = await hole<Mischung>(`/mischungen/${m.id}`, { method: "PATCH", ...json({ ...was, ...(was.teile ? { teile: was.teile.map(teil) } : {}) }) });
    if (n === nummer && !Object.keys(offen).length && mischer.eine?.id === m.id) zeigen(neu);
  } catch (f) {
    if (mischer.eine?.id === m.id) zeigen(await hole<Mischung>(`/mischungen/${m.id}`));   // zurück auf den gespeicherten Stand
    throw f;
  }
}

/** Die Schrift nach heutigem Plan, nur mit den Zeichen von `text`. */
export async function probe(m: Mischung, staerke: number, kursiv: boolean, text: string): Promise<ArrayBuffer> {
  const p = new URLSearchParams({ text, staerke: String(staerke), kursiv: String(kursiv) });
  const antwort = await fetch(`/api/v1/mischungen/${m.id}/probe.woff2?${p}`, { headers: { "X-Kellerwolke-Sitzung": token() } });
  if (!antwort.ok) throw new Error((await antwort.json().catch(() => ({}))).detail ?? "Die Vorschau ließ sich nicht bauen.");
  return antwort.arrayBuffer();
}
