<script lang="ts">
  // Katalog: oben die Arten, links Filter, in der Mitte Probezeilen, rechts die gewählte Schrift.
  import { goto } from "$app/navigation";
  import { page } from "$app/state";
  import { Auswahl, beiAuftrag, hole, Nachladen } from "appkern-oberflaeche";
  import { onMount, tick } from "svelte";
  import { ansicht, breite, PROBETEXTE, telefon } from "$lib/ansicht.svelte";
  import { herunterladen, kopiert, versuchen } from "$lib/aktionen";
  import { groesse, schnitte, treffermenge, zahl } from "$lib/format";
  import { ausblenden, gruppenLaden, kategorieName, lizenzenLaden, lizenzName, schrift, schriften, semantik, stamm, stilbegriffe } from "$lib/listen.svelte";
  import { setzen, umschalten } from "$lib/ort";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Deutung from "$lib/teile/Deutung.svelte";
  import Kategorien from "$lib/teile/Kategorien.svelte";
  import Menue from "$lib/teile/Menue.svelte";
  import Probe from "$lib/teile/Probe.svelte";
  import Regler from "$lib/teile/Regler.svelte";
  import Stern from "$lib/teile/Stern.svelte";
  import Themenwahl from "$lib/teile/Themenwahl.svelte";
  import type { Bestand, Schrift, Sprache, Treffer } from "$lib/typen";

  const p = $derived(page.url.searchParams);
  const SORTIERUNG = [["passend", "Passend"], ["beliebt", "Beliebtheit"], ["verbreitet", "Verbreitung"], ["name", "Name"], ["neu", "Datum"], ["groesse", "Größe"]];
  const anfrage = $derived({
    q: p.get("q") ?? "", kategorie: p.getAll("kategorie"), sprache: p.getAll("sprache"), lizenz: p.getAll("lizenz"),
    variabel: p.get("variabel") ?? "", meine: p.get("meine") ?? "", ausgeblendet: p.get("ausgeblendet") ?? "", sortierung: p.get("sortierung") ?? "", umgekehrt: p.get("umgekehrt") ?? "",
  });
  const ki = $derived(p.has("ki") && !!anfrage.q);
  $effect(() => { void schriften.suchen($state.snapshot(anfrage), ki); });

  let bestand = $state<Bestand | null>(null);
  let sprachen = $state<Sprache[]>([]);
  const laden = (frisch: boolean) => versuchen(async () => {
    [bestand, sprachen] = await Promise.all([hole<Bestand>("/bestand"), hole<Sprache[]>("/sprachen"), gruppenLaden(), lizenzenLaden()]);
    if (frisch) await schriften.suchen($state.snapshot(anfrage), ki, true);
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
    if (telefon.current) void goto(`/schriften/${t.kennung}`);
    else void setzen({ wahl: t.kennung });
  }
  const fokus = $derived(telefon.current ? "" : wahl);   // am Telefon führt ein Tippen gleich zur Schrift
  // Die gewählte Zeile wächst, die vorige schrumpft. Was angeklickt wurde, bleibt trotzdem stehen;
  // nur was unten herausragt, rückt gerade so weit hoch, dass es ganz zu sehen ist.
  let stand: { zeile: HTMLElement; oben: number } | null = null;
  $effect.pre(() => {
    const zeile = wahl && rollfeld?.querySelector<HTMLElement>(`[data-kennung="${CSS.escape(wahl)}"]`);
    stand = zeile ? { zeile, oben: zeile.querySelector(".l")!.getBoundingClientRect().top } : null;
  });
  $effect(() => {
    if (!wahl || !stand || !rollfeld) return;
    rollfeld.scrollTop += stand.zeile.querySelector(".l")!.getBoundingClientRect().top - stand.oben;
    const ueber = stand.zeile.getBoundingClientRect().bottom + 20 - rollfeld.getBoundingClientRect().bottom;
    if (ueber > 0 && stand.oben < rollfeld.getBoundingClientRect().bottom) rollfeld.scrollTop += ueber;
    stand = null;
  });
  const frisch = async () => { if (gezeigt) gezeigt = await schrift(gezeigt.familie.kennung, true); };
  async function neuEingeordnet() {
    await frisch();
    const neu = gezeigt;
    if (neu) schriften.treffer = schriften.treffer.map((t) => (t.kennung === neu.familie.kennung ? { ...t, kategorien: neu.einordnung } : t));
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
  const arten = $derived((stamm.gruppen.find((g) => g.id === "art")?.kategorien ?? []).map((k) => ({ ...k, treffer: schriften.antwort?.je_kategorie[k.id] ?? 0, an: anfrage.kategorie.includes(k.id) })));
  // Die Arten schließen sich meist aus: Ein Klick tauscht, ein zweiter löst
  const artSetzen = (id: string) => setzen({ kategorie: [...anfrage.kategorie.filter((k) => !arten.some((a) => a.id === k)), ...(id ? [id] : [])] });
  const MEINE = [["favorit", "Favoriten", "fa-star"], ["eigen", "Eigene", "fa-user"]] as const;
  const sichtbar = $derived(stamm.gruppen.filter((g) => g.id !== "art").map((g) => ({ ...g, kategorien: g.kategorien
    .map((k) => ({ ...k, treffer: schriften.antwort?.je_kategorie[k.id] ?? 0, an: anfrage.kategorie.includes(k.id) }))
    .filter((k) => k.treffer || k.an) })).filter((g) => g.kategorien.length));
  const gefiltert = $derived(anfrage.kategorie.length + anfrage.sprache.length + anfrage.lizenz.length + (anfrage.variabel ? 1 : 0) + (anfrage.meine ? 1 : 0));
  const buchstaben = ["#", ..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"];
</script>

<div class="leib" style:--links={breite("filter")} style:--rechts={breite("schrift")}>
  <aside class={["links", { offen: filterOffen }]}>
    <button class="kn nur-schmal" onclick={() => (filterOffen = false)}><i class="fa-solid fa-xmark"></i>Schließen</button>
    <div class="nur-telefon werkzeuge">{@render werkzeuge()}</div>
    {#if gefiltert}<button class="li" onclick={() => setzen({ kategorie: null, sprache: null, lizenz: null, variabel: null, meine: null })}><span>Alle Filter lösen</span><em>{gefiltert}</em></button>{/if}
    <h3>Meine</h3>
    <ul>{#each MEINE as [wert, titel, symbol] (wert)}<li><button class={["li", { an: anfrage.meine === wert }]} aria-pressed={anfrage.meine === wert} onclick={() => setzen({ meine: anfrage.meine === wert ? null : wert, wahl: null })}><i class="fa-solid {symbol}"></i><span>{titel}</span><em>{zahl(schriften.antwort?.je_meine[wert] ?? 0)}</em></button></li>{/each}</ul>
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
  <Anfasser name="filter" seite="links" />

  {#if filterOffen}<button class="schleier" aria-label="Filter schließen" onclick={() => (filterOffen = false)}></button>{/if}
  <main>
    <div class="arten"><button class={{ an: !arten.some((a) => a.an) }} aria-pressed={!arten.some((a) => a.an)} onclick={() => artSetzen("")}>Alle</button>{#each arten as a (a.id)}<button class={{ an: a.an }} aria-pressed={a.an} disabled={!a.treffer && !a.an} onclick={() => artSetzen(a.an ? "" : a.id)}>{a.de}<em>{zahl(a.treffer)}</em></button>{/each}</div>
    <div class="wz">
      <b class="nur-telefon">{treffermenge(schriften.antwort, "Schrift", "Schriften")}</b>
      <button class="kn nur-schmal" onclick={() => (filterOffen = true)}><i class="fa-solid fa-sliders"></i>Filter</button>
      <div class="breitzeile">{@render werkzeuge()}</div>
    </div>
    <div style="flex: 1; min-height: 0; display: flex">
      <div class="rollen liste" bind:this={rollfeld} onscroll={(e) => (schriften.oben = e.currentTarget.scrollTop)}>
        {#if ki && semantik.an}<Deutung deutet={schriften.deutet} begriffe={schriften.antwort?.begriffe ?? []} hinweis={schriften.antwort?.hinweis ?? ""} name={kategorieName} onwahl={(k) => setzen({ q: null, ki: null, wahl: null, kategorie: [...anfrage.kategorie.filter((x) => x !== k), k] })} />{/if}
        {#each schriften.treffer as t, i (t.kennung)}
          {#if i && i === schriften.antwort?.woertlich}<h3 class="aehnlich">Ähnliche Bedeutung</h3>{/if}
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
          <article class={{ an: t.kennung === fokus, weg: t.ausgeblendet && anfrage.ausgeblendet !== "nur" }} data-stelle={i} data-kennung={t.kennung} onclick={(e) => { if (!(e.target as HTMLElement).closest("a, button")) waehlen(t); }}>
            <div class="l"><a href="/schriften/{t.kennung}">{t.name}</a>
              <span class="ks">{stilbegriffe(t.kategorien, 3).join(", ")}</span><span>{schnitte(t)}</span><Stern kennung={t.kennung} an={t.favorit} ongeaendert={frisch} /></div>
            <Probe schrift={t} text={ansicht.probetext || t.name} groesse={t.kennung === fokus ? Math.round(ansicht.schriftgroesse * 1.45) : ansicht.schriftgroesse} staerke={ansicht.staerke} kursiv={ansicht.kursiv} unterstrichen={ansicht.unterstrichen} umbruch={t.kennung === fokus} />
          </article>
        {/each}
        {#if schriften.antwort?.gesamt === 0 && !schriften.deutet}
          <div class="nichts"><i class="fa-solid fa-font"></i>
            {#if bestand && !bestand.familien}<p>Noch keine Schriften da.</p><a class="kn" href="/einstellungen"><i class="fa-solid fa-database"></i>Sammlung einrichten</a><a class="kn" href="/schriften/neu"><i class="fa-solid fa-plus"></i>Schriften hinzufügen</a>
            {:else if anfrage.meine === "favorit"}<p>Noch keine Favoriten. Der Stern an jeder Schrift merkt sie hier.</p>
            {:else if anfrage.meine === "eigen"}<p>Noch keine eigenen Schriften.</p><a class="kn" href="/schriften/neu"><i class="fa-solid fa-plus"></i>Schriften hinzufügen</a>
            {:else}<p>Keine Schrift passt dazu.</p>{#each schriften.antwort.vorschlaege as v (v)}<button class="kn" onclick={() => setzen({ q: v })}>{v}</button>{/each}{/if}</div>
        {:else}<Nachladen geladen={schriften.treffer.length} gesamt={schriften.antwort?.gesamt ?? null} laedt={schriften.laedt || (schriften.deutet && !schriften.treffer.length)} fehler={schriften.fehler} onmehr={schriften.mehr} einheit="Schriften" />{/if}
      </div>
      {#if anfrage.sortierung === "name"}
        <div class="sprung">{#each anfrage.umgekehrt ? buchstaben.toReversed() : buchstaben as b (b)}<button disabled={schriften.antwort?.sprung[b] === undefined} onclick={() => springen(b)}>{b}</button>{/each}</div>
      {/if}
    </div>
    <div class="stand"><span>{treffermenge(schriften.antwort, "Schrift", "Schriften")}</span>
      {#if anfrage.meine === "favorit" && schriften.antwort?.gesamt}<Menue symbol="fa-box" titel="Alle Favoriten laden" text="Alle laden" klasse="standtaste" links>{@render paketarten("/favoriten/paket")}</Menue>{/if}{#if bestand}<span>{zahl(bestand.dateien)} Dateien</span><span>{groesse(bestand.groesse)}</span>{#if bestand.ausgeblendet}<span>{zahl(bestand.ausgeblendet)} ausgeblendet</span>{/if}{/if}</div>
  </main>
  <Anfasser name="schrift" seite="rechts" />

  <aside class="insp rechts">
    {#if gezeigt && probe}
      {const f = $derived(gezeigt.familie)}
      <div class="aa"><Probe schrift={probe} text="Aa" groesse={90} /></div>
      <h2>{f.name}</h2><span class="unter">{f.gestalter}</span>
      <div class="tk">
        <Stern kennung={f.kennung} an={gezeigt.favorit} ongeaendert={frisch} />
        <Themenwahl kennung={f.kennung} />
        <button title="CSS-Adresse kopieren" aria-label="CSS-Adresse kopieren" onclick={() => kopiert(adresse, "CSS-Adresse")}><i class="fa-solid fa-code"></i></button>
        <Menue symbol="fa-box" titel="Paket laden">{@render paketarten(`/schriften/${f.kennung}/paket`)}</Menue>
        <button class={{ an: gezeigt.ausgeblendet }} title={gezeigt.ausgeblendet ? "Einblenden" : "Ausblenden"} aria-label={gezeigt.ausgeblendet ? "Einblenden" : "Ausblenden"} onclick={() => schalten(gezeigt!)}><i class="fa-solid {gezeigt.ausgeblendet ? 'fa-eye' : 'fa-eye-slash'}"></i></button>
      </div>
      <h3>Kategorien</h3>
      {#key f.kennung}<Kategorien kennung={f.kennung} einordnung={gezeigt.einordnung} ongeaendert={neuEingeordnet} />{/key}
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
        <a href="/schriften/neu" title="Schriften hinzufügen" aria-label="Schriften hinzufügen"><i class="fa-solid fa-plus"></i></a>
      </span>
{/snippet}

{#snippet paketarten(weg: string)}
  {#each [["web", "Web"], ["desktop", "Desktop"], ["komplett", "Komplett"]] as [art, titel] (art)}<button class="li" onclick={() => versuchen(() => herunterladen(`${weg}?art=${art}`))}><span>{titel}</span></button>{/each}
{/snippet}
