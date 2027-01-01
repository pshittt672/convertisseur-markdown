// Tests de la relecture par Claude Code (tâche 11). Lancer : npm run test:ui
import { test } from "node:test";
import assert from "node:assert/strict";
import { charger, fauxTauri, attendre } from "./outils.js";

const SCRIPTS = ["app-base.js", "app-liste.js", "app-detail.js", "app-relecture.js"];
const brut = (x) => JSON.parse(JSON.stringify(x));
const ALERTE = [{ code: "sans_titre", message: "Aucun titre détecté", detail: null }];

async function preparer(reponses = {}) {
  const t = fauxTauri({ claude_etat: { present: true, version: "2.1", git_present: true }, relire: null,
    lire_debut_md: "# T", diagnostiquer: [{ cible: "C:\\Cours\\a.md", alertes: [] }], ...reponses });
  const ctx = charger(SCRIPTS, t);
  await ctx.w.Liste.initialiser();
  await ctx.w.Relecture.initialiser();
  ctx.w.Liste.ajouter([{ chemin: "C:\\Cours\\a.pdf", nom: "a.pdf", dossier: "C:\\Cours", md_existe: false },
                       { chemin: "C:\\Cours\\b.pdf", nom: "b.pdf", dossier: "C:\\Cours", md_existe: false }]);
  for (const n of ["a", "b"]) {
    ctx.w.Liste.appliquerLigne(JSON.stringify({ source: `C:\\Cours\\${n}.pdf`, cible: `C:\\Cours\\${n}.md`,
      statut: "ok", methode: "markitdown", avertissement: null, erreur: null, alertes: n === "a" ? ALERTE : [] }));
  }
  return ctx;
}
const etatDe = (d, nom) => d.querySelector(`#liste .ligne[data-nom="${nom}"]`).dataset.etat;
const cliquerRelire = (d) => d.getElementById("btnRelire").click();

test("confirmation « Je comprends » demandée à chaque relecture", async () => {
  const { w, d, tauri } = await preparer();
  for (let i = 0; i < 2; i++) {
    cliquerRelire(d);
    await attendre(5);
    const dlg = d.querySelector("[role=dialog]");
    assert.ok(dlg, `fenêtre de confirmation n° ${i + 1}`);
    assert.ok(dlg.textContent.includes("Anthropic"));
    assert.ok(dlg.textContent.includes("C:\\Cours\\a.md"));
    assert.equal(dlg.querySelector("[data-role=ok]").disabled, true);
    [...dlg.querySelectorAll("button")].find((b) => b.textContent === "Annuler").click();
    await attendre(5);
  }
  assert.equal(tauri.appels.filter((a) => a.cmd === "relire").length, 0);
});

test("refus : rien n'est envoyé ; accord : seuls les fichiers cochés partent", async () => {
  const { w, d, tauri } = await preparer();
  cliquerRelire(d);
  await attendre(5);
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  await attendre(5);
  assert.equal(tauri.appels.filter((a) => a.cmd === "relire").length, 0);
  cliquerRelire(d);
  await attendre(5);
  const dlg = d.querySelector("[role=dialog]");
  const c = dlg.querySelector("input[type=checkbox]");
  c.checked = true;
  c.dispatchEvent(new w.Event("change"));
  dlg.querySelector("[data-role=ok]").click();
  await attendre(10);
  const appel = tauri.appels.find((a) => a.cmd === "relire");
  assert.deepEqual(brut(appel.args), { mds: ["C:\\Cours\\a.md"] });
  assert.equal(etatDe(d, "a.pdf"), "relecture_attente", "en attente jusqu'au début de son groupe");
  assert.equal(etatDe(d, "b.pdf"), "correct");
});

test("Claude Code absent : bouton d'aide à l'installation", async () => {
  const { w, d, tauri } = await preparer({ claude_etat: { present: false, version: null, git_present: false }, ouvrir_aide_claude: null });
  const b = d.getElementById("btnRelire");
  assert.equal(b.textContent, "Comment installer Claude Code");
  assert.equal(b.disabled, false);
  b.click();
  await attendre(5);
  assert.ok(tauri.appels.some((a) => a.cmd === "ouvrir_aide_claude"));
  assert.equal(tauri.appels.filter((a) => a.cmd === "relire").length, 0);
  // même sans aucun fichier coché, l'aide reste accessible
  const caseA = d.querySelector('#liste .ligne[data-nom="a.pdf"] .coche');
  caseA.checked = false;
  caseA.dispatchEvent(new w.Event("change"));
  assert.equal(b.disabled, false);
});

