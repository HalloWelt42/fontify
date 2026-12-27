<script lang="ts">
  import { toasts } from "appkern-oberflaeche";
  const SYMBOL = { info: "fa-circle-info", gut: "fa-circle-check", warn: "fa-triangle-exclamation" } as const;
</script>

<div class="meldungen" role="status" aria-live="polite">
  {#each toasts as t (t.nr)}<div class="meldung {t.art}"><i class="fa-solid {SYMBOL[t.art]}"></i><span>{t.text}</span></div>{/each}
</div>

<style>
  .meldungen { position: fixed; z-index: 60; top: calc(var(--rahmen-kopf-unten) + 8px); right: 14px; display: grid; gap: 6px; justify-items: end; pointer-events: none; }
  .meldung { max-width: min(420px, calc(100vw - 28px)); display: flex; align-items: baseline; gap: 9px; padding: 8px 13px; border-radius: 5px; background: var(--f-kopf); box-shadow: var(--schatten-schwebend); }
  .gut i { color: var(--f-gut); }
  .warn i { color: var(--f-warn); }
</style>
