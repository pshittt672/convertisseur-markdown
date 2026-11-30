// Outils des tests de l'interface : charge dist/index.html et les scripts dans jsdom,
// avec une imitation minimale de l'API Tauri (window.__TAURI__).
import { JSDOM } from "jsdom";
import { after } from "node:test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const RACINE = join(dirname(fileURLToPath(import.meta.url)), "..");
export const DIST = join(RACINE, "dist");

export function lire(rel) {
  return readFileSync(join(DIST, rel), "utf-8");
}

/** Imitation de Tauri : enregistre les appels pour que les tests les vérifient. */
export function fauxTauri(reponses = {}) {
  const appels = [];
  const ecouteurs = {};
  let pleinEcran = false;
  const fenetre = {
    titre: "",
    async setTitle(t) { this.titre = t; },
    async setFullscreen(v) { pleinEcran = v; },
    async isFullscreen() { return pleinEcran; },
  };
  return {
    appels,
    ecouteurs,
    fenetre,
    api: {
      core: {
        async invoke(cmd, args) {
          appels.push({ cmd, args });
          const r = reponses[cmd];
          if (r instanceof Error) throw r.message;
          return typeof r === "function" ? r(args) : r;
        },
      },
      event: {
        async listen(nom, rappel) {
          (ecouteurs[nom] ||= []).push(rappel);
          return () => {};
        },
      },
      app: { async getVersion() { return reponses.version ?? "1.0.3"; } },
      window: { getCurrentWindow: () => fenetre },
      dialog: { async open() { return reponses.dialogue ?? null; } },
    },
    emettre(nom, charge) {
      for (const r of ecouteurs[nom] || []) r({ payload: charge });
    },
  };
}

// Fenêtres simulées fermées à la fin de chaque fichier de test : leurs minuteries (jauge de progression)
// empêcheraient sinon Node de se terminer.
const ouvertes = [];
after(() => { for (const dom of ouvertes.splice(0)) dom.window.close(); });

/** Charge la page et les scripts demandés ; `alert/confirm/prompt` lèvent une erreur et sont tracés. */
export function charger(scripts, tauri = fauxTauri()) {
  const dom = new JSDOM(lire("index.html"), { runScripts: "outside-only", pretendToBeVisual: true });
  ouvertes.push(dom);
  const w = dom.window;
  w.__TAURI__ = tauri.api;
  w.__fenetresNatives = [];
  for (const nom of ["alert", "confirm", "prompt"]) {
    w[nom] = () => { w.__fenetresNatives.push(nom); throw new Error(`fenêtre native interdite : ${nom}`); };
  }
  w.matchMedia = w.matchMedia || ((q) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} }));
  for (const s of scripts) w.eval(lire(s));
  return { dom, w, d: w.document, tauri };
}

export const attendre = (ms = 0) => new Promise((r) => setTimeout(r, ms));
