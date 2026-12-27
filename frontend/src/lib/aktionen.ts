// Kopieren und Herunterladen mit kurzer Meldung.
import { ApiFehler, kopieren, seitenFehler, toast, token } from "appkern-oberflaeche";

export async function kopiert(text: string, was: string): Promise<void> {
  if (await kopieren(text)) toast(`${was} kopiert`, "gut");
  else toast("Kopieren hat nicht geklappt", "warn");
}

/** Führt etwas aus und meldet einen Fehler als Toast; true, wenn es geklappt hat. */
export async function versuchen(arbeit: () => Promise<unknown>): Promise<boolean> {
  try {
    await arbeit();
    return true;
  } catch (f) {
    toast(seitenFehler(f), "warn");
    return false;
  }
}

/** Holt eine Datei der geschützten Schnittstelle und legt sie in den Downloads ab. */
export async function herunterladen(weg: string): Promise<void> {
  const antwort = await fetch(`/api/v1${weg}`, { headers: { "X-Kellerwolke-Sitzung": token() } });
  if (!antwort.ok) throw new ApiFehler(antwort.status, (await antwort.json().catch(() => ({}))).detail ?? antwort.statusText);
  const name = /filename="([^"]+)"/.exec(antwort.headers.get("content-disposition") ?? "")?.[1] ?? "fontify.zip";
  const adresse = URL.createObjectURL(await antwort.blob());
  const a = Object.assign(document.createElement("a"), { href: adresse, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(adresse), 10_000);
}
