// Tests de la liste, des filtres et de la conversion (tâche 9). Lancer : npm run test:ui
import { test } from "node:test";
import assert from "node:assert/strict";
import { charger, fauxTauri, attendre } from "./outils.js";

const SCRIPTS = ["app-base.js", "app-liste.js"];

function entree(nom, md_existe = false) {
  return { chemin: `C:\\Cours\\${nom}`, nom, dossier: "C:\\Cours", md_existe };
}
function ligneMoteur(nom, statut, alertes = [], extra = {}) {
  return JSON.stringify({ source: `C:\\Cours\\${nom}`, cible: `C:\\Cours\\${nom.replace(/\.\w+$/, ".md")}`,
    statut, methode: "markitdown", avertissement: null, erreur: null, alertes, ...extra });
}
const ALERTE = [{ code: "images", message: "3 images non converties", detail: null }];
const brut = (x) => JSON.parse(JSON.stringify(x)); // objets créés dans jsdom -> objets Node
const lignes = (d) => [...d.querySelectorAll("#liste .ligne")];
const attendreRendu = async (w) => { for (let i = 0; i < 80; i++) await new Promise((r) => w.requestAnimationFrame(r)); };

test("ajout sans doublon", async () => {
  const { w, d } = charger(SCRIPTS);
  w.Liste.ajouter([entree("a.pdf"), entree("b.docx")]);
  w.Liste.ajouter([entree("a.pdf"), { ...entree("A.PDF") }]);
  await attendreRendu(w);
  assert.equal(lignes(d).length, 2);
  assert.equal(d.getElementById("vide").hidden, true);
});

test("« À revoir » coché d'office, « Correct » non coché", async () => {
  const { w, d } = charger(SCRIPTS);
  w.Liste.ajouter([entree("a.pdf"), entree("b.pdf")]);
  w.Liste.appliquerLigne(ligneMoteur("a.pdf", "ok", ALERTE));
  w.Liste.appliquerLigne(ligneMoteur("b.pdf", "ok", []));
  await attendreRendu(w);
  assert.deepEqual(brut(w.Liste.cochees()), ["C:\\Cours\\a.md"]);
  const [a, b] = lignes(d);
  assert.equal(a.dataset.etat, "a_revoir");
  assert.ok(a.textContent.includes("3 images non converties"));
  assert.equal(b.dataset.etat, "correct");
  assert.ok(d.getElementById("resumeCoches").textContent.includes("1 fichier coché"));
  assert.equal(d.getElementById("btnRelire").disabled, false);
});

test(".md existant : non coché mais alertes affichées", async () => {
  const { w, d } = charger(SCRIPTS);
  w.Liste.ajouter([entree("a.pdf", true)]);
  w.Liste.appliquerLigne(ligneMoteur("a.pdf", "existant", ALERTE));
  await attendreRendu(w);
  const [a] = lignes(d);
  assert.equal(a.dataset.etat, "existant");
  assert.ok(a.textContent.includes("3 images non converties"));
  assert.deepEqual(brut(w.Liste.cochees()), []);
});

test("échec : message d'erreur affiché", async () => {
  const { w, d } = charger(SCRIPTS);
  w.Liste.ajouter([entree("a.pdf")]);
  w.Liste.appliquerLigne(ligneMoteur("a.pdf", "echec", [], { erreur: "PDF protégé par mot de passe" }));
  await attendreRendu(w);
  assert.equal(lignes(d)[0].dataset.etat, "echec");
  assert.ok(lignes(d)[0].textContent.includes("PDF protégé par mot de passe"));
});

test("compteurs et filtres", async () => {
  const { w, d } = charger(SCRIPTS);
  w.Liste.ajouter([entree("a.pdf"), entree("b.pdf"), entree("c.pdf")]);
  w.Liste.appliquerLigne(ligneMoteur("a.pdf", "ok", ALERTE));
  w.Liste.appliquerLigne(ligneMoteur("b.pdf", "ok", []));
  await attendreRendu(w);
  const compte = (f) => d.querySelector(`[data-compte=${f}]`).textContent;
  assert.deepEqual([compte("tous"), compte("a_revoir"), compte("corrects"), compte("en_cours")], ["3", "1", "1", "0"]);
  w.Liste.filtrer("a_revoir");
  assert.deepEqual(lignes(d).filter((l) => !l.hidden).map((l) => l.dataset.nom), ["a.pdf"]);
  assert.equal(d.querySelector("[data-filtre=a_revoir]").getAttribute("aria-pressed"), "true");
  w.Liste.filtrer("tous");
  assert.equal(lignes(d).filter((l) => !l.hidden).length, 3);
});

