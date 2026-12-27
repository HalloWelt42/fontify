<script lang="ts">
  import { abfrage, hole, Nachladen, seitenFehler, wann, type ProtokollEintrag, type Seite } from "appkern-oberflaeche";
  const STUFEN = [["", "Alle"], ["info", "Info"], ["warnung", "Warnung"], ["fehler", "Fehler"]];
  const SYMBOL: Record<string, string> = { info: "fa-circle-info", warnung: "fa-triangle-exclamation warnung", fehler: "fa-circle-xmark fehler" };
  let stufe = $state(""), suche = $state(""), fehler = $state("");
  let liste = $state.raw<ProtokollEintrag[]>([]);
  let gesamt = $state<number | null>(null);
  let laedt = $state(false);
  let nummer = 0;
  let takt: ReturnType<typeof setTimeout>;
  async function holen(neu = false) {
    const n = ++nummer;
    laedt = true; fehler = "";
    try {
      const s = await hole<Seite<ProtokollEintrag>>(`/protokoll${abfrage({ grenze: 100, versatz: neu ? 0 : liste.length, stufe, suche: suche.trim() })}`);
      if (n === nummer) { liste = neu ? s.eintraege : [...liste, ...s.eintraege]; gesamt = s.gesamt; }
    } catch (f) { if (n === nummer) fehler = seitenFehler(f); } finally { if (n === nummer) laedt = false; }
  }
  void holen(true);
</script>

<div class="wz"><div class="seg">{#each STUFEN as [wert, titel] (wert)}<button class={{ an: stufe === wert }} onclick={() => { stufe = wert; void holen(true); }}>{titel}</button>{/each}</div>
  <label class="feld"><input name="protokollsuche" placeholder="Protokoll durchsuchen" bind:value={suche} oninput={() => { clearTimeout(takt); takt = setTimeout(() => holen(true), 250); }} /></label></div>
<div class="rollen verw">
  {#each liste as e (e.id)}
    <div class="zeile"><div><span><i class="fa-solid {SYMBOL[e.stufe]}"></i> {e.text || e.bezug_name || "Ereignis"}</span>{#if e.text && e.bezug_name}<span class="unter">{e.bezug_name}</span>{/if}</div><span class="unter">{wann(e.zeit)}</span></div>
  {/each}
  {#if gesamt === 0}<p>Keine Einträge</p>{:else}<Nachladen geladen={liste.length} {gesamt} {laedt} {fehler} onmehr={() => holen()} einheit="Einträge" />{/if}
</div>
