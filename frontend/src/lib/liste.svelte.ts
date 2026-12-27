// Eine Trefferliste, die beim Rollen nachlädt. Sie bleibt beim Wechsel der Seite stehen, samt Rollposition: Zurück führt
// an dieselbe Stelle.
import { abfrage, hole, seitenFehler } from "appkern-oberflaeche";

export class Liste<T, A extends { gesamt: number; treffer: T[] }> {
  antwort = $state.raw<A | null>(null);
  treffer = $state.raw<T[]>([]);
  laedt = $state(false);
  fehler = $state("");
  oben = 0;                                  // Rollposition, führt die Seite nach
  #anfrage: Record<string, unknown> = {};
  #schluessel = "";
  #nummer = 0;

  constructor(private weg: string, private jeAbruf: number) {}

  /** Neue Suche; die alten Treffer bleiben stehen, bis die neuen da sind. */
  async suchen(anfrage: Record<string, unknown>, frisch = false): Promise<void> {
    const schluessel = JSON.stringify(anfrage);
    if (schluessel === this.#schluessel && !frisch && !this.fehler) return;
    const selbe = schluessel === this.#schluessel;
    this.#schluessel = schluessel;
    this.#anfrage = anfrage;
    await this.#holen(0, selbe ? Math.max(this.jeAbruf, this.treffer.length) : this.jeAbruf);
    if (!selbe) this.oben = 0;
  }

  mehr = (): Promise<void> => this.#holen(this.treffer.length, this.jeAbruf);

  /** Lädt, bis die Stelle dabei ist (Sprung zu einem Buchstaben). */
  async bis(stelle: number): Promise<void> {
    while (this.treffer.length <= stelle && this.antwort && this.treffer.length < this.antwort.gesamt && !this.fehler)
      await this.#holen(this.treffer.length, 200);
  }

  async #holen(ab: number, anzahl: number): Promise<void> {
    const nummer = ++this.#nummer;
    this.laedt = true;
    this.fehler = "";
    try {
      const a = await hole<A>(this.weg + abfrage({ ...this.#anfrage, ab, anzahl: Math.min(200, anzahl) }));
      if (nummer !== this.#nummer) return;
      this.antwort = a;
      this.treffer = ab ? [...this.treffer, ...a.treffer] : a.treffer;
    } catch (f) {
      if (nummer === this.#nummer) this.fehler = seitenFehler(f) || "Keine Verbindung";
    } finally {
      if (nummer === this.#nummer) this.laedt = false;
    }
  }
}
