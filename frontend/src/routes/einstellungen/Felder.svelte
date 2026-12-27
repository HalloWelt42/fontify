<script lang="ts">
  // Eine Gruppe der Einstellungen als Formular; gespeichert wird erst mit der Leiste unten.
  import { Auswahl, einstellungen, einstellungenSpeichern, einstellungenVerwerfen, einstellungsAngebot, einstellungSetzen, einstellungsWert, toast, type Feld } from "appkern-oberflaeche";
  import { versuchen } from "$lib/aktionen";
  let { gruppe }: { gruppe: string } = $props();
  const felder = $derived(einstellungen.felder.filter((f) => (f.gruppe ?? "Allgemein") === gruppe));
  const geaendert = $derived(Object.keys(einstellungen.entwurf).length);
  let angebote = $state<Record<string, { wert: string; titel: string }[]>>({});
  $effect(() => {
    for (const f of felder) if (f.angebot && !(f.name in angebote)) {
      angebote[f.name] = [];
      einstellungsAngebot(f.name).then((a) => (angebote[f.name] = a.optionen), () => {});
    }
  });
  function optionen(f: Feld) {
    const liste = f.angebot ? [...(angebote[f.name] ?? [])] : f.optionen.map((o) => ({ wert: o, titel: f.beschriftungen[o] ?? o }));
    const jetzt = String(einstellungsWert(f.name) ?? "");
    return liste.some((o) => o.wert === jetzt) ? liste : [{ wert: jetzt, titel: jetzt || "Keine" }, ...liste];
  }
  const liste = (text: string) => text.split(",").map((x) => x.trim()).filter(Boolean);
</script>

<div class="rollen verw">
  <h2>{gruppe}</h2>
  {#each felder as f (f.name)}
    {const wert = $derived(einstellungsWert(f.name))}
    {const fest = $derived(f.herkunft === "fest")}
    <div class="zeile"><div><b>{f.titel}</b><span class="unter">{f.beschreibung}{fest ? " Vom Ausrollen gesetzt." : ""}</span></div>
      <div class="rechts">
        {#if f.art === "schalter"}<div class="seg">{#each [[true, "An"], [false, "Aus"]] as const as [w, t] (t)}<button class={{ an: !!wert === w }} disabled={fest} onclick={() => einstellungSetzen(f.name, w)}>{t}</button>{/each}</div>
        {:else if f.art === "auswahl" || (f.angebot && f.art === "text")}<Auswahl titel={f.titel} wert={String(wert ?? "")} optionen={optionen(f)} onwahl={(w) => { if (!fest) einstellungSetzen(f.name, w); }} />
        {:else if f.art === "zahl"}<label class="feld kurz"><input type="number" name={f.name} aria-label={f.titel} value={wert as number} min={f.kleinste} max={f.groesste} step={f.schritt ?? "any"} disabled={fest} oninput={(e) => { if (e.currentTarget.value) einstellungSetzen(f.name, e.currentTarget.valueAsNumber); }} />{f.einheit}</label>
        {:else if f.art === "geheimnis"}<label class="feld"><input type="password" name={f.name} aria-label={f.titel} autocomplete="off" disabled={fest} placeholder={f.gesetzt ? "gesetzt" : "nicht gesetzt"} value={f.name in einstellungen.entwurf ? String(wert) : ""} oninput={(e) => einstellungSetzen(f.name, e.currentTarget.value)} /></label>
        {:else if f.art === "liste"}<label class="feld"><input name={f.name} aria-label={f.titel} disabled={fest} value={((wert as string[]) ?? []).join(", ")} onchange={(e) => einstellungSetzen(f.name, liste(e.currentTarget.value))} /></label>
        {:else if f.art === "wert"}<span>{String(wert ?? "")}</span>
        {:else}<label class="feld"><input name={f.name} aria-label={f.titel} disabled={fest} value={String(wert ?? "")} oninput={(e) => einstellungSetzen(f.name, e.currentTarget.value)} /></label>{/if}
      </div></div>
  {/each}
</div>
{#if geaendert}
  <div class="speichern"><span class="unter">{geaendert} geändert</span><button class="kn" onclick={einstellungenVerwerfen}>Verwerfen</button>
    <button class="haupt" onclick={() => versuchen(async () => toast(`${await einstellungenSpeichern()} gespeichert`, "gut"))}><i class="fa-solid fa-check"></i>Speichern</button></div>
{/if}
