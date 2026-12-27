<script lang="ts">
  import { abfrage, auftraege, auftragAbbrechen, auftragWiederholen, beiAuftrag, dauer, hole, Nachladen, seit, seitenFehler, wann } from "appkern-oberflaeche";
  import type { Auftrag, Seite } from "appkern-oberflaeche";
  import { onMount } from "svelte";
  import { versuchen } from "$lib/aktionen";
  const ZUSTAND: Record<string, [string, string]> = { wartet: ["fa-hourglass-half", "wartet"], laeuft: ["fa-spinner fa-spin", "läuft"], fertig: ["fa-check", "fertig"],
    fehler: ["fa-triangle-exclamation", "Fehler"], abgebrochen: ["fa-ban", "abgebrochen"], unterbrochen: ["fa-pause", "unterbrochen"] };
  let liste = $state<Auftrag[]>([]);
  let gesamt = $state<number | null>(null);
  let laedt = $state(false);
  let fehler = $state("");
  async function mehr() {
    laedt = true; fehler = "";
    try {
      const s = await hole<Seite<Auftrag>>(`/auftraege${abfrage({ grenze: 50, versatz: liste.length })}`);
      liste = [...liste, ...s.eintraege.filter((a) => !liste.some((b) => b.id === a.id))];
      gesamt = s.gesamt;
    } catch (f) { fehler = seitenFehler(f); } finally { laedt = false; }
  }
  onMount(() => { void mehr(); return beiAuftrag((a) => { liste = liste.some((b) => b.id === a.id) ? liste.map((b) => (b.id === a.id ? a : b)) : [a, ...liste]; }); });
</script>

<div class="rollen verw">
  <h2>Aufträge</h2>
  <p class="unter">{auftraege.laufen} laufen, {auftraege.warten} warten</p>
  {#each liste as a (a.id)}
    {const offen = $derived(a.zustand === "laeuft" || a.zustand === "wartet")}
    <div class="zeile"><div><b>{a.titel}</b>
        <span class={["unter", { fehler: a.zustand === "fehler" }]}><i class="fa-solid {ZUSTAND[a.zustand][0]}"></i> {ZUSTAND[a.zustand][1]}, {a.zustand === "laeuft" ? seit(a.begonnen_am) : wann(a.beendet_am ?? a.erstellt_am)}{a.beendet_am ? `, ${dauer(a.begonnen_am, a.beendet_am)}` : ""}</span>
        <span class="unter">{a.fehler ?? a.schritt}{a.zustand === "laeuft" && a.fortschritt !== null ? `, ${Math.round(a.fortschritt * 100)} %` : ""}&nbsp;</span></div>
      <div class="rechts">{#if offen}<button class="kn" disabled={a.abbruch_gewuenscht} onclick={() => versuchen(() => auftragAbbrechen(a.id))}><i class="fa-solid fa-xmark"></i>Abbrechen</button>
        {:else if a.zustand !== "fertig" && a.wiederholbar !== false}<button class="kn" onclick={() => versuchen(() => auftragWiederholen(a.id))}><i class="fa-solid fa-rotate-right"></i>{a.fortsetzbar ? "Fortsetzen" : "Wiederholen"}</button>{/if}</div>
      {#if a.zustand === "laeuft"}<div class="balken"><span style:width="{(a.fortschritt ?? 0) * 100}%"></span></div>{/if}</div>
  {/each}
  {#if gesamt === 0}<p>Noch keine Aufträge</p>{:else}<Nachladen geladen={liste.length} {gesamt} {laedt} {fehler} onmehr={mehr} einheit="Aufträge" />{/if}
</div>
