import { readFileSync } from "node:fs";
import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vite";

// Fassung der gebauten Oberfläche (aus version.json): eingebaut ins Skript und (svelte.config.js) als Meta in die Startseite.
// Der Server meldet die der ausgelieferten Startseite; weicht sie ab, lädt ein offener Tab von selbst neu.
const FASSUNG = JSON.parse(readFileSync(new URL("../version.json", import.meta.url), "utf-8")).version as string;

// Beim Entwickeln leitet Vite /api ans Backend; im Betrieb liefert das Backend die gebaute Oberfläche selbst aus.
export default defineConfig({
  plugins: [sveltekit()],
  define: { __APP_FASSUNG__: JSON.stringify(FASSUNG) },
  // Die Oberfläche des Appkerns kommt als Svelte-Quelltext mit TypeScript; Vite bündelt sie nicht vor, sie wird wie
  // eigener Code übersetzt (sonst scheitert das Vorbündeln an den .svelte.ts-Dateien)
  optimizeDeps: { exclude: ["appkern-oberflaeche"] },
  server: {
    port: 9767,
    strictPort: true,
    proxy: Object.fromEntries(["/api", "/css", "/datei", "/web", "/vorschau", "/lizenz", "/lizenztext", "/symbol/", "/iconfont"].map(
      (weg) => [weg, { target: "http://127.0.0.1:8767", changeOrigin: false }])),
  },
});
