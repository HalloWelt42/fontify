// Die eigenen Themen: Schriften mit ihren Rollen, etwa Überschrift, Fließtext und Notiz.
import { hole, json } from "appkern-oberflaeche";
import { vergessen } from "./listen.svelte";
import type { Rolle, Thema } from "./typen";

export const ROLLEN = ["Überschrift", "Fließtext", "Notiz"];
export const themen = $state<{ alle: Thema[]; geladen: boolean }>({ alle: [], geladen: false });

export async function themenLaden(): Promise<void> {
  themen.alle = await hole<Thema[]>("/themen");
  themen.geladen = true;
}
function uebernehmen(t: Thema): Thema {
  for (const r of t.rollen) vergessen(r.familie);
  themen.alle = themen.alle.some((x) => x.id === t.id) ? themen.alle.map((x) => (x.id === t.id ? t : x)) : [...themen.alle, t].sort((a, b) => a.name.localeCompare(b.name, "de"));
  return t;
}
const schlicht = (rollen: Rolle[]) => rollen.map(({ name, familie, staerke }) => ({ name, familie, staerke }));
export const anlegen = async (name: string, rollen: Rolle[] = []) => uebernehmen(await hole<Thema>("/themen", { method: "POST", ...json({ name, rollen: schlicht(rollen) }) }));
export const aendern = async (id: string, teil: { name?: string; rollen?: Rolle[] }) =>
  uebernehmen(await hole<Thema>(`/themen/${id}`, { method: "PATCH", ...json({ ...teil, ...(teil.rollen ? { rollen: schlicht(teil.rollen) } : {}) }) }));
export async function loeschen(id: string): Promise<void> {
  await hole(`/themen/${id}`, { method: "DELETE" });
  themen.alle = themen.alle.filter((t) => t.id !== id);
}

/** Name für die nächste Rolle: erst die üblichen drei, dann durchgezählt */
export function naechsteRolle(rollen: Rolle[]): string {
  const da = new Set(rollen.map((r) => r.name));
  let n = rollen.length + 1;
  while (da.has(`Rolle ${n}`)) n++;
  return ROLLEN.find((r) => !da.has(r)) ?? `Rolle ${n}`;
}
/** Nimmt eine Schrift mit der nächsten freien Rolle auf oder ganz heraus. */
export async function umschalten(t: Thema, familie: string): Promise<void> {
  const ohne = t.rollen.filter((r) => r.familie !== familie);
  await aendern(t.id, { rollen: ohne.length < t.rollen.length ? ohne : [...t.rollen, { name: naechsteRolle(t.rollen), familie, staerke: 400 }] });
  vergessen(familie);
}
