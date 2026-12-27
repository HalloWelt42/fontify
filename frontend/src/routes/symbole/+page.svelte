<script lang="ts">
  // Symbole aus allen Sets: links Filter und Sets, in der Mitte das Raster, rechts das gewählte Symbol und die Icon-Font.
  import { page } from "$app/state";
  import { beiAuftrag, hole, Nachladen } from "appkern-oberflaeche";
  import { onMount } from "svelte";
  import { ansicht, breite, type Hintergrund } from "$lib/ansicht.svelte";
  import { herunterladen, kopiert, versuchen } from "$lib/aktionen";
  import { farbeIn } from "$lib/farbe.svelte";
  import { menge, treffermenge, zahl } from "$lib/format";
  import { lizenzenLaden, lizenzName, satzVon, semantik, setsLaden, stamm, symbole } from "$lib/listen.svelte";
  import { setzen, umschalten } from "$lib/ort";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Bild from "$lib/teile/Bild.svelte";
  import Deutung from "$lib/teile/Deutung.svelte";
  import Einbinden from "$lib/teile/Einbinden.svelte";
  import Farbwahl from "$lib/teile/Farbwahl.svelte";
  import Lizenzangabe from "$lib/teile/Lizenzangabe.svelte";
  import Lizenzlage from "$lib/teile/Lizenzlage.svelte";
  import Regler from "$lib/teile/Regler.svelte";
  import Satzraster from "$lib/teile/Satzraster.svelte";
  import Satzwahl from "$lib/teile/Satzwahl.svelte";
  import { goto } from "$app/navigation";
  import type { Lizenz, Stil, Symbol, Symbolset } from "$lib/typen";
  import { umschalten as aufnehmen, werkstatt, werkstattLaden } from "$lib/werkstatt.svelte";

  const p = $derived(page.url.searchParams);
  const anfrage = $derived({ q: p.get("q") ?? "", satz: p.getAll("satz"), gruppe: p.getAll("gruppe"), lizenz: p.getAll("lizenz"), stil: p.getAll("stil") });
  const ki = $derived(p.has("ki") && !!anfrage.q);
  $effect(() => { void symbole.suchen($state.snapshot(anfrage), ki); });
  let rollfeld = $state<HTMLElement>();
  const laden = (frisch: boolean) => versuchen(async () => {
    await Promise.all([setsLaden(), lizenzenLaden(), werkstattLaden()]);
    if (frisch) await symbole.suchen($state.snapshot(anfrage), ki, true);
  });
  onMount(() => {
    void laden(false);
    if (rollfeld) rollfeld.scrollTop = symbole.oben;
    return beiAuftrag((a) => { if (a.art === "symbolpaket" && a.zustand === "fertig") void laden(true); });
  });
  $effect(() => { if (symbole.antwort && symbole.oben === 0 && rollfeld) rollfeld.scrollTop = 0; });

  const wahl = $derived(p.get("wahl") ?? "");
  let gezeigt = $state<{ symbol: Symbol; satz: Symbolset; lizenz: Lizenz; adresse: string } | null>(null);
  $effect(() => {
    if (!wahl) { gezeigt = null; return; }
    let gilt = true;
    hole<NonNullable<typeof gezeigt>>(`/symbole/${wahl.replace(":", "/")}`).then((s) => { if (gilt) gezeigt = s; }, () => { if (gilt) gezeigt = null; });
    return () => { gilt = false; };
  });

  const drin = $derived(new Set(werkstatt.satz?.zeichen.map((z) => z.quelle)));
  const kennung = (s: Symbol) => `${s.satz}:${s.name}`;
  let satzfilter = $state("");
  const sets = $derived(stamm.setliste.sets.filter((s) => s.an && s.name.toLowerCase().includes(satzfilter.toLowerCase()))
    .map((s) => ({ ...s, treffer: anfrage.q ? (symbole.antwort?.je_satz[s.kennung] ?? 0) : s.anzahl, gewaehlt: anfrage.satz.includes(s.kennung) }))
    .filter((s) => s.gewaehlt || (s.treffer && symbole.antwort?.je_satz[s.kennung] !== undefined)));
  const ausgeschaltet = $derived(stamm.setliste.sets.filter((s) => !s.an));
  const lizenzen = $derived([...new Set(stamm.setliste.sets.map((s) => s.lizenz))]);
  const gefiltert = $derived(anfrage.satz.length + anfrage.gruppe.length + anfrage.lizenz.length + anfrage.stil.length);
  const STILE: [Stil, string][] = [["linie", "Linie"], ["flaeche", "Fläche"], ["bunt", "Mehrfarbig"]];
  const HINTERGRUND: Record<Hintergrund, { weiter: Hintergrund; name: string }> = { "": { weiter: "hell", name: "wie die Seite" }, hell: { weiter: "dunkel", name: "hell" }, dunkel: { weiter: "", name: "dunkel" } };
  const farbe = $derived(ansicht.farbe || farbeIn(ansicht.hintergrund));
  let filterOffen = $state(false);

  const schalten = (satz: string, an: boolean) => versuchen(async () => {
    await hole(`/symbolsets/${satz}/aus`, { method: an ? "DELETE" : "PUT" });
    await Promise.all([setsLaden(), symbole.suchen($state.snapshot(anfrage), ki, true)]);
  });
  const adresse = $derived.by(() => {
    if (!gezeigt) return "";
    return `${location.origin}${gezeigt.adresse}${ansicht.farbe ? `?farbe=${ansicht.farbe.slice(1)}` : ""}`;
  });
  const wege = $derived.by(() => {
    if (!gezeigt) return [];
    const z = werkstatt.satz?.zeichen.find((x) => x.quelle === kennung(gezeigt!.symbol));
    return [{ titel: "SVG", code: gezeigt.symbol.svg }, { titel: "Bild", code: `<img src="${adresse}" width="24" height="24" alt="">` },
      { titel: "CSS", code: `background: url("${adresse}") center / contain no-repeat;` },
      ...(z ? [{ titel: "Font", code: `<link rel="stylesheet" href="${location.origin}${werkstatt.satz!.css}">\n${z.einbindung}` }] : [])];
  });
