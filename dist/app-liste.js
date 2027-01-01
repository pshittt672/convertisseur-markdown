// Convertisseur Markdown — liste des documents, filtres, ajout et conversion.
// Les lignes sont construites élément par élément (textContent) : un nom de fichier n'est jamais interprété.
(() => {
  "use strict";
  const App = window.App;
  const $ = (id) => document.getElementById(id);

  const LOT = 200; // lignes affichées par image (rendu progressif des grandes listes)
  const LIBELLES = {
    ajoute: "Ajouté", en_attente: "En attente", en_cours: "En cours", correct: "Correct", a_revoir: "À revoir",
    existant: ".md existant", echec: "Échec", relecture_attente: "En attente", relecture: "Relecture…",
    controle: "Contrôlé", a_verifier: "À vérifier",
  };
  // états d'un travail en cours (filtre « En cours ») : conversion, ou relecture par Claude Code
  const ACTIFS = new Set(["en_attente", "en_cours", "relecture_attente", "relecture"]);
  const RELUS = ["controle", "a_verifier"]; // relus par Claude, selon le résultat du contrôle automatique

  const lignes = new Map(); // clé (chemin en minuscules) -> ligne
  const parCible = new Map(); // cible .md en minuscules -> ligne (recherche directe, sans parcours)
  const ordre = [];
  const elements = new Map(); // clé -> élément affiché
  const aRendre = [];
  let rendusPrevu = false;
  let filtre = "tous";
  let occupe = false;
  let selection = null;
  let fileConversion = []; // documents de la conversion en cours, dans l'ordre où le moteur les traite
  let faitsConversion = 0;

  const cle = (chemin) => String(chemin).toLowerCase();
  const cibleDe = (chemin) => String(chemin).replace(/\.[^.\\/]+$/, ".md");

  function groupe(l) {
    if (ACTIFS.has(l.etat)) return "en_cours";
    if (l.etat === "a_revoir" || l.etat === "a_verifier") return "a_revoir";
    if (l.etat === "correct") return "corrects";
    if (l.etat === "existant" || l.etat === "controle") return l.alertes.length ? "a_revoir" : "corrects";
    return "autre";
  }
  const visible = (l) => filtre === "tous" || groupe(l) === filtre;
  const cochable = (l) => ["a_revoir", "correct", "existant", ...RELUS].includes(l.etat);

  // ------------------------------------------------------------------ affichage
  function resumeControle(c) {
    if (!c || c.erreur) return "Le contrôle automatique n'a pas pu être fait";
    const pages = new Set(c.ecarts.map((e) => e.page).filter(Boolean)).size;
    return pages > 1 ? `${pages} pages à vérifier` : pages ? "1 page à vérifier" : "Des écarts sont à vérifier";
  }

  function texteAlertes(l) {
    if (l.erreur) return l.erreur;
    if (l.etat === "relecture") return l.etape || "Préparation de l'original…";
    if (l.etat === "a_verifier") return resumeControle(l.controle);
    if (l.alertes.length) return l.alertes.map((a) => a.message).join(" · ");
    if (l.etat === "controle") return "Aucun écart détecté avec l'original";
    if (["correct", "existant"].includes(l.etat)) return "Aucune alerte";
    if (l.etat === "en_cours") return "Conversion…";
    return "";
  }

  function construire(l) {
    const el = App.element("div", { classe: "ligne", role: "row", tabindex: "0" });
    const caseCoche = App.element("input", { type: "checkbox", classe: "coche", autocomplete: "off", "aria-label": "Faire relire ce fichier" });
    const nom = App.element("div", { classe: "nom" });
    nom.append(App.element("span", { classe: "titre" }), App.element("small"));
    const alertes = App.element("div", { classe: "alertes" });
    const etat = App.element("span", { classe: "pastille" });
    const retrait = App.element("button", { type: "button", classe: "bouton-icone retirer",
      donnees: { role: "retirer", infobulle: "Retirer de la liste (Suppr)" } });
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const trace = document.createElementNS(NS, "path");
    trace.setAttribute("d", "M7 7l10 10M17 7L7 17");
    svg.append(trace);
    retrait.append(svg);
    retrait.addEventListener("click", (e) => { e.stopPropagation(); retirer(l); });
    el.append(caseCoche, nom, alertes, etat, retrait);
    el.addEventListener("click", (e) => {
      if (e.target === caseCoche) return;
      selectionner(l);
    });
    el.addEventListener("keydown", (e) => {
      if (e.target !== el) return;
      if (e.key === "Enter") selectionner(l);
      else if (e.key === "Delete") { e.preventDefault(); retirer(l); }
    });
    caseCoche.addEventListener("change", () => { l.coche = caseCoche.checked; majPied(); });
    return el;
  }

  function rendre(l) {
    const k = cle(l.chemin);
    let el = elements.get(k);
    if (!el) {
      el = construire(l);
      elements.set(k, el);
      $("liste").append(el);
    }
    el.dataset.etat = l.etat;
    el.dataset.nom = l.nom;
    el.hidden = !visible(l);
    el.classList.toggle("selectionnee", selection === l);
    el.querySelector(".titre").textContent = l.nom;
    el.querySelector("small").textContent = l.dossier;
    const caseCoche = el.querySelector(".coche");
    caseCoche.checked = l.coche;
    caseCoche.disabled = !cochable(l) || occupe;
    const retrait = el.querySelector("[data-role=retirer]");
    retrait.disabled = occupe;
    retrait.setAttribute("aria-label", `Retirer ${l.nom} de la liste`);
    const alertes = el.querySelector(".alertes");
    alertes.textContent = texteAlertes(l);
    alertes.classList.toggle("vides", !l.alertes.length && !l.erreur);
    if (l.etat === "en_cours") {
      const barre = App.element("span", { classe: "barre" });
      barre.append(App.element("i"));
      alertes.append(barre);
    }
    el.querySelector(".pastille").textContent = LIBELLES[l.etat] || l.etat;
  }

  function rendreUnLot() {
    for (const l of aRendre.splice(0, LOT)) rendre(l);
  }
  function planifierRendu() {
    if (rendusPrevu) return;
    rendusPrevu = true;
    window.requestAnimationFrame(function suite() {
      rendreUnLot();
      if (aRendre.length) window.requestAnimationFrame(suite);
      else rendusPrevu = false;
    });
  }
  function rafraichir(l) {
    if (elements.has(cle(l.chemin))) rendre(l);
  }

  function majCompteurs() {
    const c = { tous: ordre.length, a_revoir: 0, corrects: 0, en_cours: 0 };
    for (const k of ordre) {
      const g = groupe(lignes.get(k));
      if (g in c) c[g]++;
    }
    for (const [f, n] of Object.entries(c)) {
      const em = document.querySelector(`[data-compte=${f}]`);
      if (em) em.textContent = String(n);
    }
  }

  function majPied() {
    const n = cochees().length;
    $("resumeCoches").textContent = n === 0 ? "Aucun fichier coché pour la relecture"
      : n === 1 ? "1 fichier coché pour la relecture" : `${n} fichiers cochés pour la relecture`;
    const aConvertir = ordre.some((k) => ["ajoute", "echec"].includes(lignes.get(k).etat));
    $("btnConvertir").disabled = occupe || !aConvertir;
    $("btnArreter").hidden = !occupe;
    // l'aide à l'installation et la reconnexion de Claude Code restent toujours actives
    $("btnRelire").disabled = $("btnRelire").dataset.a === "relire" && (occupe || n === 0);
    $("btnOuvrirDossier").disabled = ordre.length === 0;
  }

  function maj() {
    majCompteurs();
    majPied();
  }

  // ------------------------------------------------------------------ données
  function ajouter(entrees) {
    const nouvelles = [];
    for (const e of entrees || []) {
      const k = cle(e.chemin);
      if (lignes.has(k)) continue;
      const l = { chemin: e.chemin, nom: e.nom, dossier: e.dossier, md_existe: Boolean(e.md_existe),
        cible: cibleDe(e.chemin), etat: "ajoute", alertes: [], coche: false, methode: null,
        avertissement: null, erreur: null, compteRendu: null, controle: null, etape: null };
      lignes.set(k, l);
      parCible.set(cle(l.cible), l);
      ordre.push(k);
      nouvelles.push(l);
    }
    if (ordre.length) $("vide").hidden = true;
    aRendre.push(...nouvelles);
    rendreUnLot();
    if (aRendre.length) planifierRendu();
    maj();
    return nouvelles;
  }

  function appliquerLigne(json) {
    let r;
    try { r = typeof json === "string" ? JSON.parse(json) : json; } catch { return; }
    if (!r || !r.source) return;
    const l = lignes.get(cle(r.source));
    if (!l) return;
    const suivi = fileConversion.includes(l) && (l.etat === "en_cours" || l.etat === "en_attente");
    l.alertes = Array.isArray(r.alertes) ? r.alertes : [];
    l.methode = r.methode ?? null;
    l.avertissement = r.avertissement ?? null;
    l.erreur = null;
    if (r.statut === "ok") l.controle = l.compteRendu = null; // nouveau .md : l'ancien contrôle ne vaut plus
    if (r.cible) { parCible.delete(cle(l.cible)); l.cible = r.cible; parCible.set(cle(l.cible), l); }
    if (r.statut === "ok") {
      l.etat = l.alertes.length ? "a_revoir" : "correct";
      l.coche = l.alertes.length > 0;
      l.md_existe = true;
    } else if (r.statut === "existant") {
      l.etat = "existant";
      l.coche = false;
      l.md_existe = true;
    } else {
      l.etat = "echec";
      l.erreur = r.erreur || "Conversion impossible";
      l.coche = false;
    }
    rafraichir(l);
    if (suivi) avancerConversion();
    maj();
    window.Detail?.rafraichir?.(l);
  }

  // ------------------------------------------------------------------ avancement de la conversion
  /** Le moteur traite les documents un par un, dans l'ordre transmis : le premier en attente est en cours. */
  function marquerSuivant() {
    const suivant = fileConversion.find((x) => x.etat === "en_attente");
    if (suivant) { suivant.etat = "en_cours"; rafraichir(suivant); }
  }

  function demarrerConversion(liste) {
    fileConversion = liste;
    faitsConversion = 0;
    for (const l of liste) { l.etat = "en_attente"; l.erreur = null; }
    marquerSuivant();
    window.Progression?.demarrer({ titre: "Conversion", total: liste.length });
  }

  function avancerConversion() {
    faitsConversion++;
    if (!fileConversion.some((x) => x.etat === "en_cours")) marquerSuivant();
    window.Progression?.avancer({ faits: faitsConversion });
  }

  /** Fin, arrêt ou échec : les documents non traités redeviennent « Ajouté ». Renvoie leur nombre. */
  function finirConversion() {
    let restants = 0;
    for (const l of fileConversion) {
      if (l.etat === "en_cours" || l.etat === "en_attente") { l.etat = "ajoute"; restants++; }
    }
    fileConversion = [];
    window.Progression?.terminer();
    return restants;
  }

  /** Résultat de diagnostic d'un .md ({ cible, alertes }) appliqué à la ligne correspondante. */
  function appliquerUnDiagnostic(r, etat) {
    const l = parCible.get(cle(r.cible));
    if (!l) return;
    l.alertes = Array.isArray(r.alertes) ? r.alertes : [];
    if (r.erreur) l.alertes = [{ code: "diagnostic_impossible", message: "Diagnostic impossible", detail: r.erreur }];
    l.etat = etat;
    if (RELUS.includes(etat)) l.coche = false;
    rafraichir(l);
    window.Detail?.rafraichir?.(l);
  }

  function appliquerDiagnostic(r, etat = "existant") {
    appliquerUnDiagnostic(r, etat);
    maj();
  }

  /** Plusieurs résultats d'un coup : une seule mise à jour des compteurs et du pied. */
  function appliquerDiagnostics(resultats, etat = "existant") {
    for (const r of resultats || []) appliquerUnDiagnostic(r, etat);
    maj();
  }

  function cochees() {
    return ordre.map((k) => lignes.get(k)).filter((l) => l.coche && cochable(l)).map((l) => l.cible);
  }

  function filtrer(f) {
    filtre = f;
    for (const b of document.querySelectorAll("[data-filtre]")) b.setAttribute("aria-pressed", String(b.dataset.filtre === f));
    for (const k of ordre) rafraichir(lignes.get(k));
  }

  function definirEtat(cibles, etat) {
    for (const c of cibles) {
      const l = parCible.get(cle(c));
      if (l) { l.etat = etat; rafraichir(l); }
    }
    maj();
  }

  function definirOccupe(v) {
    occupe = v;
    for (const k of ordre) rafraichir(lignes.get(k));
    maj();
  }

  /** Retire un document de la liste (le fichier reste sur le disque) ; « Annuler » le remet à sa place. */
  function retirer(l) {
    if (occupe) return;
    const k = cle(l.chemin);
    const position = ordre.indexOf(k);
    if (position < 0) return;
    ordre.splice(position, 1);
    lignes.delete(k);
    parCible.delete(cle(l.cible));
    const enAttente = aRendre.indexOf(l);
    if (enAttente >= 0) aRendre.splice(enAttente, 1);
    elements.get(k)?.remove();
    elements.delete(k);
    if (selection === l) selection = null;
    if (window.Detail?.courante === l) window.Detail.fermer();
    if (!ordre.length) $("vide").hidden = false;
    maj();
    App.notifier(`${l.nom} retiré de la liste. Le fichier reste sur le disque.`,
      { action: { libelle: "Annuler", rappel: () => remettre(l, position) } });
  }

  function remettre(l, position) {
    const k = cle(l.chemin);
    if (lignes.has(k) || occupe) return;
    lignes.set(k, l);
    parCible.set(cle(l.cible), l);
    const p = Math.min(position, ordre.length);
    ordre.splice(p, 0, k);
    $("vide").hidden = true;
    rendre(l);
    const suivant = ordre[p + 1] && elements.get(ordre[p + 1]);
    if (suivant) $("liste").insertBefore(elements.get(k), suivant);
    maj();
  }

  function selectionner(l) {
    const precedente = selection;
    selection = l;
    if (precedente) rafraichir(precedente);
    rafraichir(l);
    window.Detail?.ouvrir?.(l);
  }

  // ------------------------------------------------------------------ actions
  async function enregistrerReglages(modif) {
    App.reglages = { sous_dossiers: true, dernier_dossier: null, taille_texte: 13, ...(App.reglages || {}), ...modif };
    try { await App.appeler("ecrire_reglages", { valeurs: App.reglages }); } catch { /* sans gravité */ }
  }

  function dossierDe(chemin) {
    const i = Math.max(chemin.lastIndexOf("\\"), chemin.lastIndexOf("/"));
    return i > 0 ? chemin.slice(0, i) : chemin;
  }

  async function ajouterDepuis(chemins) {
    if (!chemins || !chemins.length) return;
    try {
      const entrees = await App.appeler("lister_entrees", { chemins, recursif: $("caseSousDossiers").checked });
      const nouvelles = ajouter(entrees);
      const existants = nouvelles.filter((l) => l.md_existe).map((l) => l.cible);
      if (existants.length) {
        try {
          appliquerDiagnostics(await App.appeler("diagnostiquer", { mds: existants }), "existant");
        } catch { /* diagnostic facultatif */ }
      }
      if (!nouvelles.length) App.notifier("Aucun nouveau document PDF, Word ou Excel trouvé.", { type: "alerte" });
    } catch (e) {
      App.avertir("Ajout impossible", String(e));
    }
  }

  async function choisir(options) {
    const r = await window.__TAURI__.dialog.open({ defaultPath: App.reglages?.dernier_dossier || undefined, ...options });
    if (!r) return [];
    const chemins = Array.isArray(r) ? r : [r];
    if (chemins.length) enregistrerReglages({ dernier_dossier: options.directory ? chemins[0] : dossierDe(chemins[0]) });
    return chemins;
  }

  async function convertir() {
    const chemins = ordre.map((k) => lignes.get(k)).filter((l) => ["ajoute", "echec"].includes(l.etat));
    if (!chemins.length) return;
    demarrerConversion(chemins);
    definirOccupe(true);
    try {
      await App.appeler("convertir", { chemins: chemins.map((l) => l.chemin), forcer: false });
    } catch (e) {
      finirConversion();
      definirOccupe(false);
      App.avertir("Conversion impossible", String(e));
    }
  }

  /** Reconversion d'un seul document (le .md existant est remplacé : confirmation faite par l'appelant). */
  async function reconvertir(l) {
    if (occupe) return;
    demarrerConversion([l]);
    definirOccupe(true);
    window.Detail?.rafraichir?.(l);
    try {
      await App.appeler("convertir", { chemins: [l.chemin], forcer: true });
    } catch (e) {
      finirConversion();
      definirOccupe(false);
      App.avertir("Reconversion impossible", String(e));
    }
  }

  function finConversion({ annulee } = {}) {
    const restants = finirConversion();
    definirOccupe(false);
    const aRevoir = ordre.filter((k) => lignes.get(k).etat === "a_revoir").length;
    if (annulee) App.notifier(`Conversion arrêtée${restants ? ` : ${restants} fichier(s) non traité(s)` : ""}.`, { type: "alerte" });
    else App.notifier(aRevoir ? `Conversion terminée : ${aRevoir} fichier(s) à revoir.` : "Conversion terminée.",
      { type: aRevoir ? "alerte" : "succes" });
  }

  App.actions = App.actions || {};
  Object.assign(App.actions, {
    ajouterFichiers: async () => ajouterDepuis(await choisir({
      multiple: true, filters: [{ name: "Documents PDF, Word ou Excel", extensions: ["pdf", "docx", "xlsx"] }],
    })),
    ajouterDossier: async () => ajouterDepuis(await choisir({ directory: true, multiple: false })),
    convertir,
    arreter: () => App.appeler("annuler").catch(() => {}),
    ouvrirDossier: () => {
      const l = selection || lignes.get(ordre[0]);
      if (!l) return;
      App.appeler("montrer_dans_dossier", { chemin: l.md_existe ? l.cible : l.chemin })
        .catch((e) => App.avertir("Ouverture impossible", String(e)));
    },
  });

  let initialise = false;
  async function initialiser() {
    if (initialise) return;
    initialise = true;
    document.addEventListener("click", (e) => {
      const f = e.target.closest?.("[data-filtre]");
      if (f) filtrer(f.dataset.filtre);
    });
    $("caseSousDossiers")?.addEventListener("change", (e) => enregistrerReglages({ sous_dossiers: e.target.checked }));
    try {
      await App.ecouter("conversion", appliquerLigne);
      await App.ecouter("conversion-fin", finConversion);
      await App.ecouter("conversion-erreur", (m) => App.avertir("Erreur du moteur de conversion", String(m)));
    } catch { /* hors Tauri */ }
    maj();
  }

  window.Liste = {
    initialiser, ajouter, appliquerLigne, appliquerDiagnostic, cochees, filtrer, definirEtat, definirOccupe, reconvertir, majPied,
    get occupe() { return occupe; },
    lignesCochees: () => ordre.map((k) => lignes.get(k)).filter((l) => l.coche && cochable(l)),
    appliquerDiagnostics,
    trouver: (cible) => parCible.get(cle(cible)),
    retirer,
  };
})();
