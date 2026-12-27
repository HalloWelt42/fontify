<script lang="ts">
  // Eine Schrift ganz: großer Schriftzug, alle Schnitte, alle Zeichen, Dateien, Einbinden, Lizenz.
  import { page } from "$app/state";
  import { goto } from "$app/navigation";
  import { Auswahl, HaltenTaste, hole, json, Nachladen, seitenFehler } from "appkern-oberflaeche";
  import { ansicht, breite, telefon } from "$lib/ansicht.svelte";
  import { kopiert, versuchen } from "$lib/aktionen";
  import { groesse, zahl } from "$lib/format";
  import { ausblenden, gruppenLaden, lizenzenLaden, schrift, schriften, stamm, vergessen } from "$lib/listen.svelte";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Beschreibung from "$lib/teile/Beschreibung.svelte";
  import Einbinden from "$lib/teile/Einbinden.svelte";
  import Kategorien from "$lib/teile/Kategorien.svelte";
  import Lizenzangabe from "$lib/teile/Lizenzangabe.svelte";
  import Paket from "$lib/teile/Paket.svelte";
  import Stern from "$lib/teile/Stern.svelte";
  import Themenwahl from "$lib/teile/Themenwahl.svelte";
  import type { Schrift } from "$lib/typen";

  const JE_LADEN = 260;
  const kennung = $derived(`${page.params.quelle}/${page.params.ordner}`);
  let s = $state<Schrift | null>(null);
  let fehler = $state("");
  let css = $state("");
  let bis = $state(JE_LADEN);
  const JE_TELEFON = 42;                     // am Telefon folgen Einbinden und Lizenz weiter unten, der Rest kommt auf Wunsch
  let alle = $state(false);
  if (!stamm.gruppen.length) void versuchen(gruppenLaden);
  void versuchen(lizenzenLaden);
  const frisch = async () => { s = await schrift(kennung, true); };

  $effect(() => {
    let gilt = true;
    schrift(kennung).then(async (neu) => {
      if (!gilt) return;
      [s, fehler, bis, css, alle] = [neu, "", JE_LADEN, "", false];
      const text = await (await fetch(neu.adressen.css)).text();
      if (gilt) css = text.replaceAll('url("/', `url("${location.origin}/`);
    }).catch((f) => { if (gilt) fehler = seitenFehler(f); });
    return () => { gilt = false; };
  });

  const familie = $derived(s ? `"${s.familie.name.replaceAll('"', '\\"')}"` : "");
  const staerke = $derived(s?.familie.achsen.find((a) => a.name === "wght"));
  const reihen = $derived.by(() => {
    if (!s) return [];
    const kursiv = s.familie.schnitte.some((x) => x.stil === "italic"), aufrecht = s.familie.schnitte.some((x) => x.stil === "normal");
    const stile = [aufrecht && "normal", kursiv && "italic"].filter(Boolean) as string[];
    if (staerke) {
      const werte = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000].filter((w) => w >= staerke.von && w <= staerke.bis);
      return stile.flatMap((stil) => (werte.length ? werte : [staerke.von]).map((w) => ({ staerke: w, stil })));
    }
    const da = new Map(s.familie.schnitte.map((x) => [`${x.stil}${x.staerke}`, { staerke: x.staerke, stil: x.stil as string }]));
    return [...da.values()].sort((a, b) => b.stil.localeCompare(a.stil) || a.staerke - b.staerke);
  });
  const anzahl = $derived(s?.zeichen.reduce((n, [von, ende]) => n + ende - von + 1, 0) ?? 0);
  const zeichen = $derived.by(() => {
    const liste: string[] = [];
    for (const [von, ende] of s?.zeichen ?? [])
      for (let c = von; c <= ende && liste.length < bis; c++) if (c > 32 && !(c >= 127 && c <= 160) && !/\p{C}|\p{Z}/u.test(String.fromCodePoint(c))) liste.push(String.fromCodePoint(c));
    return liste;
  });
  // Dieselbe Adresse, die viele Webseiten schon verwenden, mit allem, was die Schrift kann
  const css2 = $derived.by(() => {
    if (!s) return "";
    const kursiv = s.familie.schnitte.some((x) => x.stil === "italic");
    const werte = staerke ? [`${staerke.von}..${staerke.bis}`] : [...new Set(reihen.map((r) => r.staerke))].sort((a, b) => a - b).map(String);
    const achsen = kursiv ? `ital,wght@${["0", "1"].flatMap((i) => werte.map((w) => `${i},${w}`)).join(";")}` : `wght@${werte.join(";")}`;
    return `${location.origin}/css2?family=${encodeURIComponent(s.familie.name).replaceAll("%20", "+")}:${achsen}`;
  });
  async function lizenzSetzen(lizenz: string) {
    if (await versuchen(() => hole(`/schriften/${kennung}`, { method: "PATCH", ...json({ lizenz }) }))) await frisch();
  }
  async function loeschen() {
    if (!(await versuchen(() => hole(`/schriften/${kennung}`, { method: "DELETE" })))) return;
    vergessen(kennung);
    schriften.treffer = schriften.treffer.filter((t) => t.kennung !== kennung);
    await goto("/schriften?meine=eigen");
  }
  const link = $derived(s ? `<link rel="stylesheet" href="${location.origin}${s.adressen.css}">` : "");
</script>

