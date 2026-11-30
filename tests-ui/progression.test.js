// Tests de la jauge de progression (conversion et relecture). Lancer : npm run test:ui
import { test } from "node:test";
import assert from "node:assert/strict";
import { charger, fauxTauri, attendre } from "./outils.js";

const BASE = ["app-base.js", "app-progression.js"];
const LISTE = [...BASE, "app-liste.js"];
const RELECTURE = [...LISTE, "app-detail.js", "app-relecture.js"];
const lignes = (d) => [...d.querySelectorAll("#liste .ligne")];
const etatDe = (d, nom) => d.querySelector(`#liste .ligne[data-nom="${nom}"]`).dataset.etat;
const pastilleDe = (d, nom) => d.querySelector(`#liste .ligne[data-nom="${nom}"] .pastille`).textContent;
const attendreRendu = async (w) => { for (let i = 0; i < 20; i++) await new Promise((r) => w.requestAnimationFrame(r)); };

function entree(nom) {
  return { chemin: `C:\\Cours\\${nom}`, nom, dossier: "C:\\Cours", md_existe: false };
}
function ligneMoteur(nom, statut = "ok") {
  return JSON.stringify({ source: `C:\\Cours\\${nom}`, cible: `C:\\Cours\\${nom.replace(/\.\w+$/, ".md")}`,
    statut, methode: "markitdown", avertissement: null, erreur: null, alertes: [] });
}

// ------------------------------------------------------------------ calculs
test("durées lisibles", () => {
  const { w } = charger(BASE);
  const P = w.Progression;
  assert.equal(P.duree(4_000), "moins de 5 s");
  assert.equal(P.duree(45_000), "45 s");
  assert.equal(P.duree(125_000), "2 min");
  assert.equal(P.duree(3_900_000), "1 h 05");
});

test("texte : estimation après le premier document, jamais avant", () => {
  const { w } = charger(BASE);
  const P = w.Progression;
  assert.equal(P.texte({ titre: "Conversion", total: 20, faits: 0, fraction: 0, ecouleMs: 0 }),
    "Conversion : 0 sur 20 documents · estimation…");
  assert.equal(P.texte({ titre: "Conversion", total: 20, faits: 5, fraction: 0.25, ecouleMs: 60_000 }),
    "Conversion : 5 sur 20 documents · environ 3 min restantes");
  assert.equal(P.texte({ titre: "Conversion", total: 1, faits: 0, fraction: 0, ecouleMs: 0 }),
    "Conversion : 0 sur 1 document · estimation…");
  // fin imminente et tout début : tournures naturelles, jamais « environ moins de 5 s »
  assert.equal(P.texte({ titre: "Conversion", total: 6, faits: 5, fraction: 5 / 6, ecouleMs: 10_000 }),
    "Conversion : 5 sur 6 documents · quelques secondes restantes");
  assert.equal(P.texte({ titre: "Relecture", total: 2, faits: 0, fraction: 0, ecouleMs: 2_000, afficherEcoule: true }),
    "Relecture : 0 sur 2 documents · quelques secondes écoulées · estimation…");
});

test("texte de relecture : temps écoulé affiché", () => {
  const { w } = charger(BASE);
  const t = w.Progression.texte({ titre: "Relecture", total: 12, faits: 4, fraction: 0.4, ecouleMs: 360_000,
    afficherEcoule: true, unite: "traités" });
  assert.equal(t, "Relecture : 4 sur 12 documents traités · 6 min écoulées · environ 9 min restantes");
});

test("jauge : visible, accessible, cachée à la fin", () => {
  const { w, d } = charger(BASE);
  const P = w.Progression;
  const zone = d.getElementById("progression");
  assert.equal(zone.hidden, true);
  P.demarrer({ titre: "Conversion", total: 4 });
  assert.equal(zone.hidden, false);
  P.avancer({ faits: 1, fraction: 0.25 });
  const jauge = zone.querySelector("[role=progressbar]");
  assert.equal(jauge.getAttribute("aria-valuenow"), "25");
  assert.ok(jauge.getAttribute("aria-valuetext").startsWith("Conversion : 1 sur 4 documents"));
  assert.ok(zone.textContent.includes("1 sur 4"));
  P.terminer();
  assert.equal(zone.hidden, true);
});

// ------------------------------------------------------------------ conversion
test("conversion : un seul document « En cours », les autres « En attente », jauge qui avance", async () => {
  const t = fauxTauri({ convertir: null });
  const { w, d } = charger(LISTE, t);
  await w.Liste.initialiser();
  w.Liste.ajouter([entree("a.pdf"), entree("b.pdf"), entree("c.pdf")]);
  await attendreRendu(w);
  d.getElementById("btnConvertir").click();
  await attendre(5);
  assert.deepEqual(lignes(d).map((l) => l.dataset.etat), ["en_cours", "en_attente", "en_attente"]);
  assert.equal(pastilleDe(d, "b.pdf"), "En attente");
  assert.equal(d.querySelectorAll("#liste .barre").length, 1, "une seule barre animée : le document en cours");
  const jauge = d.querySelector("#progression [role=progressbar]");
  assert.equal(d.getElementById("progression").hidden, false);
  assert.equal(jauge.getAttribute("aria-valuenow"), "0");
  t.emettre("conversion", ligneMoteur("a.pdf"));
  await attendreRendu(w);
  assert.deepEqual(lignes(d).map((l) => l.dataset.etat), ["correct", "en_cours", "en_attente"]);
  assert.equal(jauge.getAttribute("aria-valuenow"), "33");
  assert.ok(d.getElementById("progression").textContent.includes("1 sur 3"));
  t.emettre("conversion-fin", { annulee: true });
  await attendreRendu(w);
  assert.deepEqual(lignes(d).map((l) => l.dataset.etat), ["correct", "ajoute", "ajoute"]);
  assert.equal(d.getElementById("progression").hidden, true);
});

