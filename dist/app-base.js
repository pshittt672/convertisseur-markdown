// Convertisseur Markdown — base de l'interface : échappement, fenêtres de dialogue du logiciel,
// notifications, infobulles, titre avec la version, plein écran, taille du texte.
// Aucune fenêtre ni info-bulle du navigateur ; aucun stockage du navigateur.
(() => {
  "use strict";

  const NOM = "Convertisseur Markdown";
  const ICONE_PE_ENTRER = "M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3";
  const ICONE_PE_SORTIR = "M8 3v3a2 2 0 0 1-2 2H3M21 8h-3a2 2 0 0 1-2-2V3M3 16h3a2 2 0 0 1 2 2v3M16 21v-3a2 2 0 0 1 2-2h3";
  const TAILLE_MIN = 11;
  const TAILLE_MAX = 18;

  const tauri = () => window.__TAURI__;
  const $ = (id) => document.getElementById(id);

  /** Échappe un texte avant de l'insérer dans du HTML (contenu ou attribut). */
  function E(valeur) {
    if (valeur === null || valeur === undefined) return "";
    return String(valeur).replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }

  function element(balise, attributs = {}, texte) {
    const el = document.createElement(balise);
    for (const [k, v] of Object.entries(attributs)) {
      if (k === "classe") el.className = v;
      else if (k === "donnees") Object.assign(el.dataset, v);
      else el.setAttribute(k, v);
    }
    if (texte !== undefined) el.textContent = texte;
    return el;
  }

  // ------------------------------------------------------------------ appels Tauri
  async function appeler(commande, args) {
    return tauri().core.invoke(commande, args);
  }
  async function ecouter(evenement, rappel) {
    return tauri().event.listen(evenement, (e) => rappel(e.payload));
  }

  // ------------------------------------------------------------------ titre
  async function poserTitre(version) {
    const valide = /^\d+\.\d+\.\d+$/.test(String(version ?? ""));
    const titre = valide ? `${NOM} — version ${version}` : NOM;
    document.title = titre;
    try { await tauri()?.window?.getCurrentWindow().setTitle(titre); } catch { /* hors Tauri */ }
    return titre;
  }

  // ------------------------------------------------------------------ fenêtres de dialogue
  const pile = []; // fenêtres ouvertes, la dernière au-dessus

  function fermerDialogue(entree, valeur) {
    const i = pile.indexOf(entree);
    if (i < 0) return;
    pile.splice(i, 1);
    entree.voile.remove();
    if (entree.retour && document.contains(entree.retour)) entree.retour.focus();
    entree.resoudre(valeur);
  }

  /**
   * Ouvre une fenêtre du logiciel. `boutons` : [{ libelle, valeur, principal }].
   * Échap renvoie `valeurAnnulation` ; Entrée active le bouton principal s'il est actif.
   */
  function dialogue({ titre, texte, fichiers, boutons, caseObligatoire, valeurAnnulation, contenu, large }) {
    return new Promise((resoudre) => {
      const voile = element("div", { classe: "voile" });
      const boite = element("div", { classe: "dialogue" + (large ? " large" : ""), role: "dialog", "aria-modal": "true", "aria-labelledby": "dlg-titre" });
      boite.append(element("h2", { id: "dlg-titre" }, titre));
      if (texte) boite.append(element("p", { classe: "texte" }, texte));
      if (contenu) boite.append(contenu);
      if (fichiers && fichiers.length) {
        const liste = element("div", { classe: "liste-fichiers" });
        for (const f of fichiers) liste.append(element("div", {}, f));
        boite.append(liste);
      }
      let caseACocher = null;
      if (caseObligatoire) {
        const label = element("label", { classe: "case" });
        caseACocher = element("input", { type: "checkbox", autocomplete: "off" });
        label.append(caseACocher, document.createTextNode(" " + caseObligatoire));
        boite.append(label);
      }
      const actions = element("div", { classe: "actions" });
      let principal = null;
      for (const b of boutons) {
        const bouton = element("button", { type: "button", classe: "bouton" + (b.principal ? " principal" : "") }, b.libelle);
        if (b.principal) {
          bouton.dataset.role = "ok";
          principal = bouton;
          if (caseACocher) bouton.disabled = true;
        }
        if (b.role) bouton.dataset.role = b.role;
        // un bouton avec `action` agit sans fermer la fenêtre (ex. « Imprimer »)
        bouton.addEventListener("click", () => (b.action ? b.action() : fermerDialogue(entree, b.valeur)));
        actions.append(bouton);
      }
      boite.append(actions);
      voile.append(boite);
      const entree = { voile, boite, principal, resoudre, valeurAnnulation, retour: document.activeElement };
      if (caseACocher) caseACocher.addEventListener("change", () => { principal.disabled = !caseACocher.checked; });
      pile.push(entree);
      $("zone-dialogues").append(voile);
      (caseACocher || principal || boite.querySelector("button"))?.focus();
    });
  }

  function avertir(titre, texte) {
    return dialogue({ titre, texte, boutons: [{ libelle: "Compris", valeur: undefined, principal: true }] });
  }

  function confirmer(titre, texte, options = {}) {
    return dialogue({
      titre, texte, fichiers: options.fichiers, caseObligatoire: options.caseObligatoire, valeurAnnulation: false,
      boutons: [{ libelle: options.libelleAnnuler || "Annuler", valeur: false },
                { libelle: options.libelleOk || "Confirmer", valeur: true, principal: true }],
    });
  }

  // garde le focus dans la fenêtre ouverte (Tab / Maj+Tab)
  function pieger(e, entree) {
    const focusables = [...entree.boite.querySelectorAll("button, input")].filter((x) => !x.disabled);
    if (!focusables.length) return;
    const premier = focusables[0], dernier = focusables[focusables.length - 1];
    if (e.shiftKey && document.activeElement === premier) { e.preventDefault(); dernier.focus(); }
    else if (!e.shiftKey && document.activeElement === dernier) { e.preventDefault(); premier.focus(); }
  }

  // ------------------------------------------------------------------ notifications
  function notifier(texte, { type = "info", action, duree } = {}) {
    const n = element("div", { classe: `notification ${type}`, role: type === "erreur" ? "alert" : "status" });
    n.append(element("span", { classe: "texte" }, texte));
    if (action) {
      const b = element("button", { type: "button" }, action.libelle);
      b.addEventListener("click", () => { action.rappel(); n.remove(); });
      n.append(b);
    }
    const fermer = element("button", { type: "button", "aria-label": "Fermer" }, "Fermer");
    fermer.addEventListener("click", () => n.remove());
    n.append(fermer);
    $("notifications").append(n);
    const delai = duree ?? (type === "erreur" ? 0 : 6000);
    if (delai) setTimeout(() => n.remove(), delai);
    return n;
  }

  // ------------------------------------------------------------------ infobulles du logiciel
  function initialiserInfobulles() {
    const bulle = $("infobulle");
    const montrer = (cible) => {
      bulle.textContent = cible.dataset.infobulle;
      cible.setAttribute("aria-describedby", "infobulle");
      bulle.hidden = false;
      const r = cible.getBoundingClientRect();
      const largeur = bulle.offsetWidth || 160;
      bulle.style.left = Math.max(8, Math.min(window.innerWidth - largeur - 8, r.left + r.width / 2 - largeur / 2)) + "px";
      bulle.style.top = (r.bottom + 6) + "px";
    };
    const cacher = () => { bulle.hidden = true; };
    for (const type of ["mouseover", "focusin"]) {
      document.addEventListener(type, (e) => {
        const cible = e.target.closest?.("[data-infobulle]");
        if (cible) montrer(cible);
      });
    }
    for (const type of ["mouseout", "focusout"]) {
      document.addEventListener(type, (e) => { if (e.target.closest?.("[data-infobulle]")) cacher(); });
    }
  }

  // ------------------------------------------------------------------ plein écran
  async function estPleinEcran() {
    try {
      const f = tauri()?.window?.getCurrentWindow();
      if (f) return await f.isFullscreen();
    } catch { /* repli navigateur */ }
    return Boolean(document.fullscreenElement);
  }

  async function majIconePleinEcran() {
    const actif = await estPleinEcran();
    const bouton = $("btnPleinEcranFenetre");
    if (!bouton) return actif;
    bouton.querySelector("path").setAttribute("d", actif ? ICONE_PE_SORTIR : ICONE_PE_ENTRER);
    bouton.setAttribute("aria-pressed", String(actif));
    bouton.setAttribute("aria-label", actif ? "Quitter le plein écran" : "Plein écran");
    bouton.dataset.infobulle = actif ? "Quitter le plein écran (F11 ou Échap)" : "Plein écran (F11)";
    return actif;
  }

  async function definirPleinEcran(actif) {
    try {
      const f = tauri()?.window?.getCurrentWindow();
      if (f) await f.setFullscreen(actif);
      else if (actif) await document.documentElement.requestFullscreen();
      else if (document.fullscreenElement) await document.exitFullscreen();
    } catch {
      notifier("Plein écran indisponible sur ce poste.", { type: "alerte" });
    }
    return majIconePleinEcran();
  }

  async function basculerPleinEcran() {
    return definirPleinEcran(!(await estPleinEcran()));
  }

  function initialiserPleinEcran() {
    $("btnPleinEcranFenetre")?.addEventListener("click", basculerPleinEcran);
    let minuterie = null;
    window.addEventListener("resize", () => { clearTimeout(minuterie); minuterie = setTimeout(majIconePleinEcran, 200); });
    document.addEventListener("fullscreenchange", majIconePleinEcran);
    majIconePleinEcran();
  }

  // ------------------------------------------------------------------ clavier
  /** Gestionnaires d'Échap des panneaux (le dernier ajouté passe en premier) : renvoient true s'ils ont agi. */
  const echappeurs = [];

  document.addEventListener("keydown", async (e) => {
    const haut = pile[pile.length - 1];
    if (haut) {
      if (e.key === "Escape") { e.preventDefault(); fermerDialogue(haut, haut.valeurAnnulation); return; }
      if (e.key === "Tab") { pieger(e, haut); return; }
      if (e.key === "Enter" && haut.principal && !haut.principal.disabled && e.target.tagName !== "BUTTON") {
        e.preventDefault(); haut.principal.click();
      }
      return;
    }
    if (e.key === "F11") { e.preventDefault(); basculerPleinEcran(); return; }
    if (e.key === "Escape") {
      for (let i = echappeurs.length - 1; i >= 0; i--) if (echappeurs[i]()) return;
      if (await estPleinEcran()) definirPleinEcran(false);
    }
  });

  // actions des boutons : délégation unique par data-a="nomAction" (aucun gestionnaire en ligne)
  const actions = {};
  document.addEventListener("click", (e) => {
    const cible = e.target.closest?.("[data-a]");
    if (cible && !cible.disabled && typeof actions[cible.dataset.a] === "function") actions[cible.dataset.a]();
  });

  // menu contextuel du navigateur désactivé, sauf dans les champs de saisie
  document.addEventListener("contextmenu", (e) => {
    if (!e.target.closest?.("input, textarea")) e.preventDefault();
  });

  // ------------------------------------------------------------------ taille du texte
  function appliquerTailleTexte(px) {
    const t = Math.min(TAILLE_MAX, Math.max(TAILLE_MIN, Math.round(Number(px) || 13)));
    document.documentElement.style.setProperty("--taille-texte", t + "px");
    return t;
  }

  window.App = {
    E, element, appeler, ecouter, poserTitre,
    dialogue, avertir, confirmer, notifier,
    initialiserInfobulles, initialiserPleinEcran, basculerPleinEcran, majIconePleinEcran,
    appliquerTailleTexte, echappeurs, actions,
  };
})();
