// Convertisseur Markdown — relecture facultative par Claude Code, sur choix et sous la responsabilité
// de l'utilisateur : confirmation à chaque lancement, fichiers cochés seulement, arrêt possible.
(() => {
  "use strict";
  const App = window.App;
  const $ = (id) => document.getElementById(id);

  const AVERTISSEMENT =
    "Le contenu de ces fichiers .md et de leurs documents d'origine sera envoyé à Anthropic (service en ligne) " +
    "par Claude Code, avec votre compte Claude, sous votre responsabilité. Claude pourra modifier ces .md.\n" +
    "Toutes les pages sont envoyées en images et relues deux fois, par groupes de 10 : comptez plusieurs minutes par " +
    "groupe et une forte consommation de votre forfait. Les autres fichiers restent sur ce poste.";

  let claudePresent = false;
  let claudeConnecte = true;
  let connexionEnCours = false;
  let demandeEnCours = false;
  let etatsAvant = new Map(); // cible -> état avant la relecture
  let comptesRendus = []; // un par lancement de Claude Code pour le document en cours
  let etape = ""; // étape en cours, en clair
  let total = 0; // documents à relire, puis documents finis, réussis ou non
  let faits = 0;
  let echecs = 0;
  let reussites = 0;
  let aVerifier = 0;

  function majBouton() {
    const b = $("btnRelire");
    if (!b) return;
    if (!claudePresent) {
      b.textContent = "Comment installer Claude Code";
      b.dataset.a = "aideClaude";
    } else if (!claudeConnecte) {
      b.textContent = connexionEnCours ? "Connexion en cours…" : "Se reconnecter à Claude";
      b.dataset.a = "reconnecter";
    } else {
      b.textContent = "Faire relire par Claude";
      b.dataset.a = "relire";
    }
    window.Liste.majPied();
  }

  function appliquerEtat(etat) {
    claudePresent = Boolean(etat?.present);
    claudeConnecte = etat?.connecte !== false;
    majBouton();
  }

  async function verifierEtat() {
    try { appliquerEtat(await App.appeler("claude_etat")); } catch { appliquerEtat(null); }
  }

  /** Ouvre la fenêtre de connexion de Claude Code ; la réponse arrive à sa fermeture. */
  async function reconnecter() {
    if (connexionEnCours) return;
    connexionEnCours = true;
    majBouton();
    App.notifier("Connectez-vous dans votre navigateur. Si un code s'affiche, collez-le dans la fenêtre noire qui vient de s'ouvrir.",
      { duree: 15000 });
    try {
      const etat = await App.appeler("reconnecter_claude");
      connexionEnCours = false;
      appliquerEtat(etat);
      if (claudeConnecte) App.notifier("Claude Code est connecté : vous pouvez lancer la relecture.", { type: "succes" });
      else App.notifier("La connexion n'a pas abouti. Vous pouvez réessayer.", { type: "alerte" });
    } catch (e) {
      connexionEnCours = false;
      majBouton();
      App.avertir("Connexion impossible", String(e));
    }
  }

  async function relire() {
    const lignes = window.Liste.lignesCochees();
    if (!lignes.length) return;
    if (demandeEnCours) return; // double-clic pendant la vérification
    demandeEnCours = true;
    await verifierEtat(); // la connexion a pu expirer depuis le démarrage
    demandeEnCours = false;
    if (!claudePresent || !claudeConnecte) {
      if (claudePresent) App.notifier("Claude Code n'est plus connecté à votre compte : reconnectez-vous, puis relancez la relecture.", { type: "alerte" });
      return;
    }
    const cibles = lignes.map((l) => l.cible);
    const ok = await App.confirmer("Faire relire par Claude ?", AVERTISSEMENT, {
      fichiers: cibles, caseObligatoire: "Je comprends", libelleOk: "Lancer la relecture",
    });
    if (!ok) return;
    etatsAvant = new Map(lignes.map((l) => [l.cible, l.etat]));
    faits = echecs = reussites = aVerifier = 0;
    total = cibles.length;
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

  /** Ligne « stream-json » de Claude Code : seul le compte rendu final de chaque lancement est gardé. */
  function surLigne(texte) {
    let m;
    try { m = JSON.parse(texte); } catch { return; }
    if (m.type === "result" && typeof m.result === "string") comptesRendus.push(`${etape}\n${m.result}`);
  }

  // ------------------------------------------------------------------ avancement
  function surDebut({ fichier } = {}) {
    comptesRendus = [];
    etape = "";
    const l = window.Liste.trouver(fichier);
    if (l) l.etape = null;
    window.Liste.definirEtat([fichier], "relecture");
  }

  /** Nouvelle étape : un groupe de pages, en première ou en seconde relecture. */
  function surEtape(e = {}) {
    const pages = !e.pages ? "Document entier" : e.pages[0] === e.pages[1] ? `Page ${e.pages[0]}` : `Pages ${e.pages[0]} à ${e.pages[1]}`;
    etape = `${pages} · ${e.passe === 1 ? "première" : "seconde"} relecture`;
    const l = window.Liste.trouver(e.fichier);
    if (l) l.etape = etape;
    window.Liste.definirEtat([e.fichier], "relecture");
    window.Progression?.avancer({ faits, fraction: (faits + (e.etape - 1) / e.total) / total });
  }

  function documentFini() {
    faits++;
    window.Progression?.avancer({ faits, fraction: faits / total });
  }

  async function surFinDocument({ fichier, controle } = {}) {
    reussites++;
    documentFini();
    const etat = controle?.statut === "controle" ? "controle" : "a_verifier";
    if (etat === "a_verifier") aVerifier++;
    const l = window.Liste.trouver(fichier);
    if (l) {
      l.controle = { ecarts: [], erreur: null, ...controle };
      l.compteRendu = comptesRendus.join("\n\n") || "Relecture terminée (aucun compte rendu reçu).";
    }
    window.Liste.definirEtat([fichier], etat);
    try {
      window.Liste.appliquerDiagnostics(await App.appeler("diagnostiquer", { mds: [fichier] }), etat);
    } catch { /* diagnostic de mise en forme facultatif */ }
  }

  /** Échec ou arrêt de la relecture d'un document : rien n'a été recopié, il retrouve son état. */
  function surEchecDocument({ fichier, message } = {}) {
    echecs++;
    documentFini();
    const avant = [...etatsAvant].find(([c]) => c.toLowerCase() === String(fichier).toLowerCase())?.[1];
    if (avant) window.Liste.definirEtat([fichier], avant);
    if (message && message !== "Relecture arrêtée.") App.notifier(String(message), { type: "erreur" });
  }

  function surFin({ annulee } = {}) {
    window.Progression?.terminer();
    restaurer();
    window.Liste.definirOccupe(false);
    etatsAvant = new Map();
    if (echecs) verifierEtat(); // propose la reconnexion si c'est la cause
    if (!annulee && echecs && !reussites) return; // rien n'a été relu : l'erreur est déjà affichée
    if (annulee) App.notifier("Relecture arrêtée.", { type: "alerte" });
    else if (aVerifier) App.notifier(`Relecture terminée : ${aVerifier} fichier(s) à vérifier. Cliquez sur un fichier pour voir les écarts.`, { type: "alerte" });
    else App.notifier("Relecture terminée : aucun écart détecté.", { type: "succes" });
  }

  let initialise = false;
  async function initialiser() {
    if (initialise) return;
    initialise = true;
    App.actions = App.actions || {};
    App.actions.relire = relire;
    App.actions.reconnecter = reconnecter;
    App.actions.aideClaude = () => App.appeler("ouvrir_aide_claude").catch((e) => App.avertir("Ouverture impossible", String(e)));
    await verifierEtat();
    try {
      await App.ecouter("relecture", surLigne);
      await App.ecouter("relecture-debut", surDebut);
      await App.ecouter("relecture-etape", surEtape);
      await App.ecouter("relecture-document-fin", surFinDocument);
      await App.ecouter("relecture-document-echec", surEchecDocument);
      await App.ecouter("relecture-fin", surFin);
    } catch { /* hors Tauri */ }
  }

  window.Relecture = { initialiser, get claudePresent() { return claudePresent; } };
})();