test("compteur « En cours » : documents en attente compris", async () => {
  const t = fauxTauri({ convertir: null });
  const { w, d } = charger(LISTE, t);
  await w.Liste.initialiser();
  w.Liste.ajouter([entree("a.pdf"), entree("b.pdf")]);
  d.getElementById("btnConvertir").click();
  await attendre(5);
  assert.equal(d.querySelector("[data-compte=en_cours]").textContent, "2");
});

// ------------------------------------------------------------------ relecture
async function preparerRelecture() {
  const t = fauxTauri({ claude_etat: { present: true, version: "2.1", git_present: true }, relire: null,
    diagnostiquer: (a) => a.mds.map((c) => ({ cible: c, alertes: [] })) });
  const ctx = charger(RELECTURE, t);
  await ctx.w.Liste.initialiser();
  await ctx.w.Relecture.initialiser();
  ctx.w.Liste.ajouter([entree("a.pdf"), entree("b.pdf")]);
  for (const n of ["a", "b"]) {
    ctx.w.Liste.appliquerLigne(JSON.stringify({ source: `C:\\Cours\\${n}.pdf`, cible: `C:\\Cours\\${n}.md`,
      statut: "ok", methode: "markitdown", avertissement: null, erreur: null,
      alertes: [{ code: "sans_titre", message: "Aucun titre détecté", detail: null }] }));
  }
  ctx.d.getElementById("btnRelire").click();
  await attendre(5);
  const dlg = ctx.d.querySelector("[role=dialog]");
  const c = dlg.querySelector("input[type=checkbox]");
  c.checked = true;
  c.dispatchEvent(new ctx.w.Event("change"));
  dlg.querySelector("[data-role=ok]").click();
  await attendre(10);
  return ctx;
}
const outil = (nom, chemin) => JSON.stringify({ type: "assistant",
  message: { content: [{ type: "tool_use", name: nom, input: { file_path: chemin } }] } });
const TRAVAIL = "C:\\Users\\x\\AppData\\Local\\Temp\\convertisseur-markdown-relecture-1-2\\travail";

test("relecture : en attente, puis lu et modifié fichier par fichier, jauge qui avance", async () => {
  const { w, d, tauri } = await preparerRelecture();
  assert.equal(etatDe(d, "a.pdf"), "relecture_attente");
  assert.equal(pastilleDe(d, "a.pdf"), "En attente");
  const zone = d.getElementById("progression");
  const jauge = zone.querySelector("[role=progressbar]");
  assert.equal(zone.hidden, false);
  assert.ok(d.getElementById("progressionTexte").textContent.startsWith("Relecture : 0 sur 2 documents"));

  tauri.emettre("relecture-dossier-debut", { fichiers: ["C:\\Cours\\a.md", "C:\\Cours\\b.md"] });
  await attendre(5);
  assert.equal(pastilleDe(d, "a.pdf"), "Relecture…");
  const debut = Number(jauge.getAttribute("aria-valuenow"));

  tauri.emettre("relecture", outil("Read", `${TRAVAIL}\\001-a.md`));
  await attendre(5);
  assert.equal(etatDe(d, "a.pdf"), "relecture_lu");
  assert.equal(pastilleDe(d, "a.pdf"), "Lu par Claude");
  assert.equal(etatDe(d, "b.pdf"), "relecture", "b n'a pas encore été ouvert");
  const apresLecture = Number(jauge.getAttribute("aria-valuenow"));
  assert.ok(apresLecture > debut, `${apresLecture} > ${debut}`);

  tauri.emettre("relecture", outil("Edit", `${TRAVAIL}\\001-a.md`));
  await attendre(5);
  assert.equal(etatDe(d, "a.pdf"), "relecture_modifie");
  assert.equal(pastilleDe(d, "a.pdf"), "Modifié par Claude");
  assert.ok(Number(jauge.getAttribute("aria-valuenow")) > apresLecture);
  assert.ok(zone.textContent.includes("1 sur 2 documents traités"));

  // la lecture d'un fichier de l'original préparé ne change l'état d'aucun .md
  tauri.emettre("relecture", outil("Read", "C:\\T\\original\\002-b\\texte.txt"));
  await attendre(5);
  assert.equal(etatDe(d, "b.pdf"), "relecture");

  tauri.emettre("relecture-dossier-fin", { fichiers: ["C:\\Cours\\a.md", "C:\\Cours\\b.md"], modifies: ["C:\\Cours\\a.md"] });
  await attendre(20);
  assert.equal(etatDe(d, "a.pdf"), "relu");
  assert.equal(jauge.getAttribute("aria-valuenow"), "100");
  tauri.emettre("relecture-fin", { annulee: false });
  await attendre(5);
  assert.equal(zone.hidden, true);
});

test("relecture arrêtée : états d'origine rétablis, jauge cachée", async () => {
  const { d, tauri } = await preparerRelecture();
  tauri.emettre("relecture-dossier-debut", { fichiers: ["C:\\Cours\\a.md", "C:\\Cours\\b.md"] });
  tauri.emettre("relecture", outil("Edit", `${TRAVAIL}\\002-b.md`));
  await attendre(5);
  tauri.emettre("relecture-fin", { annulee: true });
  await attendre(5);
  assert.equal(etatDe(d, "a.pdf"), "a_revoir");
  assert.equal(etatDe(d, "b.pdf"), "a_revoir");
  assert.equal(d.getElementById("progression").hidden, true);
});