</script>

<div class="leib" style:--links={breite("filter")} style:--rechts={breite("symbol")}>
  <aside class={["links", { offen: filterOffen }]}>
    <button class="kn nur-schmal" onclick={() => (filterOffen = false)}><i class="fa-solid fa-xmark"></i>Schließen</button>
    <div class="nur-telefon werkzeuge">{@render werkzeuge()}</div>
    {#if gefiltert}<button class="li" onclick={() => setzen({ satz: null, gruppe: null, lizenz: null, stil: null })}><span>Alle Filter lösen</span><em>{gefiltert}</em></button>{/if}
    <h3>Stil</h3>
    <ul>{#each STILE as [wert, titel] (wert)}<li><button class={["li", { an: anfrage.stil.includes(wert) }]} onclick={() => setzen(umschalten("stil", wert))}><span>{titel}</span></button></li>{/each}</ul>
    <h3>Bereich</h3>
    <ul>{#each Object.entries(stamm.setliste.gruppen) as [wert, titel] (wert)}<li><button class={["li", { an: anfrage.gruppe.includes(wert) }]} onclick={() => setzen(umschalten("gruppe", wert))}><span>{titel}</span></button></li>{/each}</ul>
    <h3>Sets</h3>
    {#if stamm.setliste.sets.length}<label class="feld" style="background: var(--f-code)"><input name="set" placeholder="Set suchen" bind:value={satzfilter} /></label>{/if}
    <ul>{#each sets as s (s.kennung)}<li class="lizeile"><button class={["li", { an: s.gewaehlt }]} title="{s.name}, {lizenzName(s.lizenz)}" onclick={() => setzen(umschalten("satz", s.kennung))}><span>{s.name}</span><em>{zahl(s.treffer)}</em></button><button class="auge" title="{s.name} ausschalten" aria-label="{s.name} ausschalten" onclick={() => schalten(s.kennung, false)}><i class="fa-solid fa-eye-slash"></i></button></li>{/each}</ul>
    {#if ausgeschaltet.length}
      <h3>Ausgeschaltet</h3>
      <ul>{#each ausgeschaltet as s (s.kennung)}<li><button class="li" title="{s.name} einschalten" onclick={() => schalten(s.kennung, true)}><span>{s.name}</span><i class="fa-solid fa-eye"></i></button></li>{/each}</ul>
    {/if}
    {#if lizenzen.length}
      <h3>Lizenz</h3>
      <ul>{#each lizenzen as l (l)}<li><button class={["li", { an: anfrage.lizenz.includes(l) }]} onclick={() => setzen(umschalten("lizenz", l))}><span>{lizenzName(l)}</span></button></li>{/each}</ul>
    {/if}
  </aside>
  <Anfasser name="filter" seite="links" />

  {#if filterOffen}<button class="schleier" aria-label="Filter schließen" onclick={() => (filterOffen = false)}></button>{/if}
  <main>
    <div class="wz">
      <b class="nur-telefon">{treffermenge(symbole.antwort, "Symbol", "Symbole")}</b>
      <button class="kn nur-schmal" onclick={() => (filterOffen = true)}><i class="fa-solid fa-sliders"></i>{anfrage.satz.length === 1 ? "1 Set" : anfrage.satz.length ? `${anfrage.satz.length} Sets` : "Filter"}</button>
      <div class="breitzeile">{@render werkzeuge()}</div>
    </div>
    <div class="rollen" bind:this={rollfeld} onscroll={(e) => (symbole.oben = e.currentTarget.scrollTop)}>
      {#if ki && semantik.an}<Deutung deutet={symbole.deutet} begriffe={symbole.antwort?.begriffe ?? []} hinweis={symbole.antwort?.hinweis ?? ""} onwahl={(b) => setzen({ q: b, ki: null, wahl: null })} />{/if}
      <div class={["raster", { dicht: ansicht.dicht }]} style:--bild="{ansicht.symbolgroesse}px" data-theme={ansicht.hintergrund || null}>
        {#each symbole.treffer as s, i (kennung(s))}
          {#if i && i === symbole.antwort?.woertlich}<h3 class="aehnlich">Ähnliche Bedeutung</h3>{/if}
          {const k = $derived(kennung(s))}
          <figure class={{ an: drin.has(k), gezeigt: k === wahl }}>
            <button title="{s.name}, {satzVon(s.satz)?.name ?? s.satz}" onclick={() => setzen({ wahl: k })}><Bild svg={s.svg} {farbe} linie={ansicht.linie} alt={s.name} /><span class="name">{s.name}</span></button>
            <span class="schnell"><button class="kopieren" title="SVG kopieren" aria-label="SVG kopieren" onclick={() => kopiert(s.svg, "SVG")}><i class="fa-solid fa-copy"></i></button>
              <button title={drin.has(k) ? "Aus der Icon-Font nehmen" : "In die Icon-Font"} aria-label={drin.has(k) ? "Aus der Icon-Font nehmen" : "In die Icon-Font"} onclick={() => versuchen(() => aufnehmen(k))}><i class="fa-solid {drin.has(k) ? 'fa-check' : 'fa-plus'}"></i></button></span>
          </figure>
        {/each}
      </div>
      {#if symbole.antwort?.gesamt === 0 && !symbole.deutet}
        <div class="nichts"><i class="fa-solid fa-icons"></i>{#if stamm.setliste.sets.length}<p>Kein Symbol passt dazu.</p>{:else}<p>Noch kein Symbolpaket geladen.</p><a class="kn" href="/einstellungen">Symbolpaket holen</a>{/if}</div>
      {:else}<Nachladen geladen={symbole.treffer.length} gesamt={symbole.antwort?.gesamt ?? null} laedt={symbole.laedt || (symbole.deutet && !symbole.treffer.length)} fehler={symbole.fehler} onmehr={symbole.mehr} einheit="Symbole" />{/if}
    </div>
    <div class="stand"><span>{treffermenge(symbole.antwort, "Symbol", "Symbole")}</span><span>{menge(sets.length, "Set", "Sets")}</span>{#if symbole.antwort?.auch.length}<span>auch: {symbole.antwort.auch.join(", ")}</span>{/if}</div>
  </main>
  <Anfasser name="symbol" seite="rechts" />

  <aside class={["insp rechts", { offen: !!gezeigt }]}>
    {#if gezeigt}
      {const k = $derived(kennung(gezeigt.symbol))}
      <div class="tz" style="grid-template-columns: minmax(0, 1fr) auto"><h2 class="oben">{gezeigt.symbol.name}</h2><button class="kn nur" title="Schließen" aria-label="Schließen" onclick={() => setzen({ wahl: null })}><i class="fa-solid fa-xmark"></i></button></div>
      <span class="unter">{gezeigt.satz.name}{gezeigt.satz.urheber ? `, ${gezeigt.satz.urheber}` : ""}</span>
      <h3>Vorschau</h3>
      <div class="gros">{#each [16, 24, 32, 48] as g (g)}<span><Bild svg={gezeigt.symbol.svg} farbe={ansicht.farbe} linie={ansicht.linie} groesse={g} /><em>{g}</em></span>{/each}</div>
      <Einbinden {wege} />
      <Lizenzangabe lizenz={gezeigt.lizenz} text={gezeigt.lizenz.text ? `/lizenztext/${gezeigt.lizenz.id}` : ""} />
      <span class="vor-haupt"></span>
      <button class="haupt" onclick={() => versuchen(() => aufnehmen(k))}><i class="fa-solid {drin.has(k) ? 'fa-minus' : 'fa-plus'}"></i>{drin.has(k) ? "Aus der Icon-Font nehmen" : "In die Icon-Font"}</button>
    {:else}
      <div class="tz" style="grid-template-columns: minmax(0, 1fr) auto"><h2 class="oben">{werkstatt.satz?.name ?? "Icon-Font"}</h2><Satzwahl /></div>
      <span class="unter">{werkstatt.satz ? `Icon-Font, ${menge(werkstatt.satz.zeichen.length, "Symbol", "Symbole")}` : "Symbole mit Plus sammeln"}</span>
      {#if werkstatt.satz}
        <Satzraster satz={werkstatt.satz} onwahl={(id) => goto(`/werkstatt?zeichen=${id}`)} />
        <Lizenzlage satz={werkstatt.satz} />
      {/if}
      <span class="vor-haupt"></span>
      <button class="haupt" disabled={!werkstatt.satz?.zeichen.length} onclick={() => versuchen(() => herunterladen(`/schriftsaetze/${werkstatt.satz!.id}/paket`))}><i class="fa-solid fa-hammer"></i>Icon-Font bauen</button>
    {/if}
  </aside>
</div>

{#snippet werkzeuge()}
      <Regler titel="Größe" von={16} bis={96} wert={ansicht.symbolgroesse} onwert={(w) => (ansicht.symbolgroesse = w)} />
      <Regler titel="Linie" von={0.5} bis={4} schritt={0.1} stellen={1} wert={ansicht.linie} onwert={(w) => (ansicht.linie = w)} />
      <Farbwahl wert={ansicht.farbe} feste={[{ wert: "", titel: "Textfarbe" }]} onwahl={(f) => (ansicht.farbe = f)} />
      <span class="grp">
        <button class={{ an: !!ansicht.hintergrund }} title="Hintergrund {HINTERGRUND[ansicht.hintergrund].name}, weiter zu {HINTERGRUND[HINTERGRUND[ansicht.hintergrund].weiter].name}" aria-label="Hintergrund wechseln" onclick={() => (ansicht.hintergrund = HINTERGRUND[ansicht.hintergrund].weiter)}><i class="fa-solid fa-circle-half-stroke"></i></button>
        <button class={{ an: ansicht.dicht }} title="Dicht" aria-label="Dicht" aria-pressed={ansicht.dicht} onclick={() => (ansicht.dicht = !ansicht.dicht)}><i class="fa-solid fa-table-cells"></i></button>
      </span>
{/snippet}
