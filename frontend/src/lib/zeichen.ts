// Zeichen aussuchen, an denen man eine Schrift erkennt.

/** Bis zu `anzahl` Zeichen aus den Bereichen: Buchstaben ganzer Schriftsysteme zuerst, dann Ziffern und übrige Zeichen. */
export function bezeichnende(bereiche: [number, number][], anzahl: number, ohne: string[] = []): string[] {
  const stufen: string[][] = [[], [], []];
  for (const [von, bis] of bereiche) for (let c = von; c <= bis && stufen[0].length < anzahl; c++) {
    const z = String.fromCodePoint(c);
    if (ohne.includes(z)) continue;
    // Buchstabenähnliche Symbole und Umschriften (U+2100 bis U+2FFF) sind keine Schriftprobe
    const stufe = /\p{L}/u.test(z) && (c < 0x2100 || c > 0x2fff) ? 0 : /[\p{L}\p{N}]/u.test(z) ? 1 : /[\p{P}\p{S}]/u.test(z) ? 2 : -1;
    if (stufe >= 0 && stufen[stufe].length < anzahl) stufen[stufe].push(z);
  }
  return stufen.flat().slice(0, anzahl);
}
