<script lang="ts">
  import { goto } from "$app/navigation";
  import { beiAuftrag, hole, wann } from "appkern-oberflaeche";
  import { onMount } from "svelte";
  import { versuchen } from "$lib/aktionen";
  import { groesse, menge, zahl } from "$lib/format";
  import type { Bestand, Paketstand, Semantikstand } from "$lib/typen";
  let bestand = $state<Bestand | null>(null);
  let paket = $state<Paketstand | null>(null);
  let sinn = $state<Semantikstand | null>(null);
  const laden = () => versuchen(async () => { [bestand, paket, sinn] = await Promise.all([hole<Bestand>("/bestand"), hole<Paketstand>("/symbolpaket"), hole<Semantikstand>("/semantik")]); });
  onMount(() => { void laden(); return beiAuftrag((a) => { if (a.zustand === "fertig") void laden(); }); });
  const beginnen = async (weg: string) => { if (await versuchen(() => hole(weg, { method: "POST" }))) await goto("/einstellungen?gruppe=auftraege"); };
</script>

<div class="rollen verw">
  <h2>Bestand</h2>
  <div class="zeile"><div><b>Schriften</b>
      {#if bestand}<span class="unter">{zahl(bestand.familien)} Schriften, {zahl(bestand.dateien)} Dateien, {groesse(bestand.groesse)}</span>
        <span class={["unter", { warnung: !!bestand.ordner_meldung && !!bestand.ordner }]}>{!bestand.ordner ? "Die freie Schriftensammlung lädt Fontify selbst, gut 4 GB. Liegt sie schon auf einem Laufwerk, gib den Ordner an." : bestand.ordner_meldung || bestand.ordner}</span>
        {#if bestand.eingelesen}<span class="unter">Eingelesen {wann(bestand.eingelesen)}{bestand.veraltet ? ", die Regeln sind neuer" : ""}</span>{/if}{/if}</div>
    <div class="rechts">{#if bestand && !bestand.ordner}<a class="kn" href="/einstellungen?gruppe=Sammlung"><i class="fa-solid fa-folder-open"></i>Ordner angeben</a><button class="kn" onclick={() => beginnen("/sammlung")}><i class="fa-solid fa-download"></i>Sammlung holen</button>
    {:else}<button class="kn" disabled={!bestand || !!bestand.ordner_meldung} onclick={() => beginnen("/bestand/einlesen")}><i class="fa-solid fa-rotate"></i>Neu einlesen</button>{/if}</div></div>
  <div class="zeile"><div><b>Eigene Schriften</b>{#if bestand}<span class="unter">{bestand.eigene ? menge(bestand.eigene, "Schrift", "Schriften") : "Hochladen oder von GitHub holen"}</span>{/if}</div>
    <div class="rechts"><a class="kn" href="/schriften/neu"><i class="fa-solid fa-plus"></i>Hinzufügen</a></div></div>
  <div class="zeile"><div><b>Beliebtheit & Verbreitung</b><span class="unter">Öffentliche Nutzungszahlen zum Filtern und Sortieren</span></div>
    <div class="rechts"><button class="kn" onclick={() => beginnen("/bestand/nutzung")}><i class="fa-solid fa-chart-line"></i>Abrufen</button></div></div>
  <div class="zeile"><div><b>Symbole</b>
      {#if paket}<span class="unter">{paket.fassung ? `${zahl(paket.symbole)} Symbole in ${zahl(paket.sets)} Sets, Version ${paket.fassung}` : "Noch kein Symbolpaket geladen, rund 170 MB"}</span>{/if}</div>
    <div class="rechts"><button class="kn" onclick={() => beginnen("/symbolpaket")}><i class="fa-solid fa-download"></i>{paket?.fassung ? "Nach neuer Version sehen" : "Symbolpaket holen"}</button></div></div>
  <div class="zeile"><div><b>Semantische Suche</b>
      {#if sinn}<span class="unter">{!sinn.an ? "Braucht die Leitstelle, gesucht wird nach Wörtern" : `Embeddings für ${zahl(sinn.schriften)} Schriften und ${zahl(sinn.symbole)} Symbolbegriffe${sinn.fertig ? "" : ", noch nicht vollständig"}`}</span>{/if}</div>
    <div class="rechts">{#if sinn && !sinn.an}<a class="kn" href="/einstellungen?gruppe=Verbindungen"><i class="fa-solid fa-plug"></i>Leitstelle einrichten</a>{:else}<button class="kn" disabled={!sinn || sinn.fertig} onclick={() => beginnen("/semantik")}><i class="fa-solid fa-wand-magic-sparkles"></i>Embeddings rechnen</button>{/if}</div></div>
  <p class="unter">Fontify {__APP_FASSUNG__}</p>
</div>
