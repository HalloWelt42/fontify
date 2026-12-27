<script lang="ts">
  // Eigene Schriften hinzufügen: Dateien ablegen oder ein GitHub-Projekt ansehen, prüfen, übernehmen.
  import { goto } from "$app/navigation";
  import { Auswahl, beiAuftrag, hole, json } from "appkern-oberflaeche";
  import { onMount } from "svelte";
  import { breite } from "$lib/ansicht.svelte";
  import { versuchen } from "$lib/aktionen";
  import { groesse, menge } from "$lib/format";
  import { lizenzenLaden, schriften, stamm } from "$lib/listen.svelte";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Probe from "$lib/teile/Probe.svelte";
  import type { Angebot, Bereit, Bereitstand, Ergebnis, Treffer } from "$lib/typen";

  let bereit = $state<Bereit[]>([]);
  let fehler = $state<string[]>([]);
  let eigene = $state.raw<Treffer[]>([]);
  let lizenz = $state<Record<string, string>>({});
  let liest = $state(false);
  let ueber = $state(false);
  let datei: HTMLInputElement;
  let adresse = $state("");
  let angebot = $state<Angebot | null>(null);
  let sieht = $state(false);
  let laedt = $state("");
  const ERLAUBT = /\.(ttf|otf|woff2?|zip)$/i;

  function zeigen(stand: Bereitstand) { bereit = stand.schriften; fehler = stand.fehler; }
  const eigeneLaden = async () => { eigene = (await hole<Ergebnis>("/schriften?meine=eigen&ausgeblendet=auch&sortierung=neu&anzahl=200")).treffer; };
  onMount(() => {
    void versuchen(async () => { await Promise.all([hole<Bereitstand>("/eigene/bereit").then(zeigen), eigeneLaden(), lizenzenLaden()]); });
    return beiAuftrag((a) => {
      if (a.art !== "github" || !["fertig", "fehler", "abgebrochen"].includes(a.zustand)) return;
      laedt = "";
      if (a.zustand === "fertig") { angebot = null; adresse = ""; void versuchen(async () => zeigen(await hole<Bereitstand>("/eigene/bereit"))); }
    });
  });

  async function hochladen(liste: FileList | null | undefined) {
    ueber = false;
    const alle = [...(liste ?? [])], gute = alle.filter((d) => ERLAUBT.test(d.name));
    if (!gute.length) { if (alle.length) fehler = alle.map((d) => d.name); return; }
    const daten = new FormData();
    for (const d of gute) daten.append("dateien", d);
    liest = true;
    if (await versuchen(async () => zeigen(await hole<Bereitstand>("/eigene/dateien", { method: "POST", body: daten })))) fehler = [...fehler, ...alle.filter((d) => !gute.includes(d)).map((d) => d.name)];
    liest = false;
    datei.value = "";
  }
  async function ansehen(e: SubmitEvent) {
    e.preventDefault();
    sieht = true;
    angebot = null;
    await versuchen(async () => { angebot = await hole<Angebot>(`/eigene/github?adresse=${encodeURIComponent(adresse.trim())}`); });
    sieht = false;
  }
  async function holen(name: string) {
    laedt = name;
    if (!(await versuchen(() => hole("/eigene/github", { method: "POST", ...json({ adresse: angebot!.projekt, datei: name }) })))) laedt = "";
  }
  async function weglassen(kennungen: string[]) {
    for (const k of kennungen) if (!(await versuchen(() => hole(`/eigene/bereit/${k.split("/")[1]}`, { method: "DELETE" })))) return;
    bereit = bereit.filter((b) => !kennungen.includes(b.familie.kennung));
  }
  async function uebernehmen() {
    const wahl = bereit.map((b) => ({ kennung: b.familie.kennung, lizenz: lizenz[b.familie.kennung] ?? null }));
    liest = true;
    if (await versuchen(() => hole("/eigene/uebernehmen", { method: "POST", ...json(wahl) }))) {
      bereit = [];
      schriften.antwort = null;                // die Liste im Katalog lädt frisch
      await goto(wahl.length === 1 ? `/schriften/${wahl[0].kennung}` : "/schriften?meine=eigen");
    }
    liest = false;
  }
  const herkunft = (b: Bereit) => ({ "": "keine Angabe in der Datei", datei: "aus der Datei gelesen", github: "vom Projekt", hand: "" })[b.familie.eigen?.lizenz_aus ?? ""];
</script>

