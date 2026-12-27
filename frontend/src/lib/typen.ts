// Antworten der Schnittstelle, wie sie das Backend beschreibt (backend/app/api.py, eigenes_api.py, symbol_api.py, misch_api.py).
export interface Einordnung { kategorie: string; wert: number; herkunft: string }
export interface Rang { beliebtheit: number | null; verbreitung: number | null }
export interface Treffer {
  kennung: string; name: string; gestalter: string; lizenz: string; variabel: boolean; schnitte: number; kursiv: boolean;
  kategorien: Einordnung[]; rang: Rang; ausgeblendet: boolean; favorit: boolean; eigen: boolean;
}
export interface Ergebnis {
  gesamt: number; treffer: Treffer[]; verstanden: { text: string; kategorien: string[]; sprachen: number; treffer: number }[];
  je_kategorie: Record<string, number>; je_meine: { favorit: number; eigen: number }; vorschlaege: string[]; sprung: Record<string, number>;
  woertlich: number; begriffe: string[]; hinweis: string;
}
/** Semantische Suche: an, sobald die Leitstelle eingerichtet ist; `fertig`, wenn die Embeddings zum Bestand passen */
export interface Semantikstand { an: boolean; schriften: number; symbole: number; fertig: boolean }
export interface Kategorie { id: string; de: string; en: string; anzahl: number }
export interface Gruppe { id: string; de: string; en: string; kategorien: Kategorie[] }
export interface Erklaerung { erlaubt: string[]; bedingungen: string[]; verboten: string[] }
export interface Lizenz { id: string; name: string; spdx: string; adresse: string; kommerziell: boolean; text: string; de: Erklaerung }
export interface Schnitt { datei: string; stil: "normal" | "italic"; staerke: number; voller_name: string; urheber: string; groesse: number }
export interface Eigenangaben { art: "datei" | "github" | "werkstatt"; projekt: string; version: string; seit: string; lizenz_aus: "" | "datei" | "github" | "hand" }
export interface Schrift {
  familie: { kennung: string; name: string; gestalter: string; hinzugefuegt: string; schnitte: Schnitt[];
             achsen: { name: string; von: number; bis: number }[]; beschreibung: string; lizenz: string; eigen: Eigenangaben | null };
  beschreibung_de: string; einordnung: Einordnung[]; sprachen: { kennung: string; name_de: string }[]; zeichen: [number, number][];
  nutzung: Rang; rang: Rang; ausgeblendet: boolean; favorit: boolean; themen: string[]; lizenz: Lizenz;
  adressen: { css: string; vorschau: string; lizenztext: string; dateien: Record<string, string> };
}
export interface Sprache { kennung: string; code: string; name_de: string; eigenname: string; anzahl: number }
export interface Bestand { familien: number; ausgeblendet: number; eigene: number; dateien: number; groesse: number; ordner: string; ordner_meldung: string; eingelesen: string; veraltet: boolean }

export type Stil = "linie" | "flaeche" | "bunt";
export interface Symbol { satz: string; name: string; svg: string }
export interface Symbolset {
  kennung: string; name: string; anzahl: number; urheber: string; urheber_adresse: string; lizenz: string; gruppe: string; stil: Stil; an: boolean;
}
export interface Symbolergebnis { gesamt: number; treffer: Symbol[]; je_satz: Record<string, number>; auch: string[]; woertlich: number; begriffe: string[]; hinweis: string }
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

export interface Teil { familie: string; gruppen: string[]; einzeln: string; groesse: number | null; kursiv: boolean; achsen: Record<string, number> }
export interface TeilSicht extends Teil {
  schriftname: string; gestalter: string; lizenz: string; lizenz_name: string; achsenwahl: { name: string; titel: string; von: number; bis: number; wert: number }[];
  hat_kursiv: boolean; zeichen: [number, number][]; anzahl: number; wirkt: number; fehler: string;
}
export interface Mischung {
  id: string; name: string; geaendert: string; teile: TeilSicht[]; staerken: number[]; kursiv: boolean; zeichen: string[]; moegliche_staerken: number[];
  kann_variabel: boolean; kann_kursiv: boolean; pruefung: Pruefung; hindernis: string; ergebnis: string; aktuell: boolean; abdruck: string;
}
export interface MischungKurz { id: string; name: string; geaendert: string; anzahl: number }
export interface Ersatzschriften { familie: string; vorschlaege: { kennung: string; name: string; lizenz_name: string }[] }
export interface Wahl { id: string; name: string }

export interface Rolle { name: string; familie: string; staerke: number }
export interface RolleSicht extends Rolle { schriftname: string; variabel: boolean; kursiv: boolean; lizenz: string; marke: string }
export interface Thema { id: string; name: string; geaendert: string; rollen: RolleSicht[]; css: string }
export interface Bereit { familie: Schrift["familie"]; groesse: number; vorhanden: string[]; bild: { pfad: string; breite: number; hoehe: number } }
export interface Bereitstand { schriften: Bereit[]; fehler: string[] }
export interface Angebot { projekt: string; name: string; version: string; lizenz: string; dateien: { name: string; groesse: number }[] }

export interface Nutzer { art: "favorit" | "thema" | "mischung"; id: string; name: string }
export interface Neuerung {
  kennung: string; name: string; art: "neu" | "geaendert" | "entfaellt"; schriftdateien: boolean; schnitte: number; variabel: boolean;
  benutzt: Nutzer[]; festgehalten: boolean; uebernommen: boolean;
}
export interface Updates {
  nachgesehen: string; moeglich: boolean; meldung: string; wartet: boolean; datum: string; familien: Neuerung[]; symbole_hier: string; symbole_neu: string; anzahl: number;
}
export interface Unterschied { version_alt: string; version_neu: string; anders: number[]; breite: number[]; neu: number[]; weg: number[]; staerke: number | null }
export interface Schnittvergleich { staerke: number; kursiv: boolean; neu: boolean; unterschied: Unterschied }
export interface Neuerungsblick {
  neuerung: Neuerung; gestalter: string; lizenz_alt: string; lizenz_neu: string; beschreibung: string; schnitte: Schnittvergleich[]; zeichen: [number, number][]; entfallen: string[];
}
