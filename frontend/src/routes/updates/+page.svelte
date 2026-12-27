<script lang="ts">
  // Updates: links, was es Neues gibt, in der Mitte bisher und neu im Vergleich, rechts die Folgen und die Entscheidung.
  import { page } from "$app/state";
  import { Auswahl, HaltenTaste, hole, wann } from "appkern-oberflaeche";
  import { versuchen } from "$lib/aktionen";
  import { ansicht, breite } from "$lib/ansicht.svelte";
  import { menge } from "$lib/format";
  import { lizenzenLaden, lizenzName } from "$lib/listen.svelte";
  import { setzen } from "$lib/ort";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Regler from "$lib/teile/Regler.svelte";
  import Vergleich, { type Fassung } from "$lib/teile/Vergleich.svelte";
  import type { Neuerung, Neuerungsblick } from "$lib/typen";
  import { updates, updatesLaden } from "$lib/updates.svelte";

  void versuchen(lizenzenLaden);
  const SYMBOLE = "symbole";
  const FASSUNGEN: [Fassung, string][] = [["alt", "Bisher"], ["beide", "Beide"], ["neu", "Neu"]];
  const stand = $derived(updates.stand);
  const familien = $derived(stand?.familien ?? []);
  const gruppen = $derived([
    { titel: "Von dir benutzt", liste: familien.filter((f) => f.benutzt.length) },
    { titel: "Entfällt", liste: familien.filter((f) => !f.benutzt.length && f.art === "entfaellt") },
    { titel: "Geändert", liste: familien.filter((f) => !f.benutzt.length && f.art === "geaendert") },
    { titel: "Neu", liste: familien.filter((f) => !f.benutzt.length && f.art === "neu") }].filter((g) => g.liste.length));
  const wunsch = $derived(page.url.searchParams.get("wahl"));
  const gewaehlt = $derived(familien.find((f) => f.kennung === wunsch) ?? gruppen[0]?.liste[0]);
  const symbole = $derived(!!stand?.symbole_neu && (wunsch === SYMBOLE || !gewaehlt));
  const nachsehen = $derived(!!updates.laeuft.updates_nachsehen);
  const uebernimmt = $derived(updates.laeuft.update ?? "");

  let blick = $state<Neuerungsblick | null>(null);
  let fehler = $state("");
  let schnitt = $state(0);
  let gezogen = $state<number | null>(null);         // von Hand eingestellte Stärke
  let fassung = $state<Fassung>("beide");
  let arbeitet = $state(false);
  $effect(() => {
    const [kennung, _] = [symbole ? "" : gewaehlt?.kennung, updates.runde];
    if (!kennung) { blick = null; return; }
    let gilt = true;
    hole<Neuerungsblick>(`/updates/${kennung}`).then((b) => {
      if (!gilt) return;
      if (blick?.neuerung.kennung !== kennung) { schnitt = vorneweg(b); gezogen = null; }
      blick = b; fehler = "";
    }, (f) => { if (gilt) { blick = null; fehler = f instanceof Error ? f.message : String(f); } });
    return () => { gilt = false; };
  });
  /** Der aufrechte Schnitt, der 400 am nächsten kommt */
  const vorneweg = (b: Neuerungsblick) => b.schnitte.reduce((best, s, i) => {
    const wert = (x: typeof s) => Math.abs(x.staerke - 400) + (x.kursiv ? 1000 : 0);
    return wert(s) < wert(b.schnitte[best]) ? i : best;
  }, 0);
  const gezeigt = $derived(blick && blick.neuerung.kennung === gewaehlt?.kennung ? blick : null);
  const s = $derived(gezeigt?.schnitte[schnitt]);
  const staerke = $derived(gezogen ?? s?.unterschied.staerke ?? s?.staerke ?? 400);
  const vergleichbar = $derived(!!gewaehlt?.schriftdateien && !!s && !s.neu);

  const NUTZER = { favorit: ["Favorit", "Favoriten"], thema: ["Thema", "Themen"], mischung: ["Mischung", "Mischungen"] } as const;
  function rand(f: Neuerung): string {
    if (f.festgehalten) return "bleibt";
    if (f.benutzt.length) {
      const art = f.benutzt.find((b) => b.art !== "favorit")?.art ?? "favorit", n = f.benutzt.filter((b) => b.art === art).length;
      return n > 1 ? `${n} ${NUTZER[art][1]}` : NUTZER[art][0];
    }
    if (f.art === "geaendert") return f.schriftdateien ? "Schrift" : "Text";
    return f.variabel ? "variabel" : menge(f.schnitte, "Schnitt", "Schnitte");
  }
  const zeilen = $derived.by((): [string, string][] => {
    if (!gezeigt || !s || !gewaehlt?.schriftdateien) return [];
    const u = s.unterschied, lizenz = gezeigt.lizenz_alt === gezeigt.lizenz_neu ? "gleich" : `${lizenzName(gezeigt.lizenz_alt)} wird ${lizenzName(gezeigt.lizenz_neu)}`;
    if (gewaehlt.art === "neu") return [["Schnitte", gewaehlt.variabel ? "variabel" : String(gewaehlt.schnitte)], ["Lizenz", lizenzName(gezeigt.lizenz_neu)]];
    const zeichen = [u.neu.length && `${u.neu.length} neu`, u.weg.length && `${u.weg.length} ${u.weg.length === 1 ? "entfällt" : "entfallen"}`].filter(Boolean).join(", ") || "gleich";
    return [["Buchstaben", u.anders.length ? `${u.anders.length} anders gezeichnet` : "gleich"], ["Laufweite", u.breite.length ? `bei ${menge(u.breite.length, "Zeichen", "Zeichen")} anders` : "gleich"],
      ["Zeichen", zeichen], ["Lizenz", lizenz], ...(gezeigt.entfallen.length ? [["Entfällt", gezeigt.entfallen.join(", ")] as [string, string]] : [])];
  });
  const unterzeile = $derived.by(() => {
    const u = s?.unterschied;
    if (gewaehlt?.art === "neu") return gezeigt?.gestalter ? `Neu, von ${gezeigt.gestalter}` : "Neu";
    if (gewaehlt?.art === "entfaellt") return "Nicht mehr in der Sammlung";
    if (!u?.version_neu) return "Beschreibung oder Angaben geändert";
    return u.version_alt === u.version_neu ? `Version ${u.version_neu}` : `Version ${u.version_alt} wird ${u.version_neu}`;
  });
  const offene = $derived(familien.filter((f) => !f.uebernommen));
  const summe = $derived(([["geaendert", "geändert"], ["neu", "neu"], ["entfaellt", "entfällt"]] as const)
    .map(([art, wort]) => [offene.filter((f) => f.art === art).length, wort] as const).filter(([n]) => n)
    .map(([n, wort], i) => `${i ? n : menge(n, "Schrift", "Schriften")} ${wort === "entfällt" && n > 1 ? "entfallen" : wort}`).join(", "));
  const verlust = $derived(offene.filter((f) => f.art === "entfaellt" && f.benutzt.length && !f.festgehalten).map((f) => f.name));

  async function behalten(ja: boolean) {
    if (!gewaehlt || ja === gewaehlt.festgehalten) return;
    arbeitet = true;
    await versuchen(async () => { await hole(`/updates/${gewaehlt.kennung}/festgehalten`, { method: ja ? "PUT" : "DELETE" }); await updatesLaden(); });
    arbeitet = false;
  }
  const beginnen = async (weg: string) => { arbeitet = true; await versuchen(() => hole(weg, { method: "POST" })); arbeitet = false; };
  const ziel = (b: Neuerung["benutzt"][number]) => (b.art === "thema" ? `/themen?thema=${b.id}` : b.art === "mischung" ? "/werkstatt/schrift" : "/schriften?meine=favorit");
