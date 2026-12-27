// Eigene Farben zum Einfärben der Symbole. Sie liegen im Dienst und gelten auf jedem Gerät.
import { hole } from "appkern-oberflaeche";

export const farben = $state<{ meine: string[] }>({ meine: [] });
export async function farbenLaden(): Promise<void> { farben.meine = await hole<string[]>("/farben"); }
export async function farbeMerken(farbe: string, an: boolean): Promise<void> {
  farben.meine = await hole<string[]>(`/farben/${farbe.slice(1)}`, { method: an ? "PUT" : "DELETE" });
}
