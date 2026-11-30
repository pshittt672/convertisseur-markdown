// Convertisseur Markdown — relecture facultative par Claude Code, sur choix et sous la responsabilité
// de l'utilisateur : confirmation à chaque lancement, fichiers cochés seulement, arrêt possible.
(() => {
  "use strict";
  const App = window.App;
  const $ = (id) => document.getElementById(id);

  const AVERTISSEMENT =
    "Le contenu de ces fichiers .md et de leurs documents d'origine sera envoyé à Anthropic (service en ligne) " +
    "par Claude Code, avec votre compte Claude, sous votre responsabilité. Claude pourra modifier ces .md.\n" +
    "Comptez une à plusieurs minutes par document. Les autres fichiers restent sur ce poste.";

  let claudePresent = false;
  let etatsAvant = new Map(); // cible -> état avant la relecture
  let compteRendu = "";
  // Avancement : poids de chaque fichier (0 en attente, 1 terminé) et fichiers du groupe que Claude relit.
  const POIDS = { relecture_attente: 0, relecture: 0.1, relecture_lu: 0.4, relecture_modifie: 0.85, fini: 1 };
  const SEUIL_TRAITE = 0.85; // un fichier modifié par Claude compte comme traité
  let poids = new Map(); // cible en minuscules -> poids
  let groupeCourant = []; // cibles du groupe en cours, dans l'ordre des copies de travail (001-, 002-…)
  const RE_COPIE = /[\\/]travail[\\/](\d{3})-[^\\/]*$/;

  function majBouton() {
    const b = $("btnRelire");
    if (!b) return;
    if (claudePresent) {
      b.textContent = "Faire relire par Claude";
      b.dataset.a = "relire";
    } else {
      b.textContent = "Comment installer Claude Code";
      b.dataset.a = "aideClaude";
      b.disabled = false;
    }
  }

  async function relire() {
    const lignes = window.Liste.lignesCochees();
    if (!lignes.length) return;
    const cibles = lignes.map((l) => l.cible);
    const ok = await App.confirmer("Faire relire par Claude ?", AVERTISSEMENT, {
      fichiers: cibles, caseObligatoire: "Je comprends", libelleOk: "Lancer la relecture",
    });
    if (!ok) return;
    etatsAvant = new Map(lignes.map((l) => [l.cible, l.etat]));
    compteRendu = "";
    poids = new Map(cibles.map((c) => [c.toLowerCase(), POIDS.relecture_attente]));
    groupeCourant = [];
    window.Liste.definirEtat(cibles, "relecture_attente");
    window.Liste.definirOccupe(true);
    window.Progression?.demarrer({ titre: "Relecture", total: cibles.length, afficherEcoule: true, unite: "traités" });
    try {
      await App.appeler("relire", { mds: cibles });
    } catch (e) {
      window.Progression?.terminer();
      restaurer();
      window.Liste.definirOccupe(false);
      App.avertir("Relecture impossible", String(e));
    }
  }

  function restaurer() {
    for (const [cible, etat] of etatsAvant) {
      const l = window.Liste.trouver(cible);
      if (l && String(l.etat).startsWith("relecture")) window.Liste.definirEtat([cible], etat);
    }
  }

  /** Ligne « stream-json » de Claude Code : on garde le dernier texte, et le résultat final s'il arrive. */
  function surLigne(texte) {
    let m;
    try { m = JSON.parse(texte); } catch { return; }
    if (m.type === "result" && typeof m.result === "string") {
      compteRendu = m.result;
    } else if (m.type === "assistant" && Array.isArray(m.message?.content)) {
      for (const c of m.message.content) if (c.type === "tool_use") surOutil(c);
      const morceaux = m.message.content.filter((c) => c.type === "text").map((c) => c.text);
      if (morceaux.length) compteRendu = morceaux.join("\n");
    }
  }

  // ------------------------------------------------------------------ avancement
  function majProgression() {
    const valeurs = [...poids.values()];
    if (!valeurs.length) return;
    const somme = valeurs.reduce((a, b) => a + b, 0);
    window.Progression?.avancer({ faits: valeurs.filter((v) => v >= SEUIL_TRAITE).length, fraction: somme / valeurs.length });
  }

  /** Nouvel état d'un fichier ; son poids ne recule jamais (relu après modification, il reste « modifié »). */
  function marquer(cible, etat, poidsMin) {
    const k = String(cible).toLowerCase();
    if (!poids.has(k) || poids.get(k) >= poidsMin) return;
    poids.set(k, poidsMin);
    if (etat) window.Liste.definirEtat([cible], etat);
  }

  /** Début de la relecture d'un groupe (événement du logiciel) : ses fichiers passent « Relecture… ». */
  function surDebutDossier({ fichiers } = {}) {
    groupeCourant = Array.isArray(fichiers) ? fichiers.map(String) : [];
    for (const c of groupeCourant) marquer(c, "relecture", POIDS.relecture);
    majProgression();
  }

  /** Outil utilisé par Claude sur une copie de travail « 001-nom.md » : lecture ou modification. */
  function surOutil(outil) {
    const n = RE_COPIE.exec(String(outil?.input?.file_path ?? ""));
    const cible = n && groupeCourant[Number(n[1]) - 1];
    if (!cible) return;
    if (outil.name === "Read") marquer(cible, "relecture_lu", POIDS.relecture_lu);
    else if (["Edit", "Write", "MultiEdit"].includes(outil.name)) marquer(cible, "relecture_modifie", POIDS.relecture_modifie);
    majProgression();
  }

  function groupeFini(fichiers) {
    for (const c of fichiers) marquer(c, null, POIDS.fini);
    groupeCourant = [];
    majProgression();
  }

  async function surFinDossier({ fichiers } = {}) {
    const liste = Array.isArray(fichiers) ? fichiers.map(String) : [];
    groupeFini(liste);
    for (const cible of liste) {
      const l = window.Liste.trouver(cible);
      if (l) l.compteRendu = compteRendu || "Relecture terminée (aucun compte rendu reçu).";
    }
    compteRendu = "";
    if (!liste.length) return;
    try {
      window.Liste.appliquerDiagnostics(await App.appeler("diagnostiquer", { mds: liste }), "relu");
    } catch {
      window.Liste.definirEtat(liste, "relu");
    }
  }

  /** Échec ou arrêt de la relecture d'un groupe : rien n'a été recopié, chaque fichier retrouve son état. */
  function surEchecDossier({ fichiers, message } = {}) {
    groupeFini(Array.isArray(fichiers) ? fichiers.map(String) : []);
    for (const cible of Array.isArray(fichiers) ? fichiers.map(String) : []) {
      const avant = etatsAvant.get(cible) ?? [...etatsAvant].find(([c]) => c.toLowerCase() === cible.toLowerCase())?.[1];
      if (avant) window.Liste.definirEtat([cible], avant);
    }
    compteRendu = "";
    if (message && message !== "Relecture arrêtée.") App.notifier(String(message), { type: "erreur" });
  }

  function surFin({ annulee } = {}) {
    window.Progression?.terminer();
    poids = new Map();
    groupeCourant = [];
    restaurer();
    window.Liste.definirOccupe(false);
    etatsAvant = new Map();
    App.notifier(annulee ? "Relecture arrêtée." : "Relecture terminée : les fichiers relus ont été diagnostiqués de nouveau.",
      { type: annulee ? "alerte" : "succes" });
  }

  let initialise = false;
  async function initialiser() {
    if (initialise) return;
    initialise = true;
    App.actions = App.actions || {};
    App.actions.relire = relire;
    App.actions.aideClaude = () => App.appeler("ouvrir_aide_claude").catch((e) => App.avertir("Ouverture impossible", String(e)));
    try {
      const etat = await App.appeler("claude_etat");
      claudePresent = Boolean(etat?.present);
    } catch {
      claudePresent = false;
    }
    majBouton();
    try {
      await App.ecouter("relecture", surLigne);
      await App.ecouter("relecture-dossier-debut", surDebutDossier);
      await App.ecouter("relecture-dossier-fin", surFinDossier);
      await App.ecouter("relecture-dossier-echec", surEchecDossier);
      await App.ecouter("relecture-fin", surFin);
      await App.ecouter("relecture-erreur", (m) => App.avertir("Erreur pendant la relecture", String(m)));
    } catch { /* hors Tauri */ }
  }

  window.Relecture = { initialiser, get claudePresent() { return claudePresent; } };
})();