</script>

{#snippet nachsehtaste()}
  <button class="kn nachsehen" disabled={nachsehen || !!uebernimmt || arbeitet} onclick={() => beginnen("/updates/nachsehen")}><i class={["fa-solid fa-rotate", { "fa-spin": nachsehen }]}></i>{nachsehen ? "Sieht nach" : "Jetzt nachsehen"}</button>
{/snippet}

{#if !stand}
  <main class="leer"></main>
{:else if !gewaehlt && !symbole}
  <main class="leer"><div class="nichts"><i class="fa-solid {stand.meldung ? 'fa-triangle-exclamation' : uebernimmt ? 'fa-spinner fa-spin' : stand.nachgesehen ? 'fa-circle-check' : 'fa-rotate'}"></i>
    <p>{stand.meldung || uebernimmt || (stand.nachgesehen ? "Alles ist aktuell." : "Fontify hat noch nicht nach Updates gesehen.")}</p>
    {#if stand.nachgesehen}<span class="unter">Nachgesehen {wann(stand.nachgesehen)}</span>{/if}{@render nachsehtaste()}</div></main>
{:else}
  <div class="leib themen updates" style:--links={breite("updates")} style:--rechts={breite("neuerung")}>
    <aside class="links">
      {#each gruppen as g (g.titel)}<h3>{g.titel}</h3>
        <ul>{#each g.liste as f (f.kennung)}{const an = $derived(!symbole && f.kennung === gewaehlt?.kennung)}<li><button class={["li", { an }]} aria-pressed={an} onclick={() => setzen({ wahl: f.kennung })}><span>{f.name}</span><em>{rand(f)}</em></button></li>{/each}</ul>{/each}
      {#if stand.symbole_neu}<h3>Symbole</h3><ul><li><button class={["li", { an: symbole }]} aria-pressed={symbole} onclick={() => setzen({ wahl: SYMBOLE })}><span>Symbolpaket</span><em>{stand.symbole_neu}</em></button></li></ul>{/if}
      <p class="unter gesehen">Nachgesehen {wann(stand.nachgesehen)}</p>
      {#if stand.meldung}<div class="hinweis"><i class="fa-solid fa-triangle-exclamation"></i><span>{stand.meldung}</span></div>{/if}
      {@render nachsehtaste()}
    </aside>
    <Anfasser name="updates" seite="links" />
    <main>
      {#if symbole}
        <div class="nichts"><i class="fa-solid fa-icons"></i><p>Version {stand.symbole_hier} wird {stand.symbole_neu}</p><span class="unter">Deine Icon-Fonts behalten ihre Symbole.</span></div>
      {:else if gewaehlt}
        {#if gezeigt && gewaehlt.schriftdateien && (vergleichbar || gewaehlt.variabel || gezeigt.schnitte.length > 1)}
          <div class="wz">
            {#if vergleichbar}<div class="seg fassungen">{#each FASSUNGEN as [wert, titel] (wert)}<button class={{ an: fassung === wert }} aria-pressed={fassung === wert} onclick={() => (fassung = wert)}>{titel}</button>{/each}</div>{/if}
            {#if gewaehlt.variabel}<Regler titel="Stärke" von={100} bis={900} schritt={10} wert={staerke} onwert={(w) => (gezogen = w)} />{/if}
            {#if gezeigt.schnitte.length > 1}<div class="schnittwahl"><Auswahl titel="Schnitt" wert={String(schnitt)} onwahl={(w: string) => { schnitt = Number(w); gezogen = null; }} optionen={gezeigt.schnitte.map((x, i) => ({ wert: String(i), titel: gewaehlt.variabel ? (x.kursiv ? "Kursiv" : "Aufrecht") : `${x.staerke}${x.kursiv ? " kursiv" : ""}` }))} /></div>{/if}
            {#if vergleichbar}<span class={["unter legende", { aus: fassung !== "beide" }]}><i class="alt"></i>nur bisher<i class="neu"></i>nur neu</span>{/if}
          </div>{/if}
        {#if fehler}<div class="nichts"><i class="fa-solid fa-triangle-exclamation"></i><p>{fehler}</p></div>
        {:else if gewaehlt.art === "entfaellt"}<div class="nichts"><i class="fa-solid fa-font"></i><p>{gewaehlt.name} gibt es in der Sammlung nicht mehr.</p><span class="unter">{gewaehlt.uebernommen ? "Du hast sie behalten, deine Seiten bekommen sie weiter." : 'Mit "Behalten" bleibt sie dir erhalten. Sonst verschwindet sie aus dem Katalog, und eingebundene Seiten zeigen ihre Ersatzschrift.'}</span></div>
        {:else if !gewaehlt.schriftdateien}<div class="nichts"><i class="fa-solid fa-align-left"></i><p>Nur Beschreibung oder Angaben sind neu. Die Schrift selbst bleibt gleich.</p></div>
        {:else if gezeigt && s}{#key gezeigt}{#key schnitt}<Vergleich blick={gezeigt} schnitt={s} {staerke} {fassung} />{/key}{/key}
        {:else}<div class="nichts" role="status" aria-label="Vergleich wird geladen"><i class="fa-solid fa-spinner fa-spin"></i></div>{/if}
      {/if}
    </main>
    <Anfasser name="neuerung" seite="rechts" />
    <aside class="insp rechts">
      {#if symbole}
        <h2 class="oben">Symbolpaket</h2><span class="unter">Alle Symbolsets in ihrer neuesten Fassung</span>
        <button class="haupt" disabled={!!updates.laeuft.symbolpaket || arbeitet} onclick={() => beginnen("/symbolpaket")}><i class={["fa-solid", updates.laeuft.symbolpaket ? "fa-spinner fa-spin" : "fa-download"]}></i>{updates.laeuft.symbolpaket ? "Wird geholt" : "Symbolpaket holen"}</button>
      {:else if gewaehlt}
        <h2 class="oben">{gewaehlt.name}</h2><span class="unter">{gezeigt || gewaehlt.art !== "geaendert" ? unterzeile : "\u00a0"}</span>
        {#if zeilen.length}<h3>{gewaehlt.art === "neu" ? "Angaben" : "Was sich ändert"}</h3><dl>{#each zeilen as [titel, wert] (titel)}<dt>{titel}</dt><dd>{wert}</dd>{/each}</dl>{/if}
        {#if gewaehlt.benutzt.length}<h3>Benutzt in</h3>{#each gewaehlt.benutzt as b (b.art + b.id)}<a class="li" href={ziel(b)} onclick={() => { if (b.art === "mischung") ansicht.mischung = b.id; }}><span>{b.name || "Favoriten"}</span>{#if b.name}<em>{NUTZER[b.art][0]}</em>{/if}</a>{/each}{/if}
        {#if gewaehlt.uebernommen && gewaehlt.art === "entfaellt"}
          <span class="weg-damit"><HaltenTaste klasse="kn" titel="{gewaehlt.name} entfernen: eine Sekunde halten. Fontify hat die letzte Kopie; eingebundene Seiten zeigen danach ihre Ersatzschrift." onausgeloest={() => behalten(false)}><i class="fa-solid fa-trash"></i><span>Schrift entfernen</span></HaltenTaste></span>
        {:else if gewaehlt.art !== "neu"}
          <h3>{gewaehlt.uebernommen ? "Diese Schrift" : "Beim Update"}</h3>
          <div class="seg">{#each [[false, gewaehlt.art === "entfaellt" ? "Entfernen" : "Erneuern"], [true, "Behalten"]] as const as [wert, titel] (titel)}<button class={{ an: gewaehlt.festgehalten === wert }} aria-pressed={gewaehlt.festgehalten === wert} disabled={arbeitet || !!uebernimmt} onclick={() => behalten(wert)}>{titel}</button>{/each}</div>
          <span class="unter folge">{gewaehlt.uebernommen ? "Die Sammlung hat schon die neue Schrift. Erneuern gilt sofort." : "Behalten: Deine Seiten bekommen weiter die bisherige Schrift."}</span>{/if}
        {#if stand.wartet}
          <span class="unter summe">{uebernimmt || summe}</span>
          {#if verlust.length}<div class="hinweis verlust"><i class="fa-solid fa-triangle-exclamation"></i><span>Entfällt, obwohl du sie benutzt: {verlust.join(", ")}</span></div>{/if}
          <button class="haupt" disabled={!!uebernimmt || arbeitet || nachsehen} onclick={() => beginnen("/updates/uebernehmen")}><i class={["fa-solid", uebernimmt ? "fa-spinner fa-spin" : "fa-check"]}></i>{uebernimmt ? "Wird übernommen" : "Update übernehmen"}</button>{/if}
      {/if}
    </aside>
  </div>
{/if}

<style>
  .links ul + h3 { margin-top: 18px; }
  .gesehen { margin-top: 22px; }
  .links .nachsehen { width: 100%; margin-top: 8px; }
  .fassungen { width: min(270px, 100%); }
  .schnittwahl { width: calc(130 * var(--e)); }
  .legende { margin-left: auto; display: flex; gap: 8px; align-items: center; }
  .legende.aus { visibility: hidden; }
  .legende i { width: 12px; height: 12px; border-radius: 3px; }
  .legende .alt { background: var(--f-bisher); }
  .legende .neu { background: var(--f-neu); margin-left: 14px; }
  dl { margin-top: 0; }
  .folge { margin-top: 6px; }
  .summe { margin-top: auto; padding-top: 18px; }
  .insp > .haupt { margin-top: 14px; }
  .insp > .unter + .haupt:not(.summe + *) { margin-top: auto; }
  @media (max-width: 699px) { .legende { margin-left: 0; } .fassungen { width: 100%; } }
</style>
