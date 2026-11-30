# Audit de sécurité — Convertisseur Markdown

## 1. En-tête

- Logiciel : Convertisseur Markdown · version auditée : 0.1.0 (arbre de travail, avant le premier commit)
- Date : 30/11/2026 · périmètre : `src-tauri/` (Rust, configuration, permissions), `dist/` (interface),
  `moteur/` (Python), `outils/preparer-moteur.ps1`, `POLITIQUE_SECURITE.md`
- Système couvert : Windows 10/11 64 bits (option Ubuntu sans objet)
- Audits précédents : aucun. Une relecture de code indépendante avait précédé l'audit (9 constats corrigés).

## 2. Méthode (six volets, § 12.2)

- **A. Revue de code indépendante** : auditeur distinct de l'auteur, lecture intégrale des fichiers du périmètre
  selon la grille § 12.3.
- **B. Vérification dans les composants** : sources des plugins Tauri utilisés (dialog, fs, opener) et de tauri ;
  `gen/schemas/acl-manifests.json` ; `cargo tree -e features`.
- **C. Dépendances** : `npm audit` ; `cargo audit` 0.23.0 ; `cargo tree --target x86_64-pc-windows-msvc` ;
  versions Python figées jugées sans outil dédié (pip-audit non installé).
- **D. Tests d'attaque** avec le Python intégré (3.14.10, `-I -S`) : fichiers Word avec entité externe et
  « billion laughs », Excel avec entité externe, PDF avec JavaScript et pièce jointe, fichier renommé, Excel à
  numéro de ligne aberrant, bombe de décompression, expression régulière sur adresse forgée, nom de fichier
  `--forcer.pdf`.
- **E. Tests Rust** : `cargo test --lib`, dont lien symbolique réellement créé.
- **F. Non-régression** : toutes les suites rejouées après les corrections.

## 3. Synthèse

| Gravité | Nombre | État |
|---|---|---|
| Critique | 0 | — |
| Élevée | 0 | — |
| Moyenne | 2 | corrigés (M1, M2) |
| Faible | 6 | 4 corrigés (F1–F4), 2 documentés (F5, F6) |
| Informative | 7 | I1 corrigé, les autres documentés ou acceptés |

Dépendances : npm 0 vulnérabilité ; Rust 0 vulnérabilité, 6 avertissements (crates non maintenues ou défaut de
solidité) sur des crates absentes de l'arbre Windows ; Python : aucune version connue comme vulnérable, jugement
fait sans base d'avis.

Suites finales : interface 35/35, Rust 37/37, Python 47/47.

## 4. Points vérifiés et confirmés sûrs

- Permissions : `core:default` sans lecture de fichiers active ; plugin fs non initialisé (aucune commande
  `plugin:fs`) ; `dialog:allow-open` n'ouvre aucun accès (protocole asset absent) ; aucune permission `opener:*`
  (ouverture seulement côté Rust, adresse fixe ou .md validé).
- CSP stricte ; aucune ressource extérieure ; polices embarquées.
- Interface : aucun `innerHTML`, `eval`, gestionnaire en ligne, stockage du navigateur ; texte inséré par
  `textContent` (tests).
