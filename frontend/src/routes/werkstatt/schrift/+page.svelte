<script lang="ts">
  // Eigene Schrift: links Bestandteile, Schnitte und Zeichen, in der Mitte die Probe, rechts der gewählte Teil und der Bau.
  import { page } from "$app/state";
  import { beiAuftrag, HaltenTaste, hole, seitenFehler, toast } from "appkern-oberflaeche";
  import { onMount } from "svelte";
  import { ansicht, breite } from "$lib/ansicht.svelte";
  import { herunterladen, versuchen } from "$lib/aktionen";
  import { menge } from "$lib/format";
  import { schriften } from "$lib/listen.svelte";
  import { aendern, beginnen, loeschen, mischer, mischerLaden, neuerTeil, oeffnen, sichern } from "$lib/mischung.svelte";
  import { setzen } from "$lib/ort";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Lizenzergebnis from "$lib/teile/Lizenzergebnis.svelte";
  import Menue from "$lib/teile/Menue.svelte";
  import Mischprobe from "$lib/teile/Mischprobe.svelte";
  import Probe from "$lib/teile/Probe.svelte";
  import Regler from "$lib/teile/Regler.svelte";
  import Schriftsuche from "$lib/teile/Schriftsuche.svelte";
  import Werkstattwahl from "$lib/teile/Werkstattwahl.svelte";
  import { bezeichnende } from "$lib/zeichen";
  import type { Ersatzschriften, Teil, Treffer } from "$lib/typen";

  const HOECHSTENS = 6;
  const ACHSEN: Record<string, string> = { opsz: "Lesegröße", wdth: "Breite", slnt: "Neigung", ital: "Kursiv", GRAD: "Grad", SOFT: "Weichheit", WONK: "Eigensinn", CASL: "Lockerheit", MONO: "Feste Breite", ROND: "Rundung" };
  const m = $derived(mischer.eine);
  const nr = $derived(Math.min(Number(page.url.searchParams.get("teil") ?? 0) || 0, (m?.teile.length ?? 1) - 1));
  const t = $derived(m?.teile[nr]);
  let neu = $state(false);
  let name = $state("");
  let sucht = $state<"" | "dazu" | "tausch">("");
  let eigeneGroesse = $state(false);
  let bau = $state<{ mischung: string; anteil: number } | null>(null);
  let ersatz = $state.raw<Ersatzschriften[]>([]);
  let schnitt = $state(400);
  let kursiv = $state(false);

  onMount(() => {
    void versuchen(mischerLaden).then((gut) => { if (!gut) mischer.geladen = true; });
    return beiAuftrag((a) => {
      if (a.art !== "schrift_bauen") return;
      const mischung = String(a.eingabe.mischung);
      if (!["fertig", "fehler", "abgebrochen"].includes(a.zustand)) { bau = { mischung, anteil: a.fortschritt ?? 0 }; return; }
      if (bau?.mischung !== mischung) return;
      bau = null;
      schriften.antwort = null;                // der Katalog lädt frisch
      if (a.zustand === "fertig") toast(`${a.titel.replace(/ bauen$/, "")} steht im Katalog`, "gut");
      else if (a.fehler) toast(a.fehler, "warn");
      if (mischer.eine?.id === mischung) void versuchen(() => oeffnen(mischung));
    });
  });

  const gescheitert = (f: unknown) => toast(seitenFehler(f), "warn");
  const um = <T,>(liste: T[], w: T) => (liste.includes(w) ? liste.filter((x) => x !== w) : [...liste, w]);
  const teilSetzen = (was: Partial<Teil>, warten = 0) => aendern({ teile: m!.teile.map((x, i) => (i === nr ? { ...x, ...was } : x)) }, gescheitert, warten);
  const gruppenname = (id: string) => mischer.gruppen.find((g) => g.id === id)?.name ?? id;
  const beitrag = (x: Teil) => [...x.gruppen.map(gruppenname), ...(x.einzeln.trim() ? [x.einzeln.trim()] : [])].join(", ") || "nichts";

  /** Zehn bezeichnende Zeichen eines Teils: bei Buchstaben die bekannten, sonst seine ersten. */
  function muster(bereiche: [number, number][]) {
    const hat = (z: string) => bereiche.some(([von, bis]) => z.codePointAt(0)! >= von && z.codePointAt(0)! <= bis);
    const bekannt = [..."AaBbGgRrSs"].filter(hat);
    if (bekannt.length > 4) return bekannt.join("");
    return bezeichnende(bereiche, 10).join("") || "Aa";
  }
  async function anfangen(wahl: Treffer) {
    if (await versuchen(() => beginnen(name.trim() || "Meine Schrift", wahl.kennung))) { neu = false; name = ""; await setzen({ teil: null }); }
  }
  async function gewaehlt(wahl: Treffer | { kennung: string }, stelle = nr) {
    const frisch = neuerTeil(wahl.kennung, sucht === "dazu" ? ["ziffern"] : []);
    if (sucht === "dazu") {
      aendern({ teile: [...m!.teile, frisch] }, gescheitert);
      await setzen({ teil: String(m!.teile.length) });
    } else aendern({ teile: m!.teile.map((x, i) => (i === stelle ? { ...x, familie: wahl.kennung, achsen: {}, kursiv: false } : x)) }, gescheitert);
    sucht = "";
  }
  async function herausnehmen() {
    aendern({ teile: m!.teile.filter((_, i) => i !== nr) }, gescheitert);
    sucht = "";
    await setzen({ teil: null });
  }
  function staerkeUm(s: number) {
    const liste = um(m!.staerken, s).sort((a, b) => a - b);
    if (liste.length) aendern({ staerken: liste }, gescheitert);
  }
  async function bauen() {
    const id = m!.id;
    await versuchen(async () => { await sichern(); bau = { mischung: id, anteil: 0 }; await hole(`/mischungen/${id}/bauen`, { method: "POST" }); }) || (bau = null);
  }

  const baut = $derived(bau?.mischung === m?.id);
  // gezeigt wird immer ein Schnitt, den es auch geben wird
  const zeigt = $derived(!m ? 400 : m.staerken.length ? (m.staerken.includes(schnitt) ? schnitt : m.staerken.reduce((a, b) => (Math.abs(b - 400) < Math.abs(a - 400) ? b : a))) : schnitt);
  const streit = $derived(m?.pruefung.konflikte.flatMap((k) => k.zeichen).join() ?? "");
  $effect(() => {
    const id = m?.id;
    if (!id || !streit) { ersatz = []; return; }
    let gilt = true;
    hole<Ersatzschriften[]>(`/mischungen/${id}/ersatz`).then((e) => { if (gilt) ersatz = e; }, gescheitert);
    return () => { gilt = false; };
  });
