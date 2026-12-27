// Antworten der Schnittstelle, wie sie das Backend beschreibt (backend/app/api.py, symbol_api.py).
export interface Einordnung { kategorie: string; wert: number; herkunft: string }
export interface Rang { beliebtheit: number | null; verbreitung: number | null }
export interface Treffer {
  kennung: string; name: string; gestalter: string; lizenz: string; variabel: boolean; schnitte: number; kursiv: boolean;
  kategorien: Einordnung[]; rang: Rang; ausgeblendet: boolean;
}
export interface Ergebnis {
  gesamt: number; treffer: Treffer[]; verstanden: { text: string; kategorien: string[]; sprachen: number; treffer: number }[];
  je_kategorie: Record<string, number>; vorschlaege: string[]; sprung: Record<string, number>;
}
export interface Kategorie { id: string; de: string; en: string; anzahl: number }
export interface Gruppe { id: string; de: string; en: string; kategorien: Kategorie[] }
export interface Erklaerung { erlaubt: string[]; bedingungen: string[]; verboten: string[] }
export interface Lizenz { id: string; name: string; spdx: string; adresse: string; kommerziell: boolean; text: string; de: Erklaerung }
export interface Schnitt { datei: string; stil: "normal" | "italic"; staerke: number; voller_name: string; urheber: string; groesse: number }
export interface Schrift {
  familie: { kennung: string; name: string; gestalter: string; hinzugefuegt: string; schnitte: Schnitt[];
             achsen: { name: string; von: number; bis: number }[]; beschreibung: string };
  einordnung: Einordnung[]; sprachen: { kennung: string; name_de: string }[]; zeichen: [number, number][];
  nutzung: Rang; rang: Rang; ausgeblendet: boolean; lizenz: Lizenz;
  adressen: { css: string; vorschau: string; lizenztext: string; dateien: Record<string, string> };
}
export interface Sprache { kennung: string; code: string; name_de: string; eigenname: string; anzahl: number }
export interface Bestand { familien: number; ausgeblendet: number; dateien: number; groesse: number; ordner: string; ordner_meldung: string; eingelesen: string; veraltet: boolean }

export type Stil = "linie" | "flaeche" | "bunt";
export interface Symbol { satz: string; name: string; svg: string }
export interface Symbolset {
  kennung: string; name: string; anzahl: number; urheber: string; urheber_adresse: string; lizenz: string; gruppe: string; stil: Stil; an: boolean;
}
export interface Symbolergebnis { gesamt: number; treffer: Symbol[]; je_satz: Record<string, number>; auch: string[] }
export interface Setliste { gruppen: Record<string, string>; sets: Symbolset[] }
export interface Paketstand { fassung: string; sets: number; symbole: number }
export interface Bearbeitung { linie: number | null; groesse: number; drehung: number; gespiegelt: boolean; mittig: boolean; farbe: string }
export interface Zeichen {
  id: string; name: string; zeichen: number; suchworte: string; quelle: string; satz_name: string; urheber: string; lizenz: string; lizenz_name: string;
  bearbeitung: Bearbeitung; bild: string; linie: number; bunt: boolean; verlauf: boolean; einbindung: string; fehler: string;
}
export interface Pruefung {
  lizenz: string; name: string; anteile: { lizenz: string; name: string; anzahl: number }[]; kommerziell: boolean; bedingungen: string[];
  konflikte: { zeichen: string[]; lizenz: string; grund: string }[];
}
export interface Satz { id: string; name: string; vorsilbe: string; geaendert: string; zeichen: Zeichen[]; pruefung: Pruefung; css: string }
export interface SatzKurz { id: string; name: string; vorsilbe: string; geaendert: string; anzahl: number; quellen: string[] }
