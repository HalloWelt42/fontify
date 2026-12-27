<script lang="ts">
  // Werkstatt: links die Symbole der Icon-Font, in der Mitte das gewählte auf dem Raster, rechts seine Angaben und der Bau.
  import { page } from "$app/state";
  import { Auswahl, HaltenTaste } from "appkern-oberflaeche";
  import { onMount } from "svelte";
  import { breite } from "$lib/ansicht.svelte";
  import { herunterladen, versuchen } from "$lib/aktionen";
  import { codepunkt } from "$lib/format";
  import { lizenzenLaden, setsLaden, stamm } from "$lib/listen.svelte";
  import { setzen } from "$lib/ort";
  import Anfasser from "$lib/teile/Anfasser.svelte";
  import Bild from "$lib/teile/Bild.svelte";
  import Einbinden from "$lib/teile/Einbinden.svelte";
  import Farbwahl from "$lib/teile/Farbwahl.svelte";
  import Lizenzlage from "$lib/teile/Lizenzlage.svelte";
  import Regler from "$lib/teile/Regler.svelte";
  import Satzraster from "$lib/teile/Satzraster.svelte";
  import Satzwahl from "$lib/teile/Satzwahl.svelte";
  import Werkstattwahl from "$lib/teile/Werkstattwahl.svelte";
  import type { Bearbeitung } from "$lib/typen";
  import { aendern, anlegen, entfernen, hochladen, loeschen, umbenennen, werkstatt, werkstattLaden } from "$lib/werkstatt.svelte";

  onMount(() => void versuchen(() => Promise.all([werkstattLaden(), lizenzenLaden(), setsLaden()])));
  const satz = $derived(werkstatt.satz);
  const z = $derived(satz?.zeichen.find((x) => x.id === page.url.searchParams.get("zeichen")) ?? satz?.zeichen[0]);

  // Was der Regler zeigt, während die Antwort noch unterwegs ist
  let entwurf = $state<{ id: string; b: Bearbeitung } | null>(null);
  const b = $derived(entwurf && entwurf.id === z?.id ? entwurf.b : z?.bearbeitung);
  let vorher = $state<Record<string, Bearbeitung[]>>({});
  let takt: ReturnType<typeof setTimeout> | undefined;
  let zug = 0;                                 // ein Zug am Regler ist ein Schritt zurück, nicht hundert

  function bearbeiten(teil: Partial<Bearbeitung>, ziehen = false) {
    if (!z || !b) return;
    const id = z.id;
    if (!ziehen || Date.now() - zug > 700) vorher[id] = [...(vorher[id] ?? []), $state.snapshot(b)];
    if (ziehen) zug = Date.now();
    anwenden(id, { ...$state.snapshot(b), ...teil }, ziehen ? 120 : 0);
  }
  function anwenden(id: string, neu: Bearbeitung, warten = 0) {
    entwurf = { id, b: neu };
    clearTimeout(takt);
    takt = setTimeout(async () => {
      await versuchen(() => aendern(id, { bearbeitung: neu }));
      if (entwurf?.b === neu || JSON.stringify(entwurf?.b) === JSON.stringify(neu)) entwurf = null;
    }, warten);
  }
  function zurueck() {
    if (!z) return;
    const letzter = vorher[z.id]?.at(-1);
    if (!letzter) return;
    vorher[z.id] = vorher[z.id].slice(0, -1);
    anwenden(z.id, letzter);
  }
  // Linien haben eine Breite; Flächen werden um einen Betrag dicker oder dünner
  const linie = $derived(z?.linie ? { wert: b?.linie ?? z.linie, von: 0.5, bis: 6 } : { wert: b?.linie ?? 0, von: -2, bis: 3 });
  const linieSetzen = (w: number) => bearbeiten({ linie: (z!.linie ? Math.abs(w - z!.linie) < 0.05 : w === 0) ? null : w }, true);

  let art = $state<"schrift" | "svg" | "sprite">("schrift");
  let datei = $state<HTMLInputElement>();
  let lizenz = $state("eigen");
  let neu = $state("");
  let ueber = $state(false);
  async function dateien(liste: FileList | null | undefined) {
    ueber = false;
    for (const d of liste ?? []) {
      if (!/\.svg$/i.test(d.name)) continue;
      const da = new Set(werkstatt.satz?.zeichen.map((x) => x.id));
      if (await versuchen(async () => hochladen({ name: d.name.replace(/\.svg$/i, ""), svg: await d.text(), lizenz, urheber: "" })))
        await setzen({ zeichen: werkstatt.satz?.zeichen.find((x) => !da.has(x.id))?.id ?? null });
    }
    if (datei) datei.value = "";
  }
  const feldname = async (e: Event & { currentTarget: HTMLInputElement }, was: "name" | "suchworte") => {
    const feld = e.currentTarget;
    if (!z || feld.value === z[was]) return;
    if (!(await versuchen(() => aendern(z.id, { [was]: feld.value }))) || was === "name") feld.value = (satz?.zeichen.find((x) => x.id === z.id) ?? z)[was];
  };
