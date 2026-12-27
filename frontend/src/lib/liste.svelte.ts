// Eine Trefferliste, die beim Rollen nachlädt. Sie bleibt beim Wechsel der Seite stehen, samt Rollposition: Zurück führt
// an dieselbe Stelle.
// Gesucht wird in zwei Schritten: Worttreffer kommen sofort, Ähnliches hängt sich danach unten an und schiebt nichts weg.
import { abfrage, hole, seitenFehler } from "appkern-oberflaeche";

interface Antwort<T> { gesamt: number; treffer: T[]; hinweis: string }
const TIPPPAUSE = 350;
const WARTEN_AEHNLICH = 15_000, WARTEN_KI = 60_000;    // muss ein Modell erst geladen werden, dauert es länger
const KUERZESTE_FRAGE = 3;
const GENUG = 120;                           // wie im Backend (sinn.toml): So viele Worttreffer brauchen nichts Ähnliches

export class Liste<T, A extends Antwort<T>> {
  antwort = $state.raw<A | null>(null);
  treffer = $state.raw<T[]>([]);
  laedt = $state(false);
  deutet = $state(false);                    // die semantische Suche ist noch unterwegs
  fehler = $state("");
  oben = 0;                                  // Rollposition, führt die Seite nach
  #anfrage: Record<string, unknown> = {};
  #schluessel = "";
  #nummer = 0;
  #lauf = 0;

  constructor(private weg: string, private jeAbruf: number, private semantisch: () => Promise<boolean>) {}

  /** Neue Suche; die alten Treffer bleiben stehen, bis die neuen da sind. `ki`: ein Sprachmodell deutet die Eingabe. */
  async suchen(anfrage: Record<string, unknown>, ki = false, frisch = false): Promise<void> {
    const schluessel = JSON.stringify([anfrage, ki]);
    if (schluessel === this.#schluessel && !frisch && !this.fehler) return;
    if (schluessel === this.#schluessel && !this.deutet && this.antwort) {
      await this.#holen(0, Math.max(this.jeAbruf, this.treffer.length));
      return;
    }
    this.#schluessel = schluessel;
    this.#anfrage = anfrage;
    const lauf = ++this.#lauf;
    this.deutet = String(anfrage.q ?? "").trim().length >= KUERZESTE_FRAGE;
    await this.#holen(0, this.jeAbruf);
    if (lauf !== this.#lauf) return;
    this.oben = 0;
    if (this.deutet) await this.#nachreichen(lauf, ki);
  }

  mehr = (): Promise<void> => this.#holen(this.treffer.length, this.jeAbruf);

  /** Lädt, bis die Stelle dabei ist (Sprung zu einem Buchstaben). */
  async bis(stelle: number): Promise<void> {
    while (this.treffer.length <= stelle && this.antwort && this.treffer.length < this.antwort.gesamt && !this.fehler)
      await this.#holen(this.treffer.length, 200);
  }

  /** Scheitert das, bleiben die Worttreffer stehen. */
  async #nachreichen(lauf: number, ki: boolean): Promise<void> {
    try {
      if (this.fehler || !(await this.semantisch()) || (!ki && (this.antwort?.gesamt ?? 0) >= GENUG)) return;
      if (!ki) await new Promise((fertig) => setTimeout(fertig, TIPPPAUSE));
      if (lauf !== this.#lauf) return;
      const anfrage = { ...this.#anfrage, bedeutung: ki ? "ki" : "aehnlich" };
      const a = await hole<A>(this.weg + abfrage({ ...anfrage, ab: 0, anzahl: Math.min(200, Math.max(this.jeAbruf, this.treffer.length)) }),
        { zeitgrenzeMs: ki ? WARTEN_KI : WARTEN_AEHNLICH });
      if (lauf !== this.#lauf) return;
      this.#anfrage = anfrage;
      this.antwort = a;
      if (a.treffer.length >= this.treffer.length) this.treffer = a.treffer;     // sonst ist schon mehr geladen, der Anfang ist derselbe
    } catch {
      if (ki && lauf === this.#lauf && this.antwort) this.antwort = { ...this.antwort, hinweis: "Die semantische Suche antwortet gerade nicht." };
    } finally {
      if (lauf === this.#lauf) this.deutet = false;
    }
  }

  async #holen(ab: number, anzahl: number): Promise<void> {
    const nummer = ++this.#nummer;
    const anfrage = this.#anfrage;
    this.laedt = true;
    this.fehler = "";
    try {
      const a = await hole<A>(this.weg + abfrage({ ...anfrage, ab, anzahl: Math.min(200, anzahl) }));
      if (nummer !== this.#nummer || anfrage !== this.#anfrage) return;            // inzwischen kam Ähnliches dazu
      this.antwort = a;
      this.treffer = ab ? [...this.treffer, ...a.treffer] : a.treffer;
    } catch (f) {
      if (nummer === this.#nummer) this.fehler = seitenFehler(f) || "Keine Verbindung";
    } finally {
      if (nummer === this.#nummer) this.laedt = false;
    }
  }
}
