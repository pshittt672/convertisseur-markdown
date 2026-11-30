// Tests du panneau de détail et du ressort (tâche 10). Lancer : npm run test:ui
import { test } from "node:test";
import assert from "node:assert/strict";
import { charger, fauxTauri, attendre } from "./outils.js";

const SCRIPTS = ["app-base.js", "app-liste.js", "app-detail.js"];
const brut = (x) => JSON.parse(JSON.stringify(x));
const image = (w) => new Promise((r) => w.requestAnimationFrame(r));

function preparer(reponses = {}, reduit = false) {
  const t = fauxTauri({ convertir: null, lire_debut_md: "# Titre\n\nTexte.", ...reponses });
  const ctx = charger(SCRIPTS, t);
  if (reduit) ctx.w.matchMedia = (q) => ({ matches: q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {} });
  ctx.w.Liste.ajouter([{ chemin: "C:\\Cours\\a.pdf", nom: "a.pdf", dossier: "C:\\Cours", md_existe: false }]);
  ctx.w.Liste.appliquerLigne(JSON.stringify({ source: "C:\\Cours\\a.pdf", cible: "C:\\Cours\\a.md", statut: "ok",
    methode: "markitdown + cadres", avertissement: null, erreur: null,
    alertes: [{ code: "images", message: "3 images non converties", detail: null }] }));
  return ctx;
}

test("clic sur une ligne : panneau avec alertes, méthode et aperçu", async () => {
  const { w, d, tauri } = preparer();
  d.querySelector("#liste .ligne").click();
  await attendre(10);
  const panneau = d.getElementById("detail");
  assert.equal(panneau.hidden, false);
  assert.ok(panneau.textContent.includes("a.pdf"));
  assert.ok(panneau.textContent.includes("3 images non converties"));
  assert.ok(panneau.textContent.includes("markitdown + cadres"));
  assert.ok(panneau.querySelector("pre").textContent.includes("# Titre"));
  assert.deepEqual(brut(tauri.appels.find((a) => a.cmd === "lire_debut_md").args), { chemin: "C:\\Cours\\a.md" });
});

test("aperçu affiché sans être interprété", async () => {
  const { w, d } = preparer({ lire_debut_md: "<script>window.pirate=1</script><img src=x>" });
  d.querySelector("#liste .ligne").click();
  await attendre(10);
  assert.equal(d.querySelector("#detail script, #detail img"), null);
  assert.ok(d.querySelector("#detail pre").textContent.includes("<script>"));
  assert.equal(w.pirate, undefined);
});

test("reconvertir demande une confirmation (refus : rien n'est lancé)", async () => {
  const { w, d, tauri } = preparer();
  d.querySelector("#liste .ligne").click();
  await attendre(10);
  d.querySelector("#detail [data-role=reconvertir]").click();
  const dlg = d.querySelector("[role=dialog]");
  assert.ok(dlg.textContent.includes("peut-être corrigé à la main"));
  [...dlg.querySelectorAll("button")].find((b) => b.textContent === "Annuler").click();
  await attendre(5);
  assert.equal(tauri.appels.filter((a) => a.cmd === "convertir").length, 0);
  d.querySelector("#detail [data-role=reconvertir]").click();
  d.querySelector("[role=dialog] [data-role=ok]").click();
  await attendre(10);
  const appel = tauri.appels.find((a) => a.cmd === "convertir");
  assert.deepEqual(brut(appel.args), { chemins: ["C:\\Cours\\a.pdf"], forcer: true });
});

test("Échap ferme le panneau", async () => {
  const { w, d } = preparer();
  d.querySelector("#liste .ligne").click();
  await attendre(10);
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  for (let i = 0; i < 90 && !d.getElementById("detail").hidden; i++) await image(w);
  assert.equal(d.getElementById("detail").hidden, true);
});

test("ressort interruptible : repart de la position affichée", async () => {
  const { w, d } = preparer();
  const el = d.createElement("div");
  d.body.append(el);
  w.Detail.animerRessort(el, { de: 360, vers: 0 });
  for (let i = 0; i < 4; i++) await image(w);
  const milieu = el.__ressort.valeur;
  assert.ok(milieu > 5 && milieu < 355, `position intermédiaire : ${milieu}`);
  const retour = w.Detail.animerRessort(el, { de: 0, vers: 360 });
  await image(w);
  assert.ok(Math.abs(el.__ressort.valeur - milieu) < 60, `pas de saut : ${milieu} -> ${el.__ressort.valeur}`);
  await retour;
  assert.equal(el.__ressort.valeur, 360);
});

test("mouvement réduit : fondu sans déplacement", async () => {
  const { w, d } = preparer({}, true);
  d.querySelector("#liste .ligne").click();
  await attendre(10);
  const panneau = d.getElementById("detail");
  assert.equal(panneau.hidden, false);
  assert.ok(!/translate/.test(panneau.style.transform), panneau.style.transform);
});