<svelte:head>{#if s}<link rel="stylesheet" href={s.adressen.css} />{/if}</svelte:head>

{#if s}
  {const f = $derived(s.familie)}
  <div class="leib zwei" style:--rechts={breite("seite")}>
    <main>
      <div class="skopf"><a class="kn nur" href="/schriften" title="Zurück" aria-label="Zurück" onclick={(e) => { if (history.length > 1) { e.preventDefault(); history.back(); } }}><i class="fa-solid fa-arrow-left"></i></a><h1>{f.name}</h1><span class="unter">{f.gestalter}</span><Stern {kennung} an={s.favorit} ongeaendert={frisch} /></div>
      <div class="rollen seite">
      <div class="gross" style:font-family={familie}>{telefon.current ? "Herbstfest" : ansicht.probetext.length > 22 ? "Herbstfest im Garten" : ansicht.probetext || f.name}</div>
      {#if f.beschreibung}{#key kennung}<Beschreibung {kennung} original={f.beschreibung} deutsch={s.beschreibung_de} />{/key}{/if}
      {#each reihen as r (r.stil + r.staerke)}
        <div class="schnitt"><em>{r.staerke}{#if r.stil === "italic"} <i class="fa-solid fa-italic" title="kursiv"></i>{/if}</em><p style:font-family={familie} style:font-weight={r.staerke} style:font-style={r.stil}>{ansicht.probetext || f.name}</p></div>
      {/each}
      <h3>Zeichen</h3>
      <div class="gl breit" style:font-family={familie}>{#each telefon.current && !alle ? zeichen.slice(0, JE_TELEFON) : zeichen as z (z)}<button title="U+{z.codePointAt(0)!.toString(16).toUpperCase().padStart(4, '0')}, Klick kopiert" onclick={() => kopiert(z, z)}>{z}</button>{/each}</div>
      {#if telefon.current && !alle}{#if anzahl > JE_TELEFON}<button class="kn" onclick={() => (alle = true)}>Alle {zahl(anzahl)} Zeichen</button>{/if}
      {:else}<Nachladen geladen={Math.min(bis, anzahl)} gesamt={anzahl} onmehr={() => (bis += JE_LADEN)} einheit="Zeichen" />{/if}
    </div></main>
    <div class="telefonleiste nur-telefon"><Themenwahl {kennung} klasse="kn" text="Zu Thema" links /><button class="kn" onclick={() => kopiert(link, "CSS")}><i class="fa-solid fa-code"></i>CSS</button></div>
    <Anfasser name="seite" seite="rechts" />
    <aside class="insp rechts">
      <div class="tz"><Themenwahl {kennung} klasse="kn" text="Thema" links />
        <button class="kn" onclick={async () => { if (await versuchen(() => ausblenden(kennung, !s!.ausgeblendet))) s = await schrift(kennung); }}><i class="fa-solid {s.ausgeblendet ? 'fa-eye' : 'fa-eye-slash'}"></i>{s.ausgeblendet ? "Einblenden" : "Ausblenden"}</button></div>
      <h3>Kategorien</h3>
      {#key kennung}<Kategorien {kennung} einordnung={s.einordnung} ongeaendert={frisch} />{/key}
      <Einbinden wege={[{ titel: "CSS", code: `${link}\n\nfont-family: ${familie};` }, { titel: "CSS2", code: css2 }, { titel: "@font-face", code: css }, { titel: "API", code: `${location.origin}/api/v1/schriften/${kennung}` }]} />
      {#key kennung}<Paket {kennung} staerken={[...new Set(reihen.map((r) => r.staerke))]} />{/key}
      <dl><dt>Zeichen</dt><dd>{zahl(anzahl)}</dd><dt>Sprachen</dt><dd title={s.sprachen.map((x) => x.name_de).join(", ")}>{zahl(s.sprachen.length)}</dd>
        {#if staerke}<dt>Stärke</dt><dd>{staerke.von} bis {staerke.bis}, stufenlos</dd>{/if}
        {#if s.rang.beliebtheit}<dt>Beliebtheit</dt><dd>Platz {zahl(s.rang.beliebtheit)}</dd>{/if}{#if s.rang.verbreitung}<dt>Verbreitung</dt><dd>Platz {zahl(s.rang.verbreitung)}</dd>{/if}
        {#if f.hinzugefuegt}<dt>Datum</dt><dd>{new Date(f.hinzugefuegt).toLocaleDateString("de-DE")}</dd>{/if}</dl>
      <h3>Dateien</h3>
      <ul>{#each f.schnitte as x (x.datei)}<li><a class="li" href={s.adressen.dateien[x.datei]} download title="{x.datei} herunterladen"><span>{x.datei}</span><em>{groesse(x.groesse)}</em></a></li>{/each}</ul>
      <Lizenzangabe lizenz={s.lizenz} text={s.adressen.lizenztext} />
      {#if f.eigen}
        <h3>Eigene Schrift</h3>
        <span class="unter">{f.eigen.projekt ? `${f.eigen.projekt} ${f.eigen.version}` : f.eigen.art === "werkstatt" ? "Aus der Werkstatt" : "Hochgeladen"}, {new Date(f.eigen.seit).toLocaleDateString("de-DE")}</span>
        {#if f.eigen.art !== "werkstatt"}<h3>Lizenz ändern</h3>
        <Auswahl titel="Lizenz" wert={s.lizenz.id} onwahl={lizenzSetzen} optionen={stamm.lizenzen.map((l) => ({ wert: l.id, titel: l.name }))} />{/if}
        <span class="weg-damit"><HaltenTaste klasse="kn" titel="{f.name} mit {f.schnitte.length} Dateien ({groesse(f.schnitte.reduce((n, x) => n + x.groesse, 0))}) löschen: eine Sekunde halten. Eingebundene Seiten verlieren die Schrift." onausgeloest={loeschen}><i class="fa-solid fa-trash"></i><span>Schrift löschen</span></HaltenTaste></span>
      {/if}
    </aside>
  </div>
{:else if fehler}
  <div class="nichts"><i class="fa-solid fa-font"></i><p>{fehler}</p><a class="kn" href="/schriften">Zum Katalog</a></div>
{/if}
