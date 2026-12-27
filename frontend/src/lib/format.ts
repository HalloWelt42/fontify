// Zahlen und Größen in Worten.
export const zahl = (n: number) => n.toLocaleString("de-DE");

/** "1 Schrift", "2.068 Schriften" */
export const menge = (n: number, eins: string, viele: string) => `${zahl(n)} ${n === 1 ? eins : viele}`;

/** "31 Symbole, 120 ähnliche"; ohne Worttreffer nur die Zahl */
export function treffermenge(a: { gesamt: number; woertlich: number } | null, eins: string, viele: string): string {
  const dazu = a?.woertlich ? a.gesamt - a.woertlich : 0;
  return menge((a?.gesamt ?? 0) - dazu, eins, viele) + (dazu ? `, ${zahl(dazu)} ähnliche` : "");
}

/** Drei Ziffern und Einheit: 4,25 MB, 13,8 MB, 584 MB */
export function groesse(bytes: number): string {
  let wert = bytes / 1000;
  const einheiten = ["KB", "MB", "GB", "TB"];
  let i = 0;
  while (wert >= 999.5 && i < einheiten.length - 1) { wert /= 1000; i++; }
  const stellen = wert >= 99.95 ? 0 : wert >= 9.995 ? 1 : 2;
  return `${wert.toLocaleString("de-DE", { minimumFractionDigits: stellen, maximumFractionDigits: stellen })} ${einheiten[i]}`;
}
export const schnitte = (t: { variabel: boolean; schnitte: number }) => t.variabel ? "variabel" : menge(t.schnitte, "Schnitt", "Schnitte");
export const codepunkt = (n: number) => n.toString(16).padStart(4, "0");
