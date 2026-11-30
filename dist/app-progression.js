// Convertisseur Markdown — jauge de progression du travail en cours (conversion ou relecture).
// Une seule jauge à la fois, au-dessus du pied de fenêtre : nombre de documents faits, temps restant estimé
// à partir de la durée moyenne des documents déjà faits, et temps écoulé pour la relecture.
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);

  const RAFRAICHISSEMENT_MS = 1000; // le temps écoulé et l'estimation avancent chaque seconde
  const FRACTION_MIN_ESTIMATION = 0.02; // en dessous, l'estimation n'aurait pas de sens

  let courant = null; // { titre, total, faits, fraction, debut, afficherEcoule, unite }
  let minuterie = null;

  /** Durée en clair : « moins de 5 s », « 45 s », « 2 min », « 1 h 05 ». */
  function duree(ms) {
    const s = Math.max(0, Math.round(ms / 1000));
    if (s < 5) return "moins de 5 s";
    if (s < 60) return `${s} s`;
    const min = Math.round(s / 60);
    if (min < 60) return `${min} min`;
    return `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")}`;
  }

  /** Temps restant estimé (ms), ou null tant qu'aucune mesure n'est possible. */
  function restant(fraction, ecouleMs) {
    if (!(fraction >= FRACTION_MIN_ESTIMATION) || ecouleMs <= 0) return null;
    if (fraction >= 1) return 0;
    return (ecouleMs / fraction) * (1 - fraction);
  }

  /** Texte de la jauge, par exemple « Conversion : 5 sur 20 documents · environ 3 min restantes ». */
  function texte({ titre, total, faits, fraction, ecouleMs, afficherEcoule = false, unite = "" }) {
    const documents = total > 1 ? "documents" : "document";
    let t = `${titre} : ${faits} sur ${total} ${documents}${unite ? ` ${unite}` : ""}`;
    if (afficherEcoule) t += ecouleMs < 5000 ? " · quelques secondes écoulées" : ` · ${duree(ecouleMs)} écoulées`;
    const r = restant(fraction, ecouleMs);
    if (r === null) t += " · estimation…";
    else if (fraction < 1) t += r < 5000 ? " · quelques secondes restantes" : ` · environ ${duree(r)} restantes`;
    return t;
  }

  function afficher() {
    const zone = $("progression");
    if (!zone || !courant) return;
    const fraction = Math.min(1, Math.max(0, courant.fraction));
    const t = texte({ ...courant, fraction, ecouleMs: Date.now() - courant.debut });
    const jauge = zone.querySelector("[role=progressbar]");
    jauge.setAttribute("aria-valuenow", String(Math.round(fraction * 100)));
    jauge.setAttribute("aria-valuetext", t);
    jauge.querySelector("i").style.transform = `scaleX(${fraction})`;
    $("progressionTexte").textContent = t;
  }

  /** Affiche la jauge pour un nouveau travail. */
  function demarrer({ titre, total, afficherEcoule = false, unite = "" }) {
    courant = { titre, total: Math.max(0, total | 0), faits: 0, fraction: 0, debut: Date.now(), afficherEcoule, unite };
    const zone = $("progression");
    if (zone) zone.hidden = false;
    afficher();
    window.clearInterval(minuterie);
    minuterie = window.setInterval(afficher, RAFRAICHISSEMENT_MS);
  }

  /** Avancement : nombre de documents finis, et fraction du travail (0 à 1) pour la jauge. */
  function avancer({ faits, fraction }) {
    if (!courant) return;
    if (Number.isFinite(faits)) courant.faits = Math.min(courant.total, Math.max(0, faits));
    courant.fraction = Number.isFinite(fraction) ? fraction : courant.total ? courant.faits / courant.total : 0;
    afficher();
  }

  /** Cache la jauge à la fin du travail (terminé, arrêté ou en échec). */
  function terminer() {
    window.clearInterval(minuterie);
    minuterie = null;
    courant = null;
    const zone = $("progression");
    if (zone) zone.hidden = true;
  }

  window.Progression = { demarrer, avancer, terminer, texte, duree, get actif() { return courant !== null; } };
})();
