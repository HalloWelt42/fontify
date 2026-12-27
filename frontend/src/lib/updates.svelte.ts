// Neuerungen der Sammlung: ein Stand für die Zahl am Zahnrad und die Seite Updates.
import { beiAuftrag, hole } from "appkern-oberflaeche";
import type { Updates } from "./typen";
import { vorschauenVergessen } from "./vorschau";

const ARTEN = ["updates_nachsehen", "update", "einlesen", "symbolpaket"];
/** `laeuft`: laufender oder wartender Auftrag je Art; `runde` steigt, wenn sich der Stand geändert haben kann */
export const updates = $state<{ stand: Updates | null; laeuft: Record<string, string>; runde: number }>({ stand: null, laeuft: {}, runde: 0 });

export async function updatesLaden(): Promise<void> {
  updates.stand = await hole<Updates>("/updates");
  updates.runde++;
}
/** Hält den Stand aktuell, solange die App offen ist; die Schale ruft es einmal auf. */
export function updatesVerfolgen(): () => void {
  updatesLaden().catch(() => {});             // ohne Antwort zeigt die Schale schon, dass der Dienst fehlt
  return beiAuftrag((a) => {
    if (!ARTEN.includes(a.art)) return;
    const { [a.art]: _, ...rest } = updates.laeuft;
    if (a.zustand === "laeuft" || a.zustand === "wartet") { updates.laeuft = { ...rest, [a.art]: a.schritt || a.titel }; return; }
    updates.laeuft = rest;
    if (a.art === "einlesen") vorschauenVergessen();
    updatesLaden().catch(() => {});
  });
}
