<script lang="ts">
  let { titel, wert, von, bis, schritt = 1, stellen = 0, gesperrt = false, onwert }: {
    titel: string; wert: number; von: number; bis: number; schritt?: number; stellen?: number; gesperrt?: boolean; onwert: (w: number) => void;
  } = $props();
  const anteil = $derived(`${(100 * (Math.min(bis, Math.max(von, wert)) - von)) / (bis - von)}%`);
</script>

<label class="rg">{titel}<input type="range" name={titel.toLowerCase()} min={von} max={bis} step={schritt} value={wert} disabled={gesperrt} style:--anteil={anteil}
  oninput={(e) => onwert(e.currentTarget.valueAsNumber)} /><b>{wert.toLocaleString("de-DE", { minimumFractionDigits: stellen, maximumFractionDigits: stellen })}</b></label>