test("nom piégé affiché sans être interprété", async () => {
  const { w, d } = charger(SCRIPTS);
  const nom = `<img src=x onerror="window.pirate=1">.pdf`;
  w.Liste.ajouter([entree(nom)]);
  await attendreRendu(w);
  assert.equal(d.querySelector("#liste img"), null);
  assert.ok(lignes(d)[0].textContent.includes(nom));
  assert.equal(w.pirate, undefined);
});

test("10 000 entrées : rendu progressif", async () => {
  const { w, d } = charger(SCRIPTS);
  const beaucoup = Array.from({ length: 10000 }, (_, i) => entree(`doc-${i}.pdf`));
  w.Liste.ajouter(beaucoup);
  const tout_de_suite = lignes(d).length;
  assert.ok(tout_de_suite > 0 && tout_de_suite < 10000, `rendu immédiat : ${tout_de_suite}`);
  for (let i = 0; i < 400 && lignes(d).length < 10000; i++) await new Promise((r) => w.requestAnimationFrame(r));
  assert.equal(lignes(d).length, 10000);
});

test("10 000 diagnostics appliqués en une fois : rapide", async () => {
  const { w, d } = charger(SCRIPTS);
  const beaucoup = Array.from({ length: 10000 }, (_, i) => entree(`doc-${i}.pdf`, true));
  w.Liste.ajouter(beaucoup);
  const resultats = beaucoup.map((e) => ({ cible: e.chemin.replace(/\.pdf$/, ".md"), alertes: [] }));
  const debut = Date.now();
  w.Liste.appliquerDiagnostics(resultats, "existant");
  const duree = Date.now() - debut;
  assert.ok(duree < 1500, `durée : ${duree} ms`);
  assert.equal(d.querySelector("[data-compte=corrects]").textContent, "10000");
});

test("conversion : bouton désactivé pendant, lignes mises à jour, réactivé à la fin", async () => {
  const t = fauxTauri({ convertir: null });
  const { w, d } = charger(SCRIPTS, t);
  await w.Liste.initialiser();
  w.Liste.ajouter([entree("a.pdf"), entree("b.pdf")]);
  await attendreRendu(w);
  const bouton = d.getElementById("btnConvertir");
  assert.equal(bouton.disabled, false);
  bouton.click();
  await attendre(5);
  const appel = t.appels.find((a) => a.cmd === "convertir");
  assert.deepEqual(brut(appel.args), { chemins: ["C:\\Cours\\a.pdf", "C:\\Cours\\b.pdf"], forcer: false });
  assert.equal(bouton.disabled, true);
  assert.equal(d.getElementById("btnArreter").hidden, false);
  assert.deepEqual(lignes(d).map((l) => l.dataset.etat), ["en_cours", "en_attente"],
    "le premier document est en cours, le suivant attend son tour");
  t.emettre("conversion", ligneMoteur("a.pdf", "ok", []));
  t.emettre("conversion-fin", { annulee: true });
  await attendreRendu(w);
  assert.equal(lignes(d)[0].dataset.etat, "correct");
  assert.equal(lignes(d)[1].dataset.etat, "ajoute", "fichier non traité après arrêt : revient à « ajouté »");
  assert.equal(bouton.disabled, false);
  assert.equal(d.getElementById("btnArreter").hidden, true);
});

test("ajouter un dossier : appelle lister_entrees avec la case Sous-dossiers", async () => {
  const t = fauxTauri({ dialogue: "C:\\Cours", lister_entrees: [entree("a.pdf")], ecrire_reglages: null });
  const { w, d } = charger(SCRIPTS, t);
  await w.Liste.initialiser();
  d.getElementById("caseSousDossiers").checked = false;
  d.getElementById("btnAjouterDossier").click();
  await attendre(20);
  const appel = t.appels.find((a) => a.cmd === "lister_entrees");
  assert.deepEqual(brut(appel.args), { chemins: ["C:\\Cours"], recursif: false });
  await attendreRendu(w);
  assert.equal(lignes(d).length, 1);
});
