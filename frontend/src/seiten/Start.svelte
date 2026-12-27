<script lang="ts">
  // Stand der Sammlung mit Einlesen und Nutzungszahlen. Der Katalog kommt als eigene Seite dazu.
  import { gehe, hole, seitenFehler } from "appkern-oberflaeche";

  interface Bestand {
    familien: number;
    dateien: number;
    ausgeblendet: number;
    ordner: string;
    ordner_meldung: string;
    eingelesen: string;
  }

  let bestand = $state<Bestand | null>(null);
  let fehler = $state("");
  let laeuft = $state(false);
  const zahl = (n: number) => n.toLocaleString("de-DE");

  async function versuchen(arbeit: () => Promise<void>) {
    fehler = "";
    laeuft = true;
    try {
      await arbeit();
    } catch (f) {
      fehler = seitenFehler(f);           // antwortet die App nicht, sagt das die Schale an einer Stelle
    } finally {
      laeuft = false;
    }
  }

  const beginnen = (weg: string) => versuchen(async () => {
    await hole(`/bestand/${weg}`, { method: "POST" });
    gehe("auftraege");
  });

  versuchen(async () => {
    bestand = await hole<Bestand>("/bestand");
  });
</script>

<div class="seiten-kopf"><h1>Sammlung</h1></div>
<div class="rollfeld">
  <div class="karte">
    <div class="feld">
      <div class="was">
        <div class="name">{bestand ? `${zahl(bestand.familien)} Schriften, ${zahl(bestand.dateien)} Dateien` : "Schriften"}</div>
        <div class="beschreibung">
          {bestand?.ordner_meldung || bestand?.ordner || ""}
          {#if bestand?.eingelesen}<br />Eingelesen am {new Date(bestand.eingelesen).toLocaleString("de-DE")}{/if}
          {#if bestand?.ausgeblendet}<br />{zahl(bestand.ausgeblendet)} ausgeblendet{/if}
        </div>
      </div>
      <button class="knopf primaer" onclick={() => beginnen("einlesen")} disabled={laeuft || !bestand || !!bestand.ordner_meldung}>
        <i class="fa-solid fa-folder-open"></i> Einlesen
      </button>
    </div>
    <div class="feld">
      <div class="was">
        <div class="name">Beliebtheit und Verbreitung</div>
        <div class="beschreibung">Holt die öffentlichen Nutzungszahlen neu.</div>
      </div>
      <button class="knopf" onclick={() => beginnen("nutzung")} disabled={laeuft}><i class="fa-solid fa-chart-line"></i> Abrufen</button>
    </div>
    {#if fehler}<div class="fehlertext">{fehler}</div>{/if}
  </div>
</div>
