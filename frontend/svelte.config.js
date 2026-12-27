import { readFileSync } from "node:fs";
import adapter from "@sveltejs/adapter-static";
import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";

const FASSUNG = JSON.parse(readFileSync(new URL("../version.json", import.meta.url), "utf-8")).version;

// Eine Seite ohne Server-Darstellung: das Backend liefert dist/ aus und gibt für jeden unbekannten Pfad index.html.
export default {
  preprocess: vitePreprocess(),
  kit: {
    adapter: adapter({ pages: "dist", assets: "dist", fallback: "index.html", strict: false }),
    version: { name: FASSUNG },     // steht als %sveltekit.version% in app.html
    appDir: "assets",              // unter diesem Namen lässt das Gerüst den Browser Gebautes dauerhaft behalten
  },
};