const ETAT = { present: true, version: "2.1", git_present: true };

test("Claude Code déconnecté : bouton de reconnexion, puis relecture de nouveau possible", async () => {
  let finir;
  const { d, tauri } = await preparer({ claude_etat: { ...ETAT, connecte: false },
    reconnecter_claude: () => new Promise((r) => { finir = r; }) });
  const b = d.getElementById("btnRelire");
  assert.equal(b.textContent, "Se reconnecter à Claude");
  assert.equal(b.disabled, false);
  b.click();
  b.click();
  await attendre(5);
  assert.equal(b.textContent, "Connexion en cours…");
  assert.equal(tauri.appels.filter((a) => a.cmd === "reconnecter_claude").length, 1, "une seule fenêtre de connexion");
  finir({ ...ETAT, connecte: true });
  await attendre(5);
  assert.equal(b.textContent, "Faire relire par Claude");
  assert.equal(b.disabled, false);
  assert.ok(d.getElementById("notifications").textContent.includes("connecté"));
});

test("connexion abandonnée : le bouton de reconnexion reste proposé", async () => {
  const { d } = await preparer({ claude_etat: { ...ETAT, connecte: false }, reconnecter_claude: { ...ETAT, connecte: false } });
  d.getElementById("btnRelire").click();
  await attendre(5);
  assert.equal(d.getElementById("btnRelire").textContent, "Se reconnecter à Claude");
  assert.ok(d.getElementById("notifications").textContent.includes("n'a pas abouti"));
});

test("connexion expirée depuis le démarrage : détectée avant d'envoyer quoi que ce soit", async () => {
  let connecte = true;
  const { d, tauri } = await preparer({ claude_etat: () => ({ ...ETAT, connecte }) });
  connecte = false;
  cliquerRelire(d);
  await attendre(5);
  assert.equal(d.querySelector("[role=dialog]"), null);
  assert.equal(d.getElementById("btnRelire").textContent, "Se reconnecter à Claude");
  assert.equal(tauri.appels.filter((a) => a.cmd === "relire").length, 0);
});

test("connexion expirée pendant la relecture : bouton de reconnexion à la fin", async () => {
  let connecte = true;
  const ctx = await preparer({ claude_etat: () => ({ ...ETAT, connecte }) });
  await lancer(ctx);
  connecte = false;
  ctx.tauri.emettre("relecture-document-echec", { fichier: "C:\\Cours\\a.md", message: "Claude Code n'est plus connecté." });
  ctx.tauri.emettre("relecture-fin", { annulee: false });
  await attendre(5);
  assert.equal(ctx.d.getElementById("btnRelire").textContent, "Se reconnecter à Claude");
  assert.equal(ctx.d.getElementById("btnRelire").disabled, false);
});

async function lancer(ctx) {
  const { w, d } = ctx;
  cliquerRelire(d);
  await attendre(5);
  const dlg = d.querySelector("[role=dialog]");
  const c = dlg.querySelector("input[type=checkbox]");
  c.checked = true;
  c.dispatchEvent(new w.Event("change"));
  dlg.querySelector("[data-role=ok]").click();
  await attendre(10);
}

test("arrêt : les fichiers reprennent leur état précédent", async () => {
  const ctx = await preparer();
  await lancer(ctx);
  assert.equal(ctx.d.getElementById("btnArreter").hidden, false);
  ctx.tauri.emettre("relecture-fin", { annulee: true });
  await attendre(5);
  assert.equal(etatDe(ctx.d, "a.pdf"), "a_revoir");
  assert.equal(ctx.d.getElementById("btnArreter").hidden, true);
});

test("échec de Claude : état précédent rétabli, erreur affichée, rien marqué « Relu »", async () => {
  const ctx = await preparer();
  await lancer(ctx);
  ctx.tauri.emettre("relecture-document-echec", { fichier: "C:\\Cours\\a.md", message: "Claude Code s'est arrêté sur une erreur : non connecté" });
  await attendre(5);
  assert.equal(etatDe(ctx.d, "a.pdf"), "a_revoir");
  assert.ok(ctx.d.getElementById("notifications").textContent.includes("non connecté"));
  assert.equal(ctx.tauri.appels.filter((a) => a.cmd === "diagnostiquer").length, 0);
});

