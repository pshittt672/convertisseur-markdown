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
  ctx.tauri.emettre("relecture-dossier-echec", { fichiers: ["C:\\Cours\\a.md"], message: "Claude Code s'est arrêté sur une erreur : non connecté" });
  await attendre(5);
  assert.equal(etatDe(ctx.d, "a.pdf"), "a_revoir");
  assert.ok(ctx.d.getElementById("notifications").textContent.includes("non connecté"));
  assert.equal(ctx.tauri.appels.filter((a) => a.cmd === "diagnostiquer").length, 0);
});

test("fin d'un dossier : compte rendu enregistré puis nouveau diagnostic", async () => {
  const ctx = await preparer();
  await lancer(ctx);
  ctx.tauri.emettre("relecture", JSON.stringify({ type: "assistant", message: { content: [{ type: "text", text: "Je relis." }] } }));
  ctx.tauri.emettre("relecture", JSON.stringify({ type: "result", subtype: "success", result: "a.md : titres ajoutés." }));
  ctx.tauri.emettre("relecture-dossier-fin", { dossier: "C:\\Cours", fichiers: ["C:\\Cours\\a.md"] });
  await attendre(20);
  const diag = ctx.tauri.appels.find((a) => a.cmd === "diagnostiquer");
  assert.deepEqual(brut(diag.args), { mds: ["C:\\Cours\\a.md"] });
  assert.equal(etatDe(ctx.d, "a.pdf"), "relu");
  ctx.tauri.emettre("relecture-fin", { annulee: false });
  await attendre(5);
  ctx.d.querySelector('#liste .ligne[data-nom="a.pdf"]').click();
  await attendre(10);
  assert.ok(ctx.d.getElementById("detail").textContent.includes("a.md : titres ajoutés."));
});
