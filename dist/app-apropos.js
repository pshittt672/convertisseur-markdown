// Convertisseur Markdown — fenêtres « À propos » et « Sécurité et confidentialité » (politique imprimable).
// La politique vient de POLITIQUE_SECURITE.md, embarqué dans le logiciel (source unique) ; elle est affichée
// élément par élément, sans jamais interpréter son texte comme du HTML.
(() => {
  "use strict";
  const App = window.App;
  const NOM = "Convertisseur Markdown";

  const COMPOSANTS = [
    ["Python 3.14 (version intégrée)", "licence PSF"],
    ["MarkItDown", "MIT"],
    ["PyMuPDF", "AGPL-3.0"],
    ["pdfminer.six, pdfplumber, openpyxl, mammoth", "MIT / BSD"],
    ["Tesseract et ses données de langue", "Apache-2.0"],
    ["Bibliothèques de Tesseract (Leptonica, LibTIFF, OpenSSL, zlib…)", "BSD, MIT, Apache-2.0, Zlib et apparentées"],
    ["JBIG-KIT et GNU libiconv (sources dans le dossier sources-tierces du moteur)", "GPL-2.0+ et LGPL-2.1+"],
    ["Polices Outfit et Roboto", "SIL Open Font License 1.1"],
    ["Tauri", "MIT / Apache-2.0"],
  ];

  let version = "";

  // ------------------------------------------------------------------ rendu sûr du Markdown de la politique
  function rendrePolitique(texte) {
    const racine = App.element("div", { classe: "politique" });
    let liste = null;
    let tableau = null;
    let paragraphe = [];
    const finirParagraphe = () => {
      if (paragraphe.length) racine.append(App.element("p", {}, paragraphe.join(" ")));
      paragraphe = [];
    };
    const finirBlocs = () => { finirParagraphe(); liste = null; tableau = null; };
    for (const brute of String(texte).split(/\r?\n/)) {
      const l = brute.trim();
      if (!l) { finirBlocs(); continue; }
      if (l.startsWith("# ")) { finirBlocs(); racine.append(App.element("h2", {}, l.slice(2))); continue; }
      if (l.startsWith("## ")) { finirBlocs(); racine.append(App.element("h3", {}, l.slice(3))); continue; }
      if (l.startsWith("|")) {
        finirParagraphe();
        liste = null;
        if (/^\|[\s:|-]+\|$/.test(l)) continue; // ligne de séparation
        const cellules = l.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        if (!tableau) {
          tableau = App.element("table");
          racine.append(tableau);
          const tr = App.element("tr");
          for (const c of cellules) tr.append(App.element("th", {}, c));
          tableau.append(tr);
        } else {
          const tr = App.element("tr");
          for (const c of cellules) tr.append(App.element("td", {}, c));
          tableau.append(tr);
        }
        continue;
      }
      if (l.startsWith("- ")) {
        finirParagraphe();
        tableau = null;
        if (!liste) { liste = App.element("ul"); racine.append(liste); }
        liste.append(App.element("li", {}, l.slice(2)));
        continue;
      }
      if (liste && brute.startsWith("  ")) { liste.lastElementChild.textContent += " " + l; continue; }
      liste = null;
      tableau = null;
      paragraphe.push(l);
    }
    finirBlocs();
    return racine;
  }

  // ------------------------------------------------------------------ impression de la politique seule
  function imprimer(texte) {
    document.getElementById("impression")?.remove();
    const zone = App.element("div", { id: "impression" });
    const tete = App.element("div", { classe: "entete-impression" });
    const versionPolitique = (String(texte).match(/Version de la politique : (\d+)/) || [])[1] || "?";
    tete.append(App.element("strong", {}, NOM),
      App.element("span", {}, ` — politique de sécurité, version ${versionPolitique} — logiciel version ${version || "?"} — imprimé le ${new Date().toLocaleDateString("fr-FR")}`));
    zone.append(tete, rendrePolitique(texte));
    document.body.append(zone);
    document.body.classList.add("impression-politique");
    const retirer = () => {
      zone.remove();
      document.body.classList.remove("impression-politique");
      window.removeEventListener("afterprint", retirer);
    };
    window.addEventListener("afterprint", retirer);
    window.print();
  }

  // ------------------------------------------------------------------ fenêtres
  async function aPropos() {
    const contenu = App.element("div", { classe: "a-propos" });
    contenu.append(App.element("p", {}, `${NOM} — version ${version || "inconnue"}`),
      App.element("p", { classe: "discret" }, "Conversion locale de documents PDF, Word et Excel en Markdown, avec reconnaissance de texte (OCR) des PDF scannés. © 2026 pshittt672 — licence AGPL-3.0."));
    contenu.append(App.element("h3", {}, "Composants et licences"));
    const comp = App.element("ul");
    for (const [n, l] of COMPOSANTS) comp.append(App.element("li", {}, `${n} — ${l}`));
    contenu.append(comp);
    await App.dialogue({ titre: "À propos", contenu, valeurAnnulation: undefined,
      boutons: [{ libelle: "Fermer", valeur: undefined, principal: true }] });
  }

  async function securite() {
    let texte;
    try {
      texte = await App.appeler("politique");
    } catch (e) {
      return App.avertir("Politique indisponible", String(e));
    }
    await App.dialogue({ titre: "Sécurité et confidentialité", contenu: rendrePolitique(texte), large: true,
      valeurAnnulation: undefined, boutons: [
        { libelle: "Imprimer", role: "imprimer", action: () => imprimer(texte) },
        { libelle: "Fermer", valeur: undefined, principal: true },
      ] });
  }

  let initialise = false;
  async function initialiser() {
    if (initialise) return;
    initialise = true;
    try { version = await window.__TAURI__.app.getVersion(); } catch { version = ""; }
    App.actions = App.actions || {};
    App.actions.aPropos = aPropos;
    App.actions.securite = securite;
  }

  window.APropos = { initialiser, rendrePolitique };
})();
