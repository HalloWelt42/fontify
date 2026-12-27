// Die eigenen Icon-Fonts: Übersicht, die gerade gewählte und alles, was man mit ihr tut.
import { hole, json } from "appkern-oberflaeche";
import { ansicht } from "./ansicht.svelte";
import type { Satz, SatzKurz } from "./typen";

export const werkstatt = $state<{ saetze: SatzKurz[]; satz: Satz | null; geladen: boolean }>({ saetze: [], satz: null, geladen: false });
let nummer = 0;

/** Führt eine Änderung aus; überholte Antworten (schnelles Ziehen am Regler) verfallen. */
async function setzen(anfrage: Promise<Satz>): Promise<void> {
  const n = ++nummer;
  const satz = await anfrage;
  if (n !== nummer) return;
  werkstatt.satz = satz;
  ansicht.satz = satz.id;
  const kurz = { id: satz.id, name: satz.name, vorsilbe: satz.vorsilbe, geaendert: satz.geaendert, anzahl: satz.zeichen.length,
                 quellen: satz.zeichen.map((z) => z.quelle).filter(Boolean) };
  werkstatt.saetze = werkstatt.saetze.some((s) => s.id === satz.id) ? werkstatt.saetze.map((s) => (s.id === satz.id ? kurz : s)) : [kurz, ...werkstatt.saetze];
}

export async function werkstattLaden(): Promise<void> {
  werkstatt.saetze = await hole<SatzKurz[]>("/schriftsaetze");
  const id = werkstatt.saetze.find((s) => s.id === ansicht.satz)?.id ?? werkstatt.saetze[0]?.id;
  if (id) await waehlen(id);
  else werkstatt.satz = null;
  werkstatt.geladen = true;
}
export const waehlen = (id: string) => setzen(hole<Satz>(`/schriftsaetze/${id}`));
export const anlegen = (name: string) => setzen(hole<Satz>("/schriftsaetze", { method: "POST", ...json({ name }) }));
export const umbenennen = (name: string, vorsilbe: string) =>
  setzen(hole<Satz>(`/schriftsaetze/${werkstatt.satz!.id}`, { method: "PATCH", ...json({ name, vorsilbe }) }));
export async function loeschen(id: string): Promise<void> {
  await hole(`/schriftsaetze/${id}`, { method: "DELETE" });
  await werkstattLaden();
}

/** Nimmt ein Symbol auf oder wieder heraus; ohne Icon-Font entsteht die erste von selbst. */
export async function umschalten(quelle: string): Promise<void> {
  if (!werkstatt.satz) await anlegen("Meine Symbole");
  const da = werkstatt.satz?.zeichen.find((z) => z.quelle === quelle);
  await (da ? entfernen(da.id) : setzen(hole<Satz>(`/schriftsaetze/${werkstatt.satz!.id}/zeichen`, { method: "POST", ...json({ symbole: [quelle] }) })));
}
export const hochladen = (daten: { name: string; svg: string; lizenz: string; urheber: string }) =>
  setzen(hole<Satz>(`/schriftsaetze/${werkstatt.satz!.id}/svg`, { method: "POST", ...json(daten) }));
export const aendern = (zeichen: string, daten: Record<string, unknown>) =>
  setzen(hole<Satz>(`/schriftsaetze/${werkstatt.satz!.id}/zeichen/${zeichen}`, { method: "PATCH", ...json(daten) }));
export const tauschen = (zeichen: string, symbol: string) =>
  setzen(hole<Satz>(`/schriftsaetze/${werkstatt.satz!.id}/zeichen/${zeichen}/symbol`, { method: "PUT", ...json({ symbol }) }));
export const entfernen = (zeichen: string) =>
  setzen(hole<Satz>(`/schriftsaetze/${werkstatt.satz!.id}/zeichen/${zeichen}`, { method: "DELETE" }));
