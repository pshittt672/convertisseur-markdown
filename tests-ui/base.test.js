// Tests de la base de l'interface (tâche 8). Lancer : npm run test:ui
import { test } from "node:test";
import assert from "node:assert/strict";
import { charger, fauxTauri, lire, attendre } from "./outils.js";

const ICONE_PE_ENTRER = "M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3";
const ICONE_PE_SORTIR = "M8 3v3a2 2 0 0 1-2 2H3M21 8h-3a2 2 0 0 1-2-2V3M3 16h3a2 2 0 0 1 2 2v3M16 21v-3a2 2 0 0 1 2-2h3";

test("titre avec la version", async () => {
  const t = fauxTauri();
  const { w } = charger(["app-base.js"], t);
  assert.equal(await w.App.poserTitre("1.0.3"), "Convertisseur Markdown — version 1.0.3");
  assert.equal(t.fenetre.titre, "Convertisseur Markdown — version 1.0.3");
  assert.equal(await w.App.poserTitre("1.0"), "Convertisseur Markdown");
  assert.equal(await w.App.poserTitre("<b>1.0.0</b>"), "Convertisseur Markdown");
});

test("échappement des textes affichés", () => {
  const { w } = charger(["app-base.js"]);
  assert.equal(w.App.E(`<img src=x onerror=1>"'&`), "&lt;img src=x onerror=1&gt;&quot;&#39;&amp;");
  assert.equal(w.App.E(null), "");
});

test("confirmer : case obligatoire avant de valider", async () => {
  const { w, d } = charger(["app-base.js"]);
  const promesse = w.App.confirmer("Relecture", "Texte <b>non interprété</b>", {
    libelleOk: "Lancer", caseObligatoire: "Je comprends",
  });
  const dlg = d.querySelector("[role=dialog]");
  assert.ok(dlg);
  assert.ok(dlg.textContent.includes("Texte <b>non interprété</b>"));
  const ok = dlg.querySelector("[data-role=ok]");
  assert.equal(ok.disabled, true);
  const caseACocher = dlg.querySelector("input[type=checkbox]");
  caseACocher.checked = true;
  caseACocher.dispatchEvent(new w.Event("change"));
  assert.equal(ok.disabled, false);
  ok.click();
  assert.equal(await promesse, true);
  assert.equal(d.querySelector("[role=dialog]"), null);
});

test("Échap ferme la fenêtre de dialogue (réponse non)", async () => {
  const { w, d } = charger(["app-base.js"]);
  const promesse = w.App.confirmer("Titre", "Question ?");
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  assert.equal(await promesse, false);
  assert.equal(d.querySelector("[role=dialog]"), null);
});

test("avertir puis notifier n'utilisent aucune fenêtre native", async () => {
  const { w, d } = charger(["app-base.js"]);
  const p = w.App.avertir("Erreur", "Le moteur est absent.");
  d.querySelector("[role=dialog] [data-role=ok]").click();
  await p;
  w.App.notifier("Conversion terminée", { type: "succes" });
  assert.ok(d.querySelector("#notifications").textContent.includes("Conversion terminée"));
  assert.deepEqual(w.__fenetresNatives, []);
});

test("aucune fenêtre native ni attribut title dans le code", () => {
  for (const f of ["index.html", "app-base.js"]) {
    const s = lire(f);
    assert.doesNotMatch(s, /\b(window\.)?(alert|confirm|prompt)\s*\(/, f);
    assert.doesNotMatch(s, /\son[a-z]+\s*=/i, `${f} : gestionnaire d'évènement en ligne`);
  }
  assert.doesNotMatch(lire("index.html"), /\stitle\s*=/i);
});

test("bouton plein écran : icônes, F11 et Échap", async () => {
  const t = fauxTauri();
  const { w, d } = charger(["app-base.js"], t);
  w.App.initialiserPleinEcran();
  const bouton = d.getElementById("btnPleinEcranFenetre");
  const trace = () => d.querySelector("#btnPleinEcranFenetre path").getAttribute("d");
  assert.equal(trace(), ICONE_PE_ENTRER);
  bouton.click();
  await attendre(10);
  assert.equal(await t.fenetre.isFullscreen(), true);
  assert.equal(trace(), ICONE_PE_SORTIR);
  assert.equal(bouton.getAttribute("aria-pressed"), "true");
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  await attendre(10);
  assert.equal(await t.fenetre.isFullscreen(), false);
  assert.equal(trace(), ICONE_PE_ENTRER);
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "F11", bubbles: true }));
  await attendre(10);
  assert.equal(await t.fenetre.isFullscreen(), true);
});

test("taille du texte bornée", () => {
  const { w, d } = charger(["app-base.js"]);
  assert.equal(w.App.appliquerTailleTexte(40), 18);
  assert.equal(d.documentElement.style.getPropertyValue("--taille-texte"), "18px");
  assert.equal(w.App.appliquerTailleTexte(13), 13);
});

test("infobulle du logiciel au survol et au focus", () => {
  const { w, d } = charger(["app-base.js"]);
  w.App.initialiserInfobulles();
  const bouton = d.getElementById("btnPleinEcranFenetre");
  bouton.dispatchEvent(new w.FocusEvent("focusin", { bubbles: true }));
  const bulle = d.getElementById("infobulle");
  assert.equal(bulle.hidden, false);
  assert.equal(bulle.textContent, bouton.dataset.infobulle);
  assert.equal(bouton.getAttribute("aria-describedby"), "infobulle");
});
