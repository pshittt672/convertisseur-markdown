// Convertisseur Markdown — démarrage : titre avec la version, plein écran, infobulles, réglages.
(() => {
  "use strict";
  const App = window.App;

  async function demarrer() {
    App.initialiserInfobulles();
    App.initialiserPleinEcran();
    try {
      App.poserTitre(await window.__TAURI__.app.getVersion());
    } catch {
      App.poserTitre(null);
    }
    try {
      const r = await App.appeler("lire_reglages");
      App.appliquerTailleTexte(r.taille_texte);
      const caseSous = document.getElementById("caseSousDossiers");
      if (caseSous) caseSous.checked = Boolean(r.sous_dossiers);
      App.reglages = r;
    } catch {
      App.appliquerTailleTexte(13);
    }
    await window.Liste?.initialiser();
    await window.Relecture?.initialiser();
    await window.APropos?.initialiser();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();
