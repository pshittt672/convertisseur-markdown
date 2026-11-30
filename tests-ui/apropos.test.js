// Tests des fenêtres « À propos » et « Sécurité et confidentialité » (tâche 12). Lancer : npm run test:ui
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { charger, fauxTauri, attendre } from "./outils.js";

const SCRIPTS = ["app-base.js", "app-apropos.js"];
const POLITIQUE = "# Politique\n\nVersion de la politique : 1\n\n## 1. Objet\n\nTexte <b>gras</b> ?\n\n- point un\n- point deux\n\n| A | B |\n|---|---|\n| x | y |\n";

async function preparer() {
  const t = fauxTauri({ politique: POLITIQUE, version: "1.0.3" });
  const ctx = charger(SCRIPTS, t);
  ctx.w.print = () => { ctx.w.__imprime = ctx.d.getElementById("impression")?.textContent || ""; };
  await ctx.w.APropos.initialiser();
  return ctx;
}

test("À propos : version, licence et composants tiers", async () => {
  const { d } = await preparer();
  d.getElementById("btnAPropos").click();
  await attendre(10);
  const dlg = d.querySelector("[role=dialog]");
  for (const attendu of ["version 1.0.3", "AGPL-3.0", "PyMuPDF", "Tesseract", "Outfit",
                         "JBIG-KIT", "GNU libiconv", "sources-tierces", "OCR"]) {
    assert.ok(dlg.textContent.includes(attendu), attendu);
  }
  // pas d'historique des versions dans le logiciel (il est publié avec chaque version sur GitHub)
  for (const absent of ["Historique", "0.1.0", "Première version"]) {
    assert.ok(!dlg.textContent.includes(absent), `« ${absent} » ne doit pas apparaître`);
  }
});

test("Sécurité : politique affichée sans être interprétée", async () => {
  const { w, d } = await preparer();
  d.getElementById("btnSecurite").click();
  await attendre(10);
  const dlg = d.querySelector("[role=dialog]");
  assert.ok(dlg.querySelector("h3")?.textContent.includes("1. Objet"));
  assert.equal(dlg.querySelector(".politique b"), null);
  assert.ok(dlg.textContent.includes("Texte <b>gras</b> ?"));
  assert.equal(dlg.querySelectorAll(".politique li").length, 2);
  assert.ok(dlg.querySelector(".politique table"));
});

test("Impression : seule la politique, puis copie retirée", async () => {
  const { w, d } = await preparer();
  d.getElementById("btnSecurite").click();
  await attendre(10);
  d.querySelector("[role=dialog] [data-role=imprimer]").click();
  await attendre(10);
  assert.ok(w.__imprime.includes("Texte <b>gras</b> ?"));
  assert.ok(w.__imprime.includes("Convertisseur Markdown"));
  assert.ok(d.body.classList.contains("impression-politique"));
  w.dispatchEvent(new w.Event("afterprint"));
  assert.equal(d.getElementById("impression"), null);
  assert.equal(d.body.classList.contains("impression-politique"), false);
});

test("aucune référence interdite dans la politique et le README", () => {
  for (const f of ["../POLITIQUE_SECURITE.md", "../README.md"]) {
    const texte = readFileSync(new URL(f, import.meta.url), "utf-8");
    for (const interdit of ["ABSE", "Escale", "socle-abse", "Liste d'attente"]) {
      assert.ok(!texte.includes(interdit), `${f} : ${interdit}`);
    }
  }
});
