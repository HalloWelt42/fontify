<script lang="ts">
  // Themen: links die eigenen, in der Mitte eine Musterseite in ihren Schriften, rechts die Rollen und die Ausgabe.
  import { page } from "$app/state";
  import { HaltenTaste } from "appkern-oberflaeche";
  import { ansicht, breite } from "$lib/ansicht.svelte";
  import { herunterladen, versuchen } from "$lib/aktionen";
  import { SEITEN, type Seite } from "$lib/mustertexte";
  import { setzen } from "$lib/ort";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Einbinden from "$lib/teile/Einbinden.svelte";
  import Musterseite from "$lib/teile/Musterseite.svelte";
  import Regler from "$lib/teile/Regler.svelte";
  import Schriftsuche from "$lib/teile/Schriftsuche.svelte";
  import { aendern, anlegen, loeschen, naechsteRolle, themen, themenLaden } from "$lib/themen.svelte";
  import type { RolleSicht, Treffer } from "$lib/typen";

  void versuchen(themenLaden);
  const p = $derived(page.url.searchParams);
  const thema = $derived(themen.alle.find((t) => t.id === p.get("thema")) ?? themen.alle[0]);
  const seite = $derived((SEITEN.find(([s]) => s === p.get("seite"))?.[0] ?? "buch") as Seite);
  let neu = $state("");
  let art = $state<"web" | "desktop" | "komplett">("web");
  let tauscht = $state<number | null>(null);        // welche Rolle gerade eine Schrift bekommt; so viele wie Rollen: eine neue
  let laedt = $state(false);
  // Beim Ziehen am Regler folgt die Seite sofort, gespeichert wird am Ende
  let entwurf = $state<{ id: string; rollen: RolleSicht[] } | null>(null);
  let takt: ReturnType<typeof setTimeout> | undefined;
  const rollen = $derived(entwurf && entwurf.id === thema?.id ? entwurf.rollen : (thema?.rollen ?? []));

  async function erstellen(e: SubmitEvent) {
    e.preventDefault();
    await versuchen(async () => { const t = await anlegen(neu.trim()); neu = ""; tauscht = 0; await setzen({ thema: t.id }); });
  }
  async function sichern(liste: RolleSicht[], warten = 0) {
    const id = thema!.id;
    entwurf = { id, rollen: liste };
    clearTimeout(takt);
    takt = setTimeout(async () => { await versuchen(() => aendern(id, { rollen: liste })); entwurf = null; }, warten);
  }
  const ersetzen = (i: number, teil: Partial<RolleSicht>, warten = 0) => sichern(rollen.map((r, k) => (k === i ? { ...r, ...teil } : r)), warten);
  function gewaehlt(t: Treffer) {
    const i = tauscht!;
    const schrift = { familie: t.kennung, schriftname: t.name, variabel: t.variabel, kursiv: t.kursiv, lizenz: t.lizenz };
    if (i < rollen.length) void ersetzen(i, schrift);
    else void sichern([...rollen, { name: naechsteRolle(rollen), marke: "", staerke: 400, ...schrift }]);
    tauscht = null;
  }
  const schriften = $derived([...new Map(rollen.map((r) => [r.familie, r])).keys()]);
  const eigeneTexte = $derived(Object.keys(ansicht.mustertexte).length > 0);
  const code = $derived(thema ? `<link rel="stylesheet" href="${location.origin}${thema.css}">${thema.rollen[0] ? `\n\nfont-family: var(--schrift-${thema.rollen[0].marke});` : ""}` : "");
</script>

