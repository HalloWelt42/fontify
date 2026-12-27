// Lädt je Schrift eine kleine Vorschaudatei mit den Zeichen der Probezeile. Geteilt von Katalog und Einzelheiten.
const GRUND = /[\u0020-\u007eÄÖÜäöüßẞ§€\u00a0]/g;          // wie GRUNDZEICHEN in ausgabe/webschrift.py, steckt immer mit drin
const geladen = new Map<string, Promise<string>>();
let nummer = 0;

/** Name, unter dem die Schrift danach bereitsteht */
export function vorschau(kennung: string, text: string, staerke = 400, kursiv = false, fassung: "vorschau" | "neuerung" = "vorschau"): Promise<string> {
  const zusatz = [...new Set(text.replace(GRUND, ""))].sort().join("").slice(0, 200);
  const schluessel = `${fassung}|${kennung}|${zusatz}|${staerke}|${kursiv}`;
  let fertig = geladen.get(schluessel);
  if (!fertig) {
    const name = `vorschau-${++nummer}`;
    const p = new URLSearchParams({ text: zusatz, staerke: String(staerke), kursiv: String(kursiv) });
    fertig = new FontFace(name, `url("/${fassung}/${kennung}.woff2?${p}")`, { weight: "1 1000" }).load().then((f) => (document.fonts.add(f), name));
    fertig.catch(() => geladen.delete(schluessel));
    geladen.set(schluessel, fertig);
  }
  return fertig;
}

/** Nach einem Update können dieselben Adressen andere Dateien liefern. */
export const vorschauenVergessen = () => geladen.clear();
