// Convertisseur Markdown — panneau de détail d'un document (alertes expliquées, aperçu, actions).
// Mouvement : ressort amorti sans rebond, interruptible (il repart toujours de la position affichée) ;
// avec « réduire les animations », simple fondu.
(() => {
  "use strict";
  const App = window.App;
  const $ = (id) => document.getElementById(id);
  const LARGEUR = 400;

  const EXPLICATIONS = {
    mise_en_page_ecartee: "La correction automatique des tableaux ou des cadres aurait fait perdre du texte : la version brute a été gardée.",
    pdf_scanne: "Le PDF ne contenait que des images de pages : le texte a été reconnu automatiquement et peut contenir des erreurs, surtout sur les chiffres et les noms propres.",
    images: "Les images du document ne sont pas converties. Si elles portent du texte utile (schémas, lettres, tableaux en image), il faudra le reprendre.",
    sans_titre: "Le document est long mais n'a aucun titre Markdown : sa structure est difficile à suivre.",
    texte_hache: "Beaucoup de lignes très courtes : le texte a probablement été coupé par la mise en page d'origine.",
    tableau_douteux: "Un tableau a beaucoup de cellules vides ou des lignes de longueurs différentes : il est sans doute mal reconstruit.",
    restes: "Des caractères invisibles ou parasites restent dans le texte.",
    diagnostic_impossible: "Le diagnostic n'a pas pu être fait pour ce fichier.",
  };
  const LIBELLES = {
    ajoute: "Ajouté", en_attente: "En attente", en_cours: "En cours", correct: "Correct", a_revoir: "À revoir",
    existant: ".md existant", echec: "Échec", relecture_attente: "En attente", relecture: "Relecture…",
    controle: "Contrôlé", a_verifier: "À vérifier",
  };

  let courante = null;
  const reduit = () => Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);

  // ------------------------------------------------------------------ ressort
  function appliquer(el, x) {
    el.style.transform = `translateX(${x.toFixed(1)}px)`;
  }

  /** Ressort amorti (réponse en secondes, amortissement 1 = sans rebond). Résout `true` à l'arrêt, `false` si interrompu. */
  function animerRessort(el, { de, vers, reponse = 0.35, amortissement = 1 }) {
    const r = el.__ressort || (el.__ressort = { valeur: de, vitesse: 0, id: null, resoudre: null });
    if (r.id === null) {
      r.valeur = de;
      r.vitesse = 0;
    } else {
      window.cancelAnimationFrame(r.id);
      r.resoudre?.(false); // interruption : on garde position et vitesse actuelles
    }
    r.cible = vers;
    const w0 = (2 * Math.PI) / reponse;
    return new Promise((resoudre) => {
      r.resoudre = resoudre;
      let precedent = null;
      const pas = (t) => {
        const dt = precedent === null ? 1 / 60 : Math.min(0.064, Math.max(0.001, (t - precedent) / 1000));
        precedent = t;
        const acceleration = -w0 * w0 * (r.valeur - r.cible) - 2 * amortissement * w0 * r.vitesse;
        r.vitesse += acceleration * dt;
        r.valeur += r.vitesse * dt;
        if (Math.abs(r.valeur - r.cible) < 0.5 && Math.abs(r.vitesse) < 5) {
          r.valeur = r.cible;
          r.vitesse = 0;
          r.id = null;
          r.resoudre = null;
          appliquer(el, r.valeur);
          resoudre(true);
          return;
        }
        appliquer(el, r.valeur);
        r.id = window.requestAnimationFrame(pas);
      };
      r.id = window.requestAnimationFrame(pas);
    });
  }

  // ------------------------------------------------------------------ contenu
  function bouton(libelle, role, principal = false) {
    return App.element("button", { type: "button", classe: "bouton" + (principal ? " principal" : ""), donnees: { role } }, libelle);
  }

  function section(titre) {
    const s = App.element("section", { classe: "bloc" });
    s.append(App.element("h3", {}, titre));
    return s;
  }

  /** Résultat du contrôle automatique, page par page ; il ne promet jamais que la relecture est parfaite. */
  function sectionControle(c) {
    const s = section("Contrôle automatique");
    if (c.erreur) {
      s.append(App.element("p", { classe: "erreur" }, `Contrôle impossible : ${c.erreur}`));
      return s;
    }
    if (!c.ecarts.length) {
      s.append(App.element("p", { classe: "discret" },
        "Aucun écart détecté entre les nombres et les mots du .md et ceux de l'original. Une erreur de mise en page reste possible."));
      return s;
    }
    s.append(App.element("p", { classe: "discret" },
      "Comparez ces points à l'original : certains écarts sont normaux (faute corrigée, valeur lue dans une image)."));
    const pages = new Map();
    for (const e of c.ecarts) pages.set(e.page ?? null, [...(pages.get(e.page ?? null) || []), e.message]);
    const ul = App.element("ul", { classe: "alertes-detail" });
    for (const [page, messages] of pages) {
      const li = App.element("li");
      li.append(App.element("strong", {}, page ? `Page ${page}` : "Document"));
      for (const m of messages) li.append(App.element("p", {}, m));
      ul.append(li);
    }
    s.append(ul);
    return s;
  }

  function construire(l) {
    const panneau = $("detail");
    panneau.replaceChildren();
    const tete = App.element("div", { classe: "tete" });
    const titres = App.element("div", { classe: "titres" });
    titres.append(App.element("h2", {}, l.nom), App.element("small", {}, l.dossier));
    const fermer = App.element("button", { type: "button", classe: "bouton-icone", "aria-label": "Fermer le détail",
      donnees: { role: "fermer", infobulle: "Fermer (Échap)" } });
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const trace = document.createElementNS(NS, "path");
    trace.setAttribute("d", "M6 6l12 12M18 6L6 18");
    svg.append(trace);
    fermer.append(svg);
    tete.append(titres, fermer);
    panneau.append(tete);

    const etat = App.element("div", { classe: "ligne-etat" });
    etat.append(App.element("span", { classe: "pastille", donnees: { etat: l.etat } }, LIBELLES[l.etat] || l.etat));
    if (l.methode) etat.append(App.element("span", { classe: "methode" }, `Méthode : ${l.methode}`));
    panneau.append(etat);

    if (l.erreur) {
      const s = section("Erreur");
      s.append(App.element("p", { classe: "erreur" }, l.erreur));
      panneau.append(s);
    }
    if (l.alertes.length) {
      const s = section(l.alertes.length > 1 ? `${l.alertes.length} alertes` : "1 alerte");
      const ul = App.element("ul", { classe: "alertes-detail" });
      for (const a of l.alertes) {
        const li = App.element("li");
        li.append(App.element("strong", {}, a.message));
        if (EXPLICATIONS[a.code]) li.append(App.element("p", {}, EXPLICATIONS[a.code]));
        ul.append(li);
      }
      s.append(ul);
      panneau.append(s);
    } else if (["correct", "existant", "controle", "a_verifier"].includes(l.etat)) {
      const s = section("Diagnostic");
      s.append(App.element("p", { classe: "discret" }, "Aucun défaut détecté automatiquement."));
      panneau.append(s);
    }
    if (l.controle) panneau.append(sectionControle(l.controle));
    if (l.compteRendu) {
      const s = section("Compte rendu de Claude");
      s.append(App.element("div", { classe: "compte-rendu" }, l.compteRendu));
      panneau.append(s);
    }

    const actions = App.element("div", { classe: "actions-detail" });
    if (l.md_existe) actions.append(bouton("Ouvrir le .md", "ouvrir", true));
    actions.append(bouton("Afficher dans le dossier", "montrer"));
    if (l.md_existe) {
      const b = bouton("Reconvertir", "reconvertir");
      b.disabled = Boolean(window.Liste?.occupe);
      actions.append(b);
    }
    panneau.append(actions);

    if (l.md_existe) {
      const s = section("Aperçu du .md");
      const pre = App.element("pre", { classe: "apercu" }, "Chargement…");
      s.append(pre);
      panneau.append(s);
      App.appeler("lire_debut_md", { chemin: l.cible })
        .then((t) => { if (courante === l) pre.textContent = t || "(fichier vide)"; })
        .catch((e) => { if (courante === l) pre.textContent = `Aperçu indisponible : ${e}`; });
    }
  }

  async function agir(role) {
    const l = courante;
    if (!l) return;
    if (role === "fermer") return fermer();
    if (role === "ouvrir") return App.appeler("ouvrir_md", { chemin: l.cible }).catch((e) => App.avertir("Ouverture impossible", String(e)));
    if (role === "montrer") {
      return App.appeler("montrer_dans_dossier", { chemin: l.md_existe ? l.cible : l.chemin })
        .catch((e) => App.avertir("Ouverture impossible", String(e)));
    }
    if (role === "reconvertir") {
      const ok = await App.confirmer("Reconvertir ce document ?",
        "Le .md actuel, peut-être corrigé à la main, sera remplacé par une nouvelle conversion.",
        { libelleOk: "Reconvertir" });
      if (ok) window.Liste?.reconvertir(l);
    }
  }

  // ------------------------------------------------------------------ ouverture / fermeture
  function ouvrir(l) {
    const panneau = $("detail");
    const dejaOuvert = !panneau.hidden && courante !== null;
    courante = l;
    construire(l);
    if (dejaOuvert) return;
    panneau.hidden = false;
    if (reduit()) {
      panneau.style.transform = "";
      panneau.classList.remove("fondu");
      void panneau.offsetWidth;
      panneau.classList.add("fondu");
    } else {
      animerRessort(panneau, { de: LARGEUR, vers: 0 });
    }
  }

  function fermer() {
    const panneau = $("detail");
    if (panneau.hidden) return false;
    courante = null;
    if (reduit()) {
      panneau.hidden = true;
    } else {
      animerRessort(panneau, { de: 0, vers: LARGEUR }).then((fini) => {
        if (fini && courante === null) panneau.hidden = true;
      });
    }
    return true;
  }

  function rafraichir(l) {
    if (l === courante) construire(l);
  }

  $("detail")?.addEventListener("click", (e) => {
    const b = e.target.closest?.("[data-role]");
    if (b && !b.disabled) agir(b.dataset.role);
  });
  App.echappeurs.push(fermer);

  window.Detail = { ouvrir, fermer, rafraichir, animerRessort, get courante() { return courante; } };
})();