<svelte:head>{#each schriften as k (k)}<link rel="stylesheet" href="/css/{k}.css" />{/each}</svelte:head>

{#if themen.geladen && !thema}
  <main class="leer"><div class="nichts"><i class="fa-solid fa-swatchbook"></i><p>Ein Thema fasst Schriften zusammen, die zueinander passen: Überschrift, Fließtext, Notiz.</p>{@render neufeld()}</div></main>
{:else if thema}
  <div class="leib themen" style:--links={breite("themen")} style:--rechts={breite("rollen")}>
    <aside class="links">
      <h3>Meine Themen</h3>
      <ul>{#each themen.alle as t (t.id)}<li><button class={["li", { an: t.id === thema.id }]} aria-pressed={t.id === thema.id} onclick={() => { tauscht = null; void setzen({ thema: t.id }); }}><span>{t.name}</span><em>{t.rollen.length}</em></button></li>{/each}</ul>
      {@render neufeld()}
    </aside>
    <Anfasser name="themen" seite="links" />
    <main>
      <div class="arten" data-seitenkopf>{#each SEITEN as [wert, titel, symbol] (wert)}<button class={{ an: seite === wert }} aria-pressed={seite === wert} onclick={() => setzen({ seite: wert === "buch" ? null : wert })}><i class="fa-solid {symbol}"></i>{titel}</button>{/each}</div>
      <div class="wz"><Regler titel="Größe" von={60} bis={160} schritt={5} wert={ansicht.mustergroesse} onwert={(w) => (ansicht.mustergroesse = w)} />
        <span class="unter nur-breit"><i class="fa-solid fa-pen"></i> Text anklicken & ändern</span>
        <span class="grp"><button title="Mustertexte wiederherstellen" aria-label="Mustertexte wiederherstellen" disabled={!eigeneTexte} onclick={() => (ansicht.mustertexte = {})}><i class="fa-solid fa-rotate-left"></i></button></span></div>
      <div class="rollen pult">{#if rollen.length}<Musterseite {seite} {rollen} groesse={ansicht.mustergroesse} />{:else}<div class="nichts"><i class="fa-solid fa-font"></i><p>Wähle rechts die erste Schrift.</p></div>{/if}</div>
    </main>
    <Anfasser name="rollen" seite="rechts" />
    <aside class="insp rechts">
      {#key thema.id}<label class="feld mulde"><input name="themenname" aria-label="Name des Themas" maxlength="60" value={thema.name} onchange={async (e) => { const f = e.currentTarget; await versuchen(() => aendern(thema.id, { name: f.value.trim() || thema.name })); f.value = thema.name; }} /></label>{/key}
      {#each rollen as r, i (i)}
        <div class="rolle">
          <div class="rollenkopf"><input name="rolle-{i}" aria-label="Name der Rolle" maxlength="40" value={r.name} onchange={(e) => { const n = e.currentTarget.value.trim(); if (n) void ersetzen(i, { name: n }); else e.currentTarget.value = r.name; }} />
            <button title="{r.name} entfernen" aria-label="{r.name} entfernen" onclick={() => { tauscht = null; void sichern(rollen.filter((_, k) => k !== i)); }}><i class="fa-solid fa-xmark"></i></button></div>
          <button class={["rollenschrift", { an: tauscht === i }]} title="Schrift tauschen" aria-expanded={tauscht === i} style:font-family={`"${r.schriftname}"`} style:font-weight={r.staerke} onclick={() => (tauscht = tauscht === i ? null : i)}><span>{r.schriftname}</span><i class="fa-solid fa-right-left"></i></button>
          {#if tauscht === i}<Schriftsuche gewaehlt={r.familie} onwahl={gewaehlt} />{/if}
          <Regler titel="Stärke" von={100} bis={900} schritt={r.variabel ? 10 : 100} wert={r.staerke} onwert={(w) => ersetzen(i, { staerke: w }, 350)} />
        </div>
      {/each}
      <button class={["kn", { an: tauscht === rollen.length }]} disabled={rollen.length >= 12} onclick={() => (tauscht = tauscht === rollen.length ? null : rollen.length)}><i class="fa-solid fa-plus"></i>{naechsteRolle(rollen)}</button>
      {#if tauscht === rollen.length}<Schriftsuche onwahl={gewaehlt} />{/if}
      {#if thema.rollen.length}
        <Einbinden wege={[{ titel: "CSS", code }]} />
        <h3>Paket</h3>
        <div class="seg">{#each [["web", "Web"], ["desktop", "Desktop"], ["komplett", "Komplett"]] as const as [wert, titel] (wert)}<button class={["segteil", { an: art === wert }]} aria-pressed={art === wert} onclick={() => (art = wert)}>{titel}</button>{/each}</div>
      {/if}
      <span class="weg-damit vor-haupt"><HaltenTaste klasse="kn" titel="Thema {thema.name} löschen: eine Sekunde halten. Die Schriften bleiben, die CSS-Adresse des Themas gilt nicht mehr." onausgeloest={() => versuchen(() => loeschen(thema.id))}><i class="fa-solid fa-trash"></i><span>Thema löschen</span></HaltenTaste></span>
      <button class="haupt" disabled={laedt || !thema.rollen.length} onclick={async () => { laedt = true; await versuchen(() => herunterladen(`/themen/${thema.id}/paket?art=${art}`)); laedt = false; }}><i class="fa-solid fa-box"></i>Thema laden</button>
    </aside>
  </div>
{/if}

{#snippet neufeld()}
  <form class="feld themaneu" onsubmit={erstellen}><input name="thema" placeholder="Neues Thema" maxlength="60" bind:value={neu} /><button title="Anlegen" aria-label="Anlegen" disabled={!neu.trim()}><i class="fa-solid fa-plus"></i></button></form>
{/snippet}