</script>

{#if mischer.geladen && (!m || neu)}
  <main class="leer"><div class="nichts beginn"><Werkstattwahl /><i class="fa-solid fa-font"></i><p>Eine eigene Schrift entsteht aus vorhandenen: zuschneiden, umbenennen, Zeichen aus anderen dazunehmen.</p>
    <label class="feld"><input name="schriftname" placeholder="Name der Schrift" maxlength="40" bind:value={name} /></label>
    <h3>Grundschrift</h3><Schriftsuche onwahl={anfangen} />
    {#if m}<button class="kn" onclick={() => (neu = false)}>Abbrechen</button>{/if}</div></main>
{:else if !mischer.geladen && !m}
  <main class="leer"><div class="nichts"><i class="fa-solid fa-spinner fa-spin" role="status" aria-label="Lädt"></i></div></main>
{:else if m && t}
  <div class="leib breit" style:--links={breite("satz")} style:--rechts={breite("angaben")}>
    <aside class="satz mischung">
      <Werkstattwahl />
      <div class="tz"><label class="feld"><input name="name" aria-label="Name der Schrift" maxlength="40" value={m.name} onchange={(e) => { const n = e.currentTarget.value.trim(); if (n) aendern({ name: n }, gescheitert); else e.currentTarget.value = m.name; }} /></label>
        <Menue symbol="fa-layer-group" titel="Schrift wechseln oder beginnen" klasse="kn nur">
          {#each mischer.alle as x (x.id)}<button class={["li", { an: x.id === m.id }]} onclick={() => { sucht = ""; void setzen({ teil: null }); void versuchen(() => oeffnen(x.id)); }}><span>{x.name}</span><em>{x.anzahl}</em></button>{/each}
          <hr /><button class="li" onclick={() => { sucht = ""; neu = true; }}><i class="fa-solid fa-plus"></i><span>Neue Schrift</span></button>
        </Menue></div>
      {#if m.hindernis && !m.pruefung.konflikte.length}<div class="hinweis"><i class="fa-solid fa-triangle-exclamation"></i><span>{m.hindernis}</span></div>{/if}
      <h3>Besteht aus</h3>
      <ul>{#each m.teile as x, i (i)}<li><button class={["li", { an: i === nr }]} aria-pressed={i === nr} title={i ? `${x.schriftname}: ${beitrag(x)}` : `${x.schriftname}, Grundschrift`} onclick={() => { sucht = ""; void setzen({ teil: i ? String(i) : null }); }}><i class="punkt teil-{i}"></i><span>{x.schriftname}</span><em>{i ? beitrag(x) : "Grundschrift"}</em></button></li>{/each}</ul>
      <button class={["kn", { an: sucht === "dazu" }]} disabled={m.teile.length >= HOECHSTENS} aria-expanded={sucht === "dazu"} onclick={() => (sucht = sucht === "dazu" ? "" : "dazu")}><i class="fa-solid fa-plus"></i>Schrift dazu</button>
      {#if sucht === "dazu"}<Schriftsuche onwahl={(w) => gewaehlt(w)} />{/if}
      <h3>Stärken</h3>
      <div class="chips">{#if m.kann_variabel}<button class={["chip", { an: !m.staerken.length }]} aria-pressed={!m.staerken.length} title="Eine Datei, stufenlos verstellbar" onclick={() => aendern({ staerken: m.staerken.length ? [] : [400] }, gescheitert)}>Variabel</button>{/if}{#each m.moegliche_staerken as s (s)}<button class={["chip", { an: m.staerken.includes(s) }]} aria-pressed={m.staerken.includes(s)} onclick={() => staerkeUm(s)}>{s}</button>{/each}</div>
      {#if m.kann_kursiv}<h3>Kursiv</h3><div class="chips">{#each [[false, "Ohne"], [true, "Mit"]] as const as [wert, titel] (titel)}<button class={["chip", { an: m.kursiv === wert }]} aria-pressed={m.kursiv === wert} onclick={() => aendern({ kursiv: wert }, gescheitert)}>{titel}</button>{/each}</div>{/if}
      <h3>Zeichen</h3>
      <div class="chips"><button class={["chip", { an: !m.zeichen.length }]} aria-pressed={!m.zeichen.length} onclick={() => aendern({ zeichen: [] }, gescheitert)}>Alle</button>{#each mischer.saetze.filter((z) => z.id !== "alle") as z (z.id)}<button class={["chip", { an: m.zeichen.includes(z.id) }]} aria-pressed={m.zeichen.includes(z.id)} onclick={() => aendern({ zeichen: um(m.zeichen, z.id) }, gescheitert)}>{z.name}</button>{/each}</div>
      <Lizenzergebnis pruefung={m.pruefung} />
      {#each ersatz as e (e.familie)}{#if e.vorschlaege.length}
        <h3>{m.teile.find((x) => x.familie === e.familie)?.schriftname} ersetzen durch</h3>
        <ul>{#each e.vorschlaege as v (v.kennung)}<li><button class="li" title={v.lizenz_name} onclick={() => { sucht = "tausch"; void gewaehlt(v, m.teile.findIndex((x) => x.familie === e.familie)); }}><i class="fa-solid fa-right-left"></i><span>{v.name}</span></button></li>{/each}</ul>
      {/if}{/each}
      <HaltenTaste klasse="kn" titel="Plan von {m.name} löschen: eine Sekunde halten.{m.ergebnis ? ' Die gebaute Schrift bleibt im Katalog.' : ''}" onausgeloest={() => versuchen(() => loeschen(m.id))}><i class="fa-solid fa-trash"></i><span>Löschen</span></HaltenTaste>
    </aside>
    <Anfasser name="satz" seite="links" />

    <main>
      <div class="wz"><Regler titel="Größe" von={16} bis={120} wert={ansicht.mischgroesse} onwert={(w) => (ansicht.mischgroesse = w)} />
        {#if !m.staerken.length}<Regler titel="Stärke" von={m.moegliche_staerken[0]} bis={m.moegliche_staerken.at(-1) ?? 900} schritt={100} wert={zeigt} onwert={(w) => (schnitt = w)} />
        {:else if m.staerken.length > 1}<div class="seg">{#each m.staerken as s (s)}<button class={{ an: s === zeigt }} aria-pressed={s === zeigt} onclick={() => (schnitt = s)}>{s}</button>{/each}</div>{/if}
        <span class="grp">{#if m.kursiv}<button class={{ an: kursiv }} title="Kursiv ansehen" aria-label="Kursiv ansehen" aria-pressed={kursiv} onclick={() => (kursiv = !kursiv)}><i class="fa-solid fa-italic"></i></button>{/if}
          <button class={{ an: ansicht.herkunft }} title="Herkunft einfärben" aria-label="Herkunft einfärben" aria-pressed={ansicht.herkunft} disabled={m.teile.length < 2} onclick={() => (ansicht.herkunft = !ansicht.herkunft)}><i class="fa-solid fa-droplet"></i></button>
          <button title="Mustertexte wiederherstellen" aria-label="Mustertexte wiederherstellen" disabled={!Object.keys(ansicht.mischtexte).length} onclick={() => (ansicht.mischtexte = {})}><i class="fa-solid fa-rotate-left"></i></button></span></div>
      <Mischprobe {m} staerke={zeigt} kursiv={kursiv && m.kursiv} />
    </main>
    <Anfasser name="angaben" seite="rechts" />

    <aside class="insp angaben">
      <h2 class="oben">{t.schriftname}</h2><span class="unter">{t.fehler || `Bringt ${menge(t.anzahl, "Zeichen", "Zeichen")} mit`}</span>
      <button class={["rollenschrift", { an: sucht === "tausch" }]} title="Schrift tauschen" aria-label="{t.schriftname} tauschen" aria-expanded={sucht === "tausch"} onclick={() => (sucht = sucht === "tausch" ? "" : "tausch")}>{#key t.familie}<Probe schrift={{ kennung: t.familie, variabel: true, kursiv: t.hat_kursiv }} text={muster(t.zeichen)} groesse={24} kursiv={t.kursiv} />{/key}<i class="fa-solid fa-right-left"></i></button>
      {#if sucht === "tausch"}<Schriftsuche gewaehlt={t.familie} onwahl={(w) => gewaehlt(w)} />{/if}
      {#if nr}
        <h3>Zeichen daraus</h3>
        <div class="chips">{#each mischer.gruppen as g (g.id)}<button class={["chip", { an: t.gruppen.includes(g.id) }]} aria-pressed={t.gruppen.includes(g.id)} title={g.id === "fehlende" ? "Alles, was der Grundschrift fehlt" : undefined} onclick={() => teilSetzen({ gruppen: um(t.gruppen, g.id) })}>{g.name}</button>{/each}</div>
        <label class="feld dazu"><input name="einzeln" placeholder="Einzelne, etwa & @ ?" aria-label="Einzelne Zeichen" maxlength="500" value={t.einzeln} oninput={(e) => teilSetzen({ einzeln: e.currentTarget.value }, 400)} /></label>
        <h3>Größe</h3>
        <div class="seg"><button class={{ an: t.groesse === null }} aria-pressed={t.groesse === null} onclick={() => teilSetzen({ groesse: null })}>Angleichen</button><button class={{ an: t.groesse !== null }} aria-pressed={t.groesse !== null} onclick={() => teilSetzen({ groesse: t.groesse ?? t.wirkt })}>Eigene</button></div>
        {#if t.groesse === null}<span class="unter">{t.wirkt} %, so hoch wie {m.teile[0].schriftname}</span>{:else}<Regler titel="Prozent" von={30} bis={200} wert={t.groesse} onwert={(w) => teilSetzen({ groesse: w }, 250)} />{/if}
        {#if t.hat_kursiv}<h3>Schnitt</h3><div class="seg">{#each [[false, "Aufrecht"], [true, "Kursiv"]] as const as [wert, titel] (titel)}<button class={{ an: t.kursiv === wert }} aria-pressed={t.kursiv === wert} onclick={() => teilSetzen({ kursiv: wert })}>{titel}</button>{/each}</div>{/if}
      {:else if m.zeichen.length}
        <h3>Zeichen dazu</h3>
        <label class="feld dazu"><input name="einzeln" placeholder="Einzelne, etwa → ♥" aria-label="Einzelne Zeichen" maxlength="500" value={t.einzeln} oninput={(e) => teilSetzen({ einzeln: e.currentTarget.value }, 400)} /></label>
      {/if}
      {#if t.achsenwahl.length}<h3>Achsen</h3><div class="achsen">{#each t.achsenwahl as a (a.name)}<Regler titel={ACHSEN[a.name] ?? a.titel} von={a.von} bis={a.bis} schritt={a.bis - a.von <= 2 ? 0.01 : 1} stellen={a.bis - a.von <= 2 ? 2 : 0} wert={t.achsen[a.name] ?? a.wert} onwert={(w) => teilSetzen({ achsen: { ...t.achsen, [a.name]: w } }, 250)} />{/each}</div>{/if}
      <dl><dt>Lizenz</dt><dd>{t.lizenz_name}</dd>{#if t.gestalter}<dt>Gestalter</dt><dd>{t.gestalter}</dd>{/if}</dl>
      {#if nr}<button class="kn raus" onclick={herausnehmen}><i class="fa-solid fa-xmark"></i>Herausnehmen</button>{/if}
      {#if m.ergebnis}
        <h3>Gebaute Schrift</h3>
        <a class="kn" href="/schriften/{m.ergebnis}"><i class="fa-solid fa-font"></i>Im Katalog ansehen</a>
        <button class="kn" title="Umrisse als UFO, dem offenen Format für Schriftenprogramme" onclick={() => versuchen(() => herunterladen(`/mischungen/${m.id}/umrisse`))}><i class="fa-solid fa-bezier-curve"></i>Umrisse als UFO</button>
      {/if}
      <button class="haupt" disabled={baut || !!m.hindernis || m.aktuell} title={m.hindernis || (m.aktuell ? "Im Katalog steht schon dieser Stand" : m.ergebnis ? "Ersetzt die Schrift im Katalog, ihre Adressen bleiben" : "Baut alle Schnitte und stellt die Schrift in den Katalog")} onclick={bauen}><i class="fa-solid {m.aktuell && !baut ? 'fa-check' : 'fa-hammer'}"></i>{baut ? `Baut, ${Math.round((bau?.anteil ?? 0) * 100)} %` : m.aktuell ? "Gebaut" : m.ergebnis ? "Neu bauen" : "Schrift bauen"}</button>
    </aside>
  </div>
{/if}
