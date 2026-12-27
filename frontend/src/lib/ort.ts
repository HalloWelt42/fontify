// Filter, Suche und Auswahl stehen in der Adresse: so lassen sie sich verschicken und überstehen Neuladen.
import { goto } from "$app/navigation";
import { page } from "$app/state";

export type Aenderung = Record<string, string | string[] | null>;

export function mit(aenderung: Aenderung, pfad = page.url.pathname): string {
  const p = new URLSearchParams(pfad === page.url.pathname ? page.url.search : "");
  for (const [k, v] of Object.entries(aenderung)) {
    p.delete(k);
    for (const w of Array.isArray(v) ? v : v ? [v] : []) p.append(k, w);
  }
  const text = p.toString();
  return pfad + (text ? `?${text}` : "");
}

/** Ändert die Adresse der offenen Seite, ohne einen Schritt im Verlauf anzulegen. */
export const setzen = (aenderung: Aenderung) => goto(mit(aenderung), { replaceState: true, keepFocus: true, noScroll: true });

export function umschalten(name: string, wert: string): Aenderung {
  const alle = page.url.searchParams.getAll(name);
  return { [name]: alle.includes(wert) ? alle.filter((w) => w !== wert) : [...alle, wert] };
}