- XML : entités externes et expansions refusées (conversion Word, Excel, préparation de l'original).
- Lancement des programmes : arguments séparés, aucun interpréteur de commandes, variables `PYTHON*` retirées,
  Python intégré isolé (`._pth`), groupe Windows qui arrête aussi les programmes lancés (test).
- Relecture : `--restricted --strict-mcp-config --no-session-persistence --tools Read,Edit,Write,Glob,Grep`, sur
  des copies dans un dossier temporaire ; aucun appel d'exécution constaté dans l'historique d'une relecture réelle.
- R11 : aucune attribution du code dans les fichiers destinés au dépôt ; mentions de Claude Code seulement
  fonctionnelles (décision du propriétaire).

## 5. Constats et corrections

| Id | Gravité | Constat | Correction | Test | État |
|---|---|---|---|---|---|
| M1 | Moyenne | Claude Code conservait l'historique de chaque relecture dans le profil | `--no-session-persistence` ; politique art. 7 | test des arguments de relecture | corrigé |
| M2 | Moyenne | Aucune limite : Excel à numéro de ligne aberrant, bombe de décompression Word (plusieurs Go en mémoire) | `moteur/garde.py` (200 Mo, décompression mesurée ≤ 60 Mo, ≤ 50 000 lignes) ; mémoire limitée à 3 Go par programme (groupe Windows) | tests `xlsx_ligne_aberrante` et `docx_bombe` (conversion et préparation de l'original) | corrigé (plafond mémoire sans test dédié) |
| F1 | Faible | Expression régulière à temps exponentiel dans la réparation des liens | séparateur non ambigu ; 200 adresses et 2 000 caractères au plus | test de temps linéaire | corrigé |
| F2 | Faible | Diagnostic hors du groupe Windows, non arrêtable | lancé et rattaché au groupe ; délai maximal de 30 s plus 5 s par fichier | tests de l'attente limitée (voir plus bas) | corrigé |
| F3 | Faible | Chemins relatifs acceptés ; un fichier `--forcer.pdf` lu comme une option | chemins complets exigés ; `--` avant les fichiers | `refuse_chemin_relatif`, tests d'arguments | corrigé |
| F4 | Faible | Une relecture pouvait écraser un .md modifié pendant qu'elle tournait | contenu mémorisé à la copie ; recopie refusée s'il a changé | test de recopie | corrigé |
| F5 | Faible | Images de l'OCR (`tess_…`) laissées après un arrêt brutal | politique art. 7 | — | documenté |
| F6 | Faible | La « liste de la session » n'est qu'une protection complémentaire ; diagnostic non soumis | politique art. 5 | — | accepté |
| I1 | Info | Licences de Tesseract et de ses 26 bibliothèques seulement « attendues » (GPL/LGPL : textes et sources) | licences vérifiées (paquets MSYS2, textes officiels), 30 textes dans `moteur/licences/tiers/`, sources de JBIG-KIT et GNU libiconv livrées avec empreintes vérifiées (`moteur/sources-tierces/`) | `test_licences.py` (4 tests) | corrigé |
| I2 | Info | Versions des DLL de Tesseract non inventoriées, copiées sans empreinte | politique art. 5 | — | accepté |
| I3 | Info | HTML brut possible dans les .md (inerte dans le logiciel) | politique art. 3 | — | documenté |
| I4 | Info | 6 avertissements cargo audit hors arbre Windows | — | — | accepté |
| I5 | Info | Table d'actions de l'interface avec prototype | — | — | accepté |
| I6 | Info | Informations techniques envoyées par Claude Code | politique art. 6 | — | documenté |
| I7 | Info | Les réglages ne sont supprimés à la désinstallation que si la case est cochée | politique art. 7 | — | documenté |

Constats mineurs de la relecture de code, corrigés après l'audit :

- **Chemins de plus de 260 caractères** dans `diagnostic.py` et `reference.py` : la fonction `chemin_systeme`, qui
  donne la forme `\\?\`, est maintenant dans `garde.py` et sert aux trois scripts. Tests :
  `test_chemin_long_lu_en_forme_longue` (diagnostic et préparation de l'original). Ces tests vérifient le chemin
  transmis à PyMuPDF, car le poste de développement accepte déjà les chemins longs (`LongPathsEnabled = 1`).
- **Erreurs autres que `OSError`** dans `diagnostic.py` : elles sont rattrapées fichier par fichier, et les fichiers
  suivants sont quand même diagnostiqués. Test : `test_erreur_inattendue_n_arrete_pas_les_autres_fichiers`.
- **Délai maximal du diagnostic** (complément de F2) : 30 s plus 5 s par fichier pour chaque lot. Au-delà, le
  diagnostic est arrêté. Un fichier sans résultat, faute de temps ou à cause d'un arrêt du moteur, affiche
  « Diagnostic impossible » avec la cause, au lieu de disparaître sans message. Tests :
  `attente_limitee_arrete_un_programme_trop_long`, `attente_limitee_rend_toute_la_sortie`,
  `diagnostics_manquants_signales`, `delai_du_diagnostic_selon_le_nombre_de_fichiers`.

Ces sept tests ont été vus en échec avant la correction.

- **Fichiers `.md.tmp` orphelins après un arrêt brutal** : le fichier temporaire porte maintenant un nom propre
  au logiciel (`….md.convertisseur-tmp`), dans le moteur comme dans la recopie après relecture. Un reste éventuel
  est supprimé à la conversion suivante du document, que son .md existe ou non. Le test a aussi révélé un défaut
  plus grave : un fichier `….md.tmp` appartenant à l'utilisateur, placé à côté du document, était écrasé puis
  déplacé, donc perdu, à la conversion ou à la recopie. Il n'est plus touché. Tests :
  `test_temporaire_orphelin_supprime_a_la_conversion`, `test_temporaire_orphelin_supprime_meme_si_le_md_existe`,
  `test_fichier_tmp_de_l_utilisateur_conserve`, `recopie_sans_toucher_au_fichier_tmp_de_l_utilisateur`, tous vus
  en échec avant la correction. Politique : version 4 (article 7).

Plus aucun constat mineur n'est ouvert.

Remarque de méthode : les tests de F3 (`refuse_chemin_relatif`, qui passait déjà), du groupe Windows, des lignes
d'échec et du piège Word de la préparation de l'original ont été écrits en même temps que le code et n'ont pas été
vus en échec.

## 6. Exactitude de la politique

Treize formulations corrigées dans la version 3 : réglages et données techniques de WebView2, contenu et durée de
vie du dossier temporaire, page web ouverte par l'aide, portée de la « liste de la session », programmes réellement
lancés (Tesseract, `claude --version`), empreintes limitées à Python et ses bibliothèques, arrêt des diagnostics,
limites contre les documents piégés, confinement « selon la documentation de Claude Code », données techniques
envoyées, recopie par groupe, désinstallation, historique de Claude Code et fichiers de l'OCR.

## 7. Fichiers modifiés après l'audit

`src-tauri/src/claude.rs`, `src-tauri/src/lib.rs`, `src-tauri/src/moteur.rs`, `src-tauri/src/chemins.rs`,
`moteur/garde.py` (nouveau), `moteur/convertir.py`, `moteur/reference.py`, `moteur/mise_en_page.py`,
`moteur/tests/*`, `outils/preparer-moteur.ps1`, `POLITIQUE_SECURITE.md` ; pour I1 :
`moteur/licences/TESSERACT-ET-BIBLIOTHEQUES.md`, `moteur/licences/tiers/`, `moteur/sources-tierces/`,
`moteur/tests/test_licences.py`, `dist/app-apropos.js`, `tests-ui/apropos.test.js`.

## 8. Limites et points résiduels acceptés

- Audit du code source et des dépendances au 30/11/2026, pas un test d'intrusion des binaires ; aucun installateur
  construit ni signé pendant l'audit.
- Claude Code n'a pas été lancé par l'auditeur : le confinement repose sur sa documentation et sur l'historique
  d'une relecture réelle.
- Résultats de npm audit et cargo audit valables à leur date ; dépendances Python jugées sans base d'avis.
- La relecture envoie des contenus à un service en ligne, sous la responsabilité de l'utilisateur.
- Les .md produits sont en clair, comme les originaux.
- Cet audit n'est pas une certification et ne remplace pas un avis juridique (licences, I1). Pour GNU libiconv, la
  correspondance entre la DLL et les sources fournies est déduite (recette et compilateur), sans comparaison octet
  pour octet ; pour winpthreads, libdeflate et LERC, la version n'est pas inscrite dans la DLL.

## 9. Remarque pour les autres logiciels personnels

Le groupe Windows (Job Object) avec plafond de mémoire, la vérification de décompression et le séparateur `--`
avant les fichiers sont réutilisables pour tout logiciel qui lance des programmes externes sur des fichiers choisis
par l'utilisateur.