<div class="leib zwei" style:--rechts={breite("eigene")}>
  <main>
    <div class="skopf"><a class="kn nur" href="/schriften" title="Zurück" aria-label="Zurück"><i class="fa-solid fa-arrow-left"></i></a><h1>Schriften hinzufügen</h1></div>
    <div class="rollen seite hinzu">
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div class={["ablage", { ueber }]} ondragover={(e) => { e.preventDefault(); ueber = true; }} ondragleave={() => (ueber = false)} ondrop={(e) => { e.preventDefault(); void hochladen(e.dataTransfer?.files); }}>
        <i class="fa-solid {liest ? 'fa-spinner fa-spin' : 'fa-file-arrow-up'}"></i><b>{liest ? "Wird gelesen" : "Dateien hierher ziehen"}</b><span class="unter">TTF, OTF, WOFF, WOFF2, ZIP</span>
        <button class="kn" disabled={liest} onclick={() => datei.click()}>Auswählen</button>
        <input type="file" name="schriften" multiple hidden accept=".ttf,.otf,.woff,.woff2,.zip" bind:this={datei} onchange={() => hochladen(datei.files)} />
      </div>
      <form class="githubzeile" onsubmit={ansehen}><label class="feld"><i class="fa-brands fa-github"></i><input name="github" placeholder="github.com/name/projekt" autocomplete="off" spellcheck="false" bind:value={adresse} /></label><button class="kn" disabled={sieht || adresse.trim().length < 3}>{#if sieht}<i class="fa-solid fa-spinner fa-spin"></i>{/if}Ansehen</button></form>
      {#if angebot}
        <h3>{angebot.name} {angebot.version}</h3>
        {#each angebot.dateien as d, i (d.name)}
          <div class="zeile"><div><b>{d.name}</b><span class="unter">{d.groesse ? groesse(d.groesse) : "Größe unbekannt"}{i === 0 ? ", passt am besten" : ""}</span></div><div class="rechts"><button class="kn" disabled={!!laedt} onclick={() => holen(d.name)}><i class="fa-solid {laedt === d.name ? 'fa-spinner fa-spin' : 'fa-download'}"></i>Laden</button></div></div>
        {/each}
      {/if}
      {#if fehler.length}<div class="hinweis"><i class="fa-solid fa-triangle-exclamation"></i><span>Nicht lesbar: {fehler.join(", ")}</span></div>{/if}
      {#if bereit.length}
        <h3>Bereit zum Übernehmen</h3>
        {#each bereit as b (b.familie.kennung)}
          <div class="zeile bereit">
            <div><svg class="schriftbild" viewBox="0 0 {b.bild.breite} {b.bild.hoehe}" role="img" aria-label={b.familie.name}><path d={b.bild.pfad} /></svg><span class="unter">{b.familie.name}{b.familie.eigen?.version ? ` ${b.familie.eigen.version}` : ""}, {b.familie.achsen.length ? "variabel" : menge(b.familie.schnitte.length, "Schnitt", "Schnitte")}, {groesse(b.groesse)}{b.vorhanden.length ? ", gibt es schon" : ""}</span></div>
            <div class="lizenzwahl"><Auswahl titel="Lizenz von {b.familie.name}" wert={lizenz[b.familie.kennung] ?? b.familie.lizenz} onwahl={(w: string) => (lizenz[b.familie.kennung] = w)} optionen={stamm.lizenzen.map((l) => ({ wert: l.id, titel: l.name }))} /><span class={["unter", { warnung: !b.familie.eigen?.lizenz_aus }]}>{lizenz[b.familie.kennung] ? "von Hand gewählt" : herkunft(b)}</span></div>
            <button class="kn nur" title="{b.familie.name} weglassen" aria-label="{b.familie.name} weglassen" onclick={() => weglassen([b.familie.kennung])}><i class="fa-solid fa-xmark"></i></button>
          </div>
        {/each}
      {/if}
    </div>
    {#if bereit.length}<div class="speichern"><button class="kn" disabled={liest} onclick={() => weglassen(bereit.map((b) => b.familie.kennung))}>Abbrechen</button><button class="haupt" disabled={liest} onclick={uebernehmen}>{menge(bereit.length, "Schrift", "Schriften")} übernehmen</button></div>{/if}
  </main>
  <Anfasser name="eigene" seite="rechts" />
  <aside class="insp rechts">
    <h2 class="oben">Eigene</h2><span class="unter">{menge(eigene.length, "Schrift", "Schriften")}</span>
    <ul class="eigene">{#each eigene as t (t.kennung)}<li><a class="wahlzeile" href="/schriften/{t.kennung}" title={t.name}><Probe schrift={t} text={t.name} groesse={24} /></a></li>{/each}</ul>
  </aside>
</div>