test("échec de tous les groupes : aucun message « Relecture terminée »", async () => {
  const ctx = await preparer();
  await lancer(ctx);
  ctx.tauri.emettre("relecture-document-echec", { fichier: "C:\\Cours\\a.md", message: "Claude Code s'est arrêté sur une erreur." });
  ctx.tauri.emettre("relecture-fin", { annulee: false });
  await attendre(5);
  assert.ok(!ctx.d.getElementById("notifications").textContent.includes("Relecture terminée"));
  assert.equal(ctx.d.getElementById("btnArreter").hidden, true);
});

const finDocument = (controle) => ({ fichier: "C:\\Cours\\a.md", modifie: true, controle });
const etapeDe = (passe, pages, etape) => ({ fichier: "C:\\Cours\\a.md", passe, pages, etape, total: 4 });
const resultat = (texte) => JSON.stringify({ type: "result", subtype: "success", result: texte });

test("document contrôlé : comptes rendus de chaque étape, nouveau diagnostic, aucun écart", async () => {
  const ctx = await preparer();
  await lancer(ctx);
  ctx.tauri.emettre("relecture-debut", { fichier: "C:\\Cours\\a.md" });
  ctx.tauri.emettre("relecture-etape", etapeDe(1, [1, 10], 1));
  ctx.tauri.emettre("relecture", resultat("Titres ajoutés."));
  ctx.tauri.emettre("relecture-etape", etapeDe(2, [1, 10], 2));
  ctx.tauri.emettre("relecture", resultat("Rien à corriger."));
  ctx.tauri.emettre("relecture-document-fin", finDocument({ statut: "controle", ecarts: [], erreur: null }));
  await attendre(20);
  const diag = ctx.tauri.appels.find((a) => a.cmd === "diagnostiquer");
  assert.deepEqual(brut(diag.args), { mds: ["C:\\Cours\\a.md"] });
  assert.equal(etatDe(ctx.d, "a.pdf"), "controle");
  ctx.tauri.emettre("relecture-fin", { annulee: false });
  await attendre(5);
  assert.ok(ctx.d.getElementById("notifications").textContent.includes("aucun écart détecté"));
  ctx.d.querySelector('#liste .ligne[data-nom="a.pdf"]').click();
  await attendre(10);
  const detail = ctx.d.getElementById("detail").textContent;
  for (const attendu of ["Titres ajoutés.", "Rien à corriger.", "Pages 1 à 10 · seconde relecture", "Aucun écart détecté", "reste possible"]) {
    assert.ok(detail.includes(attendu), attendu);
  }
});

test("document à vérifier : écarts affichés page par page, jamais présenté comme contrôlé", async () => {
  const ctx = await preparer();
  await lancer(ctx);
  ctx.tauri.emettre("relecture-document-fin", finDocument({ statut: "a_verifier", erreur: null, ecarts: [
    { page: 3, type: "nombre_manquant", message: "Nombres absents du .md : 559" },
    { page: 3, type: "image", message: "Valeurs d'une image à vérifier" },
    { page: 21, type: "mot_corrige", message: "aigue → aiguë" }] }));
  ctx.tauri.emettre("relecture-fin", { annulee: false });
  await attendre(20);
  assert.equal(etatDe(ctx.d, "a.pdf"), "a_verifier");
  const ligne = ctx.d.querySelector('#liste .ligne[data-nom="a.pdf"]');
  assert.ok(ligne.textContent.includes("2 pages à vérifier"));
  assert.equal(ctx.d.querySelector("[data-compte=a_revoir]").textContent, "1", "présent dans le filtre « À revoir »");
  assert.ok(ctx.d.getElementById("notifications").textContent.includes("1 fichier(s) à vérifier"));
  ligne.click();
  await attendre(10);
  const detail = ctx.d.getElementById("detail").textContent;
  for (const attendu of ["Page 3", "559", "Page 21", "aigue → aiguë"]) assert.ok(detail.includes(attendu), attendu);
});

test("contrôle impossible ou absent : toujours « À vérifier »", async () => {
  for (const controle of [undefined, { statut: "a_verifier", ecarts: [], erreur: "original illisible" }]) {
    const ctx = await preparer();
    await lancer(ctx);
    ctx.tauri.emettre("relecture-document-fin", finDocument(controle));
    await attendre(20);
    assert.equal(etatDe(ctx.d, "a.pdf"), "a_verifier");
  }
});
