<script lang="ts">
  // Katalog: links Filter, in der Mitte Probezeilen, rechts die gewählte Schrift.
  import { goto } from "$app/navigation";
  import { page } from "$app/state";
  import { Auswahl, beiAuftrag, hole, Nachladen } from "appkern-oberflaeche";
  import { onMount, tick } from "svelte";
  import { ansicht, PROBETEXTE } from "$lib/ansicht.svelte";
  import { kopiert, versuchen } from "$lib/aktionen";
  import { groesse, menge, schnitte, zahl } from "$lib/format";
  import { ausblenden, gruppenLaden, lizenzenLaden, lizenzName, schrift, schriften, stamm, stilbegriffe } from "$lib/listen.svelte";
  import { setzen, umschalten } from "$lib/ort";
  import Menue from "$lib/teile/Menue.svelte";
  import Probe from "$lib/teile/Probe.svelte";
  import Regler from "$lib/teile/Regler.svelte";
  import type { Bestand, Schrift, Sprache, Treffer } from "$lib/typen";

  const p = $derived(page.url.searchParams);
  const SORTIERUNG = [["passend", "Passend"], ["beliebt", "Beliebtheit"], ["verbreitet", "Verbreitung"], ["name", "Name"], ["neu", "Datum"], ["groesse", "Größe"]];
  const anfrage = $derived({
    q: p.get("q") ?? "", kategorie: p.getAll("kategorie"), sprache: p.getAll("sprache"), lizenz: p.getAll("lizenz"),
    variabel: p.get("variabel") ?? "", ausgeblendet: p.get("ausgeblendet") ?? "", sortierung: p.get("sortierung") ?? "", umgekehrt: p.get("umgekehrt") ?? "",
  });
  $effect(() => { void schriften.suchen($state.snapshot(anfrage)); });

  let bestand = $state<Bestand | null>(null);
  let sprachen = $state<Sprache[]>([]);
  const laden = (frisch: boolean) => versuchen(async () => {
    [bestand, sprachen] = await Promise.all([hole<Bestand>("/bestand"), hole<Sprache[]>("/sprachen"), gruppenLaden(), lizenzenLaden()]);
    if (frisch) await schriften.suchen($state.snapshot(anfrage), true);
  });
  let rollfeld = $state<HTMLElement>();
  onMount(() => {
    void laden(false);
    if (rollfeld) rollfeld.scrollTop = schriften.oben;
    return beiAuftrag((a) => { if (["einlesen", "nutzung"].includes(a.art) && a.zustand === "fertig") void laden(true); });
  });
  // eine neue Suche beginnt oben
  $effect(() => { if (schriften.antwort && schriften.oben === 0 && rollfeld) rollfeld.scrollTop = 0; });

  const wahl = $derived(p.get("wahl") ?? schriften.treffer[0]?.kennung ?? "");
  let gezeigt = $state<Schrift | null>(null);
  $effect(() => {
    if (!wahl) { gezeigt = null; return; }
    let gilt = true;
    schrift(wahl).then((s) => { if (gilt) gezeigt = s; }, () => { if (gilt) gezeigt = null; });
    return () => { gilt = false; };
  });
  const probe = $derived(gezeigt && { kennung: gezeigt.familie.kennung, variabel: gezeigt.familie.achsen.length > 0, kursiv: false });
  const adresse = $derived(gezeigt ? location.origin + gezeigt.adressen.css : "");

  let filterOffen = $state(false);
  function waehlen(t: Treffer) {
    if (matchMedia("(max-width: 699px)").matches) void goto(`/schriften/${t.kennung}`);
    else void setzen({ wahl: t.kennung });
  }
  async function schalten(s: Schrift) {
    if (await versuchen(() => ausblenden(s.familie.kennung, !s.ausgeblendet))) {
      gezeigt = await schrift(s.familie.kennung);
      await laden(true);                     // auch die Zahlen an den Filtern und der Ausgeblendeten
    }
  }
  async function springen(buchstabe: string) {
    const stelle = schriften.antwort?.sprung[buchstabe];
    if (stelle === undefined) return;
    await schriften.bis(stelle);
    await tick();
    rollfeld?.querySelector(`[data-stelle="${stelle}"]`)?.scrollIntoView({ block: "start" });
  }
  // Kategorien ohne Treffer weichen, gewählte bleiben
  const sichtbar = $derived(stamm.gruppen.map((g) => ({ ...g, kategorien: g.kategorien
    .map((k) => ({ ...k, treffer: schriften.antwort?.je_kategorie[k.id] ?? 0, an: anfrage.kategorie.includes(k.id) }))
    .filter((k) => k.treffer || k.an) })).filter((g) => g.kategorien.length));
  const gefiltert = $derived(anfrage.kategorie.length + anfrage.sprache.length + anfrage.lizenz.length + (anfrage.variabel ? 1 : 0));
  const buchstaben = ["#", ..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"];
</script>

<div class="leib">
  <aside class={["links", { offen: filterOffen }]}>
    <button class="kn nur-schmal" onclick={() => (filterOffen = false)}><i class="fa-solid fa-xmark"></i>Schließen</button>
    <div class="nur-telefon werkzeuge">{@render werkzeuge()}</div>
    {#if gefiltert}<button class="li" onclick={() => setzen({ kategorie: null, sprache: null, lizenz: null, variabel: null })}><span>Alle Filter lösen</span><em>{gefiltert}</em></button>{/if}
    {#each sichtbar as g (g.id)}
      <h3>{g.de}</h3>
      <ul>{#each g.kategorien as k (k.id)}<li><button class={["li", { an: k.an }]} title={k.de} aria-pressed={k.an} onclick={() => setzen(umschalten("kategorie", k.id))}><span>{k.de}</span><em>{zahl(k.treffer)}</em></button></li>{/each}</ul>
    {/each}
    <h3>Sprache</h3>
    <Auswahl titel="Sprache" wert={anfrage.sprache[0] ?? ""} onwahl={(w: string) => setzen({ sprache: w })}
      optionen={[{ wert: "", titel: "Alle" }, ...sprachen.slice(0, 150).map((s) => ({ wert: s.kennung, titel: s.name_de, hinweis: ` ${zahl(s.anzahl)}` }))]} />
    <h3>Lizenz</h3>
    <ul>{#each ["ofl", "apache", "ufl", "cc-by-sa"].filter((l) => stamm.lizenzen.some((x) => x.id === l)) as l (l)}<li><button class={["li", { an: anfrage.lizenz.includes(l) }]} aria-pressed={anfrage.lizenz.includes(l)} onclick={() => setzen(umschalten("lizenz", l))}><span>{lizenzName(l)}</span></button></li>{/each}</ul>
    <h3>Technik</h3>
    <button class={["li", { an: anfrage.variabel === "true" }]} onclick={() => setzen({ variabel: anfrage.variabel ? null : "true" })}><span>Variabel</span></button>
  </aside>

  {#if filterOffen}<button class="schleier" aria-label="Filter schließen" onclick={() => (filterOffen = false)}></button>{/if}
  <main>
    <div class="wz">
      <b class="nur-telefon">{menge(schriften.antwort?.gesamt ?? 0, "Schrift", "Schriften")}</b>
      <button class="kn nur-schmal" onclick={() => (filterOffen = true)}><i class="fa-solid fa-sliders"></i>Filter</button>
      <div class="breitzeile">{@render werkzeuge()}</div>
    </div>
    <div style="flex: 1; min-height: 0; display: flex">
      <div class="rollen" bind:this={rollfeld} onscroll={(e) => (schriften.oben = e.currentTarget.scrollTop)}>
        {#each schriften.treffer as t, i (t.kennung)}
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
          <article class={{ an: t.kennung === wahl, weg: t.ausgeblendet && anfrage.ausgeblendet !== "nur" }} data-stelle={i} onclick={(e) => { if (!(e.target as HTMLElement).closest("a")) waehlen(t); }}>
            <div class="l"><a href="/schriften/{t.kennung}">{t.name}</a>
              <span class="ks">{#each stilbegriffe(t.kategorien, 5) as k (k)}<span>{k}</span>{/each}</span><span>{schnitte(t)}</span></div>
            <Probe schrift={t} text={ansicht.probetext || t.name} groesse={ansicht.schriftgroesse} staerke={ansicht.staerke} kursiv={ansicht.kursiv} unterstrichen={ansicht.unterstrichen} />
          </article>
        {/each}
        {#if schriften.antwort?.gesamt === 0}
          <div class="nichts"><i class="fa-solid fa-font"></i>
            {#if bestand && !bestand.familien}<p>Noch keine Schriften eingelesen.</p><a class="kn" href="/einstellungen?gruppe=Sammlung">Sammlung einrichten</a>
            {:else}<p>Keine Schrift passt dazu.</p>{#each schriften.antwort.vorschlaege as v (v)}<button class="kn" onclick={() => setzen({ q: v })}>{v}</button>{/each}{/if}</div>
        {:else}<Nachladen geladen={schriften.treffer.length} gesamt={schriften.antwort?.gesamt ?? null} laedt={schriften.laedt} fehler={schriften.fehler} onmehr={schriften.mehr} einheit="Schriften" />{/if}
      </div>
      {#if anfrage.sortierung === "name"}
        <div class="sprung">{#each anfrage.umgekehrt ? buchstaben.toReversed() : buchstaben as b (b)}<button disabled={schriften.antwort?.sprung[b] === undefined} onclick={() => springen(b)}>{b}</button>{/each}</div>
      {/if}
    </div>
    <div class="stand"><span>{menge(schriften.antwort?.gesamt ?? 0, "Schrift", "Schriften")}</span>
      {#if bestand}<span>{zahl(bestand.dateien)} Dateien</span><span>{groesse(bestand.groesse)}</span>{#if bestand.ausgeblendet}<span>{zahl(bestand.ausgeblendet)} ausgeblendet</span>{/if}{/if}</div>
  </main>

  <aside class="insp rechts">
    {#if gezeigt && probe}
      {const f = $derived(gezeigt.familie)}
      <div class="aa"><Probe schrift={probe} text="Aa" groesse={90} /></div>
      <h2>{f.name}</h2><span class="unter">{f.gestalter}</span>
      <span class="ks">{#each stilbegriffe(gezeigt.einordnung, 5) as k (k)}<span>{k}</span>{/each}</span>
      <div class="tk">
        <button title="CSS-Adresse kopieren" aria-label="CSS-Adresse kopieren" onclick={() => kopiert(adresse, "CSS-Adresse")}><i class="fa-solid fa-code"></i></button>
        <button title="Name kopieren" aria-label="Name kopieren" onclick={() => kopiert(f.name, "Name")}><i class="fa-solid fa-copy"></i></button>
        <a title="Datei herunterladen" aria-label="Datei herunterladen" href={gezeigt.adressen.dateien[f.schnitte[0].datei]} download><i class="fa-solid fa-download"></i></a>
        <button class={{ an: gezeigt.ausgeblendet }} title={gezeigt.ausgeblendet ? "Einblenden" : "Ausblenden"} aria-label={gezeigt.ausgeblendet ? "Einblenden" : "Ausblenden"} onclick={() => schalten(gezeigt!)}><i class="fa-solid {gezeigt.ausgeblendet ? 'fa-eye' : 'fa-eye-slash'}"></i></button>
      </div>
      <h3>Zeichen</h3>
      <div class="gl">{#each "ABCabcäöüß0123&?!€§" as z (z)}<span><Probe schrift={probe} text={z} groesse={20} /></span>{/each}</div>
      <h3>Lizenz</h3><ul><li class="li"><span>{gezeigt.lizenz.name}</span></li></ul>
      <h3>Einbinden</h3><code class="vor-haupt">{adresse}</code>
      <a class="haupt" href="/schriften/{f.kennung}"><i class="fa-solid fa-font"></i>Schrift öffnen</a>
    {/if}
  </aside>
</div>

{#snippet werkzeuge()}
      <span class="feld"><input name="probetext" aria-label="Probetext" placeholder="Probetext" maxlength="200" bind:value={ansicht.probetext} />
        <Menue symbol="fa-chevron-down" titel="Probetexte">{#each PROBETEXTE as [text, titel] (text)}<button class={["li", { an: text === ansicht.probetext }]} title={text} onclick={() => (ansicht.probetext = text)}><span>{titel}</span></button>{/each}</Menue></span>
      <Regler titel="Größe" von={12} bis={72} wert={ansicht.schriftgroesse} onwert={(w) => (ansicht.schriftgroesse = w)} />
      <Regler titel="Stärke" von={100} bis={900} schritt={10} wert={ansicht.staerke} onwert={(w) => (ansicht.staerke = w)} />
      <span class="grp">
        <button class={{ an: ansicht.kursiv }} title="Kursiv" aria-label="Kursiv" aria-pressed={ansicht.kursiv} onclick={() => (ansicht.kursiv = !ansicht.kursiv)}><i class="fa-solid fa-italic"></i></button>
        <button class={{ an: ansicht.unterstrichen }} title="Unterstrichen" aria-label="Unterstrichen" aria-pressed={ansicht.unterstrichen} onclick={() => (ansicht.unterstrichen = !ansicht.unterstrichen)}><i class="fa-solid fa-underline"></i></button>
        <Menue symbol="fa-arrow-down-wide-short" titel="Sortieren" an={!!anfrage.sortierung || !!anfrage.umgekehrt}>
          {#each SORTIERUNG as [wert, titel] (wert)}<button class={["li", { an: (anfrage.sortierung || "passend") === wert }]} onclick={() => setzen({ sortierung: wert === "passend" ? null : wert })}><span>{titel}</span></button>{/each}
          <hr /><button class={["li", { an: !!anfrage.umgekehrt }]} onclick={() => setzen({ umgekehrt: anfrage.umgekehrt ? null : "true" })}><span>Umgekehrt</span></button>
        </Menue>
        <button class={{ an: anfrage.ausgeblendet === "nur" }} title={anfrage.ausgeblendet === "nur" ? "Zurück zum Katalog" : `Ausgeblendete zeigen (${bestand?.ausgeblendet ?? 0})`} aria-label="Ausgeblendete zeigen"
          disabled={!bestand?.ausgeblendet && anfrage.ausgeblendet !== "nur" && !gezeigt?.ausgeblendet} onclick={() => setzen({ ausgeblendet: anfrage.ausgeblendet ? null : "nur", wahl: null })}><i class="fa-solid fa-eye-slash"></i></button>
      </span>
{/snippet}