</script>

{#if werkstatt.geladen && !satz}
  <main class="leer"><div class="nichts"><Werkstattwahl /><i class="fa-solid fa-screwdriver-wrench"></i><p>Eine Icon-Font sammelt Symbole aus allen Sets und deine eigenen SVG.</p>
    <form class="feld" style="background: var(--f-taste); flex: none" onsubmit={(e) => { e.preventDefault(); void versuchen(() => anlegen(neu.trim())); }}><input name="icon-font" placeholder="Name der Icon-Font" maxlength="60" bind:value={neu} /><button title="Anlegen" aria-label="Anlegen" disabled={!neu.trim()}><i class="fa-solid fa-plus"></i></button></form></div></main>
{:else if satz}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class={["leib breit", { ablegen: ueber }]} style:--links={breite("satz")} style:--rechts={breite("angaben")} ondragover={(e) => { e.preventDefault(); ueber = true; }} ondragleave={(e) => { if (e.target === e.currentTarget) ueber = false; }} ondrop={(e) => { e.preventDefault(); void dateien(e.dataTransfer?.files); }}>
    <aside class="satz">
      <Werkstattwahl />
      <div class="tz" style="grid-template-columns: minmax(0, 1fr) auto; margin-bottom: 8px"><label class="feld" style="background: var(--f-code); height: calc(36 * var(--e))"><input name="name" aria-label="Name der Icon-Font" maxlength="60" value={satz.name} onchange={(e) => versuchen(() => umbenennen(e.currentTarget.value, satz.vorsilbe))} /></label><Satzwahl ongewaehlt={() => setzen({ zeichen: null })} /></div>
      <Satzraster {satz} gewaehlt={z?.id} onwahl={(id) => setzen({ zeichen: id })} />
      <div class="tz"><a class="kn" href="/symbole"><i class="fa-solid fa-icons"></i>Symbol</a><button class="kn" title="Eigenes SVG hochladen oder hineinziehen" onclick={() => datei?.click()}><i class="fa-solid fa-upload"></i>SVG</button></div>
      <input type="file" name="svg" accept=".svg,image/svg+xml" multiple hidden bind:this={datei} onchange={() => dateien(datei?.files)} />
      <h3>Lizenz eigener SVG</h3>
      <Auswahl titel="Lizenz eigener SVG" bind:wert={lizenz} optionen={stamm.lizenzen.map((l) => ({ wert: l.id, titel: l.name }))} />
      <Lizenzlage {satz} />
      <h3>CSS-Klasse</h3>
      <label class="feld" style="background: var(--f-code)"><input name="vorsilbe" aria-label="CSS-Klasse" maxlength="60" value={satz.vorsilbe} onchange={async (e) => { const f = e.currentTarget; await versuchen(() => umbenennen(satz.name, f.value)); f.value = werkstatt.satz?.vorsilbe ?? ""; }} /></label>
      <HaltenTaste klasse="kn" titel="Icon-Font {satz.name} mit {satz.zeichen.length} Symbolen löschen: eine Sekunde halten" onausgeloest={() => versuchen(() => loeschen(satz.id))}><i class="fa-solid fa-trash"></i><span>Löschen</span></HaltenTaste>
    </aside>
    <Anfasser name="satz" seite="links" />

    <main>
      <div class="wz">
        <Regler titel={z && !z.linie ? "Stärke" : "Linie"} {...linie} schritt={0.1} stellen={1} gesperrt={!z || (!z.linie && z.bunt)} onwert={linieSetzen} />
        <Regler titel="Größe" von={6} bis={32} wert={b?.groesse ?? 24} gesperrt={!z} onwert={(w) => bearbeiten({ groesse: w }, true)} />
        <span class="grp">
          <button title="Drehen" aria-label="Drehen" disabled={!z} onclick={() => bearbeiten({ drehung: (b!.drehung + 90) % 360 })}><i class="fa-solid fa-rotate-right"></i></button>
          <button class={{ an: b?.gespiegelt }} title="Spiegeln" aria-label="Spiegeln" disabled={!z} onclick={() => bearbeiten({ gespiegelt: !b!.gespiegelt })}><i class="fa-solid fa-left-right"></i></button>
          <button class={{ an: b?.mittig }} title="Mittig setzen" aria-label="Mittig setzen" disabled={!z} onclick={() => bearbeiten({ mittig: !b!.mittig })}><i class="fa-solid fa-arrows-to-dot"></i></button>
          <button title="Rückgängig" aria-label="Rückgängig" disabled={!z || !vorher[z.id]?.length} onclick={zurueck}><i class="fa-solid fa-rotate-left"></i></button>
        </span>
      </div>
      <div class="buehne">{#if z}<div class="netz">{#if z.fehler}<div class="nichts"><p>{z.fehler}</p></div>{:else}<Bild svg={z.bild} alt={z.name} />{/if}</div>{:else}<div class="nichts"><i class="fa-solid fa-icons"></i><p>Hol dir Symbole aus den Sets oder zieh eigene SVG hierher.</p></div>{/if}</div>
      {#if z}<div class="reihe"><h3>Alle auf einer Linie</h3><div>{#each satz.zeichen as x (x.id)}<Bild svg={x.bild} alt={x.name} />{/each}</div></div>{/if}
    </main>
    <Anfasser name="angaben" seite="rechts" />

    <aside class="insp angaben">
      {#if z && b}
        <h2 class="oben">{z.name}</h2><span class="unter">{z.satz_name || "Eigenes SVG"}</span>
        <h3>Vorschau</h3>
        <div class="gros">{#each [16, 24, 32, 48] as g (g)}<span><Bild svg={z.bild} groesse={g} /><em>{g}</em></span>{/each}</div>
        <h3>Farbe</h3>
        <Farbwahl wert={b.farbe === "original" && !z.bunt ? "text" : b.farbe} feste={[...(z.bunt ? [{ wert: "original", titel: "Eigene Farben des Symbols", bunt: true }] : []), { wert: "text", titel: "Textfarbe" }]} onwahl={(f) => bearbeiten({ farbe: f }, true)} />
        {#if z.verlauf && b.farbe === "original"}<span class="unter">Farbverläufe werden zu Flächen</span>{/if}
        <dl>{#key z.id}<dt>Name</dt><dd><input name="zeichenname" aria-label="Name" maxlength="60" value={z.name} onchange={(e) => feldname(e, "name")} /></dd><dt>Zeichen</dt><dd>{codepunkt(z.zeichen)}</dd><dt>Suchwörter</dt><dd><input name="suchworte" aria-label="Suchwörter" maxlength="300" value={z.suchworte} onchange={(e) => feldname(e, "suchworte")} /></dd>{/key}
          <dt>Lizenz</dt><dd>{z.lizenz_name}</dd>{#if z.urheber}<dt>Urheber</dt><dd>{z.urheber}</dd>{/if}</dl>
        <Einbinden wege={[{ titel: "CSS", code: `<link rel="stylesheet" href="${location.origin}${satz.css}">\n${z.einbindung}` }]} />
        <h3>Ausgabe</h3>
        <div class="seg">{#each [["schrift", "WOFF2"], ["svg", "SVG"], ["sprite", "Sprite"]] as const as [wert, titel] (wert)}<button class={{ an: art === wert }} onclick={() => (art = wert)}>{titel}</button>{/each}</div>
        <span class="vor-haupt"><HaltenTaste klasse="kn" titel="{z.name} aus der Icon-Font nehmen: eine Sekunde halten" onausgeloest={() => versuchen(() => entfernen(z.id))}><i class="fa-solid fa-trash"></i><span>Symbol entfernen</span></HaltenTaste></span>
      {/if}
      <button class="haupt" disabled={!satz.zeichen.length} onclick={() => versuchen(() => herunterladen(`/schriftsaetze/${satz.id}/paket?art=${art}`))}><i class="fa-solid fa-hammer"></i>{art === "schrift" ? "Icon-Font bauen" : art === "svg" ? "SVG packen" : "Sprite bauen"}</button>
    </aside>
  </div>
{/if}
