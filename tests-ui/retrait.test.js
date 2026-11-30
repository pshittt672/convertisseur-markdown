// Tests du retrait d'un document de la liste (le fichier reste sur le disque). Lancer : npm run test:ui
import { test } from "node:test";
import assert from "node:assert/strict";
import { charger, fauxTauri, attendre } from "./outils.js";

const SCRIPTS = ["app-base.js", "app-progression.js", "app-liste.js", "app-detail.js"];
const noms = (d) => [...d.querySelectorAll("#liste .ligne")].map((l) => l.dataset.nom);
const ligne = (d, nom) => d.querySelector(`#liste .ligne[data-nom="${nom}"]`);
const attendreRendu = async (w) => { for (let i = 0; i < 20; i++) await new Promise((r) => w.requestAnimationFrame(r)); };

function entree(nom) {
  return { chemin: `C:\\Cours\\${nom}`, nom, dossier: "C:\\Cours", md_existe: false };
}

async function preparer(reponses = {}) {
  const t = fauxTauri({ convertir: null, lire_debut_md: "", ...reponses });
  const ctx = charger(SCRIPTS, t);
  await ctx.w.Liste.initialiser();
  ctx.w.Liste.ajouter([entree("a.pdf"), entree("b.pdf"), entree("c.pdf")]);
  await attendreRendu(ctx.w);
  return ctx;
}

test("bouton « Retirer de la liste » : la ligne disparaît, aucun fichier n'est touché", async () => {
  const { w, d, tauri } = await preparer();
  const bouton = ligne(d, "b.pdf").querySelector("[data-role=retirer]");
  assert.equal(bouton.getAttribute("aria-label"), "Retirer b.pdf de la liste");
  bouton.click();
  await attendre(5);
  assert.deepEqual(noms(d), ["a.pdf", "c.pdf"]);
  assert.equal(d.querySelector("[data-compte=tous]").textContent, "2");
  assert.equal(tauri.appels.length, 0, "aucune commande envoyée : rien n'est effacé du disque");
  assert.ok(d.getElementById("notifications").textContent.includes("b.pdf retiré de la liste"));
});

test("Annuler remet le document à sa place", async () => {
  const { w, d } = await preparer();
  ligne(d, "b.pdf").querySelector("[data-role=retirer]").click();
  await attendre(5);
  const annuler = [...d.querySelectorAll("#notifications button")].find((b) => b.textContent === "Annuler");
  annuler.click();
  await attendreRendu(w);
  assert.deepEqual(noms(d), ["a.pdf", "b.pdf", "c.pdf"]);
  assert.equal(d.querySelector("[data-compte=tous]").textContent, "3");
});

test("touche Suppr sur une ligne : retrait", async () => {
  const { w, d } = await preparer();
  const a = ligne(d, "a.pdf");
  a.focus();
  a.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Delete", bubbles: true }));
  await attendre(5);
  assert.deepEqual(noms(d), ["b.pdf", "c.pdf"]);
});

test("le dernier document retiré : la liste vide s'affiche de nouveau, et on peut le rajouter", async () => {
  const { w, d } = await preparer();
  for (const n of ["a.pdf", "b.pdf", "c.pdf"]) ligne(d, n).querySelector("[data-role=retirer]").click();
  await attendre(5);
  assert.deepEqual(noms(d), []);
  assert.equal(d.getElementById("vide").hidden, false);
  assert.equal(d.getElementById("btnConvertir").disabled, true);
  w.Liste.ajouter([entree("a.pdf")]);
  await attendreRendu(w);
  assert.deepEqual(noms(d), ["a.pdf"]);
});

test("retirer le document affiché dans le panneau de détail ferme le panneau", async () => {
  const { w, d } = await preparer();
  ligne(d, "a.pdf").click();
  await attendre(20);
  assert.equal(d.getElementById("detail").hidden, false);
  ligne(d, "a.pdf").querySelector("[data-role=retirer]").click();
  assert.equal(w.Detail.courante, null, "le panneau ne désigne plus le document retiré");
  // fermeture animée (ressort) : même attente que les tests du panneau de détail
  for (let i = 0; i < 90 && !d.getElementById("detail").hidden; i++) await new Promise((r) => w.requestAnimationFrame(r));
  assert.equal(d.getElementById("detail").hidden, true);
});

test("pendant une conversion, aucun retrait possible", async () => {
  const { w, d } = await preparer();
  d.getElementById("btnConvertir").click();
  await attendre(5);
  const bouton = ligne(d, "c.pdf").querySelector("[data-role=retirer]");
  assert.equal(bouton.disabled, true);
  bouton.click();
  ligne(d, "c.pdf").dispatchEvent(new w.KeyboardEvent("keydown", { key: "Delete", bubbles: true }));
  await attendre(5);
  assert.deepEqual(noms(d), ["a.pdf", "b.pdf", "c.pdf"]);
});
