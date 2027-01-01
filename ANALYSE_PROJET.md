# Convertisseur Markdown — analyse du projet (document de conception)

Version du document : 2 · date : 29/11/2026 · statut : **validé par l'auteur le 29/11/2026** (points du § 11 compris)
Dépôt : https://github.com/pshittt672/convertisseur-markdown (public) · licence : **AGPL-3.0**

## 1. Intention

Un petit logiciel Windows qui convertit en Markdown (`.md`) des documents `.pdf`, `.docx` et `.xlsx`,
**entièrement sur le poste**, applique des corrections automatiques de mise en forme, **signale les
`.md` qui gardent des défauts**, et laisse l'utilisateur décider, document par document et sous sa
responsabilité, d'en faire relire certains par Claude Code.

Le besoin est né d'un usage réel : convertir des dossiers de documents de cours (philosophie, HLP).
MarkItDown seul produit des tableaux mélangés, du texte haché et des sauts de page parasites ; les
corrections automatiques en règlent une grande partie, le reste demande un jugement (titres, images,
fautes de frappe), d'où la relecture par Claude Code, facultative.

**Priorité : la protection des données.** La conversion, les corrections et le diagnostic ne quittent
jamais le poste. Le seul envoi possible vers l'extérieur est la relecture par Claude Code, déclenchée
par l'utilisateur après avertissement.

Utilisateurs : l'auteur, puis toute personne qui télécharge le logiciel depuis GitHub.

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs**
1. Ajouter un ou plusieurs fichiers, ou un dossier (sous-dossiers compris si la case est cochée).
2. Convertir **hors ligne**, avec un moteur intégré : MarkItDown, méthode « tableaux » ou « cadres »,
   nettoyage, garde-fou contre la perte de texte, **OCR intégré** pour les PDF scannés.
3. **Alerter** sur chaque `.md` qui garde des défauts détectables, avec le détail de chaque alerte.
4. Proposer la relecture par Claude Code des fichiers cochés, avec avertissement clair, puis rediagnostiquer.
5. Fonctionner **dès l'installation** : aucun prérequis pour convertir.
6. Interface sobre et soignée : direction **D « Atelier clair »** validée sur maquette.

**Non-objectifs (version 1)**
- Éditer le Markdown dans le logiciel.
- Installer ou configurer Claude Code (le logiciel le détecte et renvoie à la documentation officielle).
- Glisser-déposer (la skill impose `dragDropEnabled: false` ; ajout possible plus tard).
- Version Ubuntu ou macOS, mise à jour automatique.

**Anti-objectifs (échec même si « ça marche »)**
- Écraser un `.md` existant sans l'accord explicite de l'utilisateur.
- Envoyer un document hors du poste sans un clic explicite, après avertissement.
- Une connexion réseau, quelle qu'elle soit, pendant la conversion.
- Une fenêtre qui se fige pendant une conversion.
- Une alerte vague (« problème de mise en forme ») sans dire quoi.

## 3. Approches envisagées (choix final de l'auteur : n° 1)

| # | Approche | Pour | Contre |
|---|---|---|---|
| **1** | **Moteur Python et bibliothèques intégrés à l'installateur** | **aucun prérequis ; versions figées, résultat stable ; aucun téléchargement : conversion 100 % locale** | **installateur lourd (estimation non mesurée : 120 à 200 Mo avec l'OCR)** |
| 2 | Python de l'utilisateur, installé depuis le logiciel | installateur léger | téléchargements (winget, pip), points de panne ; abandonnée par l'auteur au profit de la protection des données |
| 3 | Tout en Rust | aucune dépendance | bibliothèques PDF bien moins complètes : écartée |

### 3.1 Façon d'intégrer Python (choix du constructeur, proposé)
- **Python « embeddable » officiel** (archive python.org pour Windows 64 bits, licence PSF) + bibliothèques
  installées une fois, aux versions figées, dans `moteur\site-packages`, le tout livré comme **ressources
  Tauri**. Écarté : PyInstaller, dont les exécutables déclenchent souvent de faux positifs des antivirus.
- **Tesseract intégré** (licence Apache-2.0) avec les données `fra` et `eng` (licence Apache-2.0), pour que
  l'OCR fonctionne aussi hors ligne et sans installation. À confirmer en recette : taille ajoutée et
  fonctionnement depuis un dossier sans droits d'écriture.
- Réduction de taille possible : remplacer la lecture `.xlsx` de MarkItDown (pandas, numpy) par openpyxl
  seul, si le résultat est identique en recette.

## 4. Architecture

```
Fenêtre (dist/, JavaScript sans framework)
   │  invoke / événements Tauri
   ▼
Rust (src-tauri) : commandes à liste fixe, aucun shell
   ├─ lister_entrees   → développe les dossiers (récursif si demandé), filtre .pdf/.docx/.xlsx
   ├─ convertir        → « moteur\python\python.exe -I -S moteur\convertir.py --json … », relaie chaque ligne
   ├─ diagnostiquer    → « … moteur\diagnostic.py --json <md> »
   ├─ claude_etat      → présence et connexion de `claude` (`claude --version`, `claude auth status`)
   ├─ reconnecter_claude → `claude auth login` dans sa propre fenêtre, sur clic
   ├─ relire           → sur clic, document par document : « reference.py » (texte et images de toutes les pages),
   │                     .md découpé par 10 pages, « claude -p <consigne> … » deux fois par partie dans un dossier
   │                     temporaire, puis « controle.py » (nombres, mots, images ; sans IA)
   ├─ annuler          → arrête le processus en cours
   ├─ lire_debut_md    → 200 premières lignes d'un .md de la liste (aperçu)
   └─ ouvrir / montrer → ouvre un .md / le montre dans l'Explorateur
```

- Programmes lancés par `std::process::Command`, **arguments séparés**, aucun shell, console masquée
  (`CREATE_NO_WINDOW`, comme Montage vidéo). Seuls deux programmes : le Python **intégré** (chemin fixe
  dans les ressources) et `claude`.
- Le moteur intégré est lancé avec un environnement contrôlé : `PYTHONNOUSERSITE=1`, chemins de
  bibliothèques limités au dossier `moteur\`, aucun accès aux bibliothèques du Python éventuellement
  installé sur le poste.
- Le moteur n'effectue **aucun accès réseau** (MarkItDown est utilisé uniquement sur des fichiers locaux) ;
  un test le vérifie (§ 10).
- **Moteur** : copie de `convertir.py`, `mise_en_page.py` et du nouveau `diagnostic.py`, versionnée dans
  le dépôt (`moteur\`, fichier `MOTEUR_VERSION`). Le skill `convertir-md` de l'auteur garde sa copie ; les
  améliorations se reportent à la main.
- Tauri n'écrit aucun `.md` lui-même : le moteur écrit à côté de chaque original.

### 4.1 Moteur : évolutions par rapport au skill
1. `convertir.py --json` : une ligne JSON par fichier
   `{"source","cible","statut":"ok|existant|echec","methode","avertissement","erreur","alertes":[…]}`.
2. **Protection des `.md` existants** : sans `--forcer`, un `.md` existant n'est **jamais** remplacé,
   quelle que soit sa date (statut `existant`, diagnostiqué quand même). `--forcer` n'est utilisé que par
   « Reconvertir », après confirmation.
3. `diagnostic.py` (nouveau) : analyse un `.md` (et son original s'il existe), renvoie les alertes.
4. Chemin de Tesseract fourni par le logiciel (ressources), plus de recherche dans `Program Files`.

### 4.2 Alertes (règles et seuils proposés, ajustables en recette)

| Code | Alerte affichée | Détection |
|---|---|---|
| `mise_en_page_ecartee` | « Mise en page non corrigée : du texte aurait été perdu » | avertissement du garde-fou |
| `pdf_scanne` | « PDF scanné : texte reconnu automatiquement, vérifier chiffres et noms propres » | méthode OCR |
| `images` | « N images non converties » | images > 40 × 40 pt dans le PDF, hors images répétées sur chaque page |
| `sans_titre` | « Aucun titre détecté » | aucune ligne `#` et plus de 400 mots |
| `texte_hache` | « Texte haché : N lignes très courtes » | > 30 % des lignes non vides de moins de 25 caractères, hors listes et tableaux |
| `tableau_douteux` | « Tableau douteux (ligne L) » | > 50 % de cellules vides, ou lignes de longueurs incohérentes |
| `restes` | « Restes de conversion : … » | `\x0c`, caractères d'usage privé, ligatures, `\u200b`, adresse web coupée |

Sans alerte : « Correct » ; au moins une : « À revoir ».

### 4.3 Claude Code (facultatif)
- Le logiciel détecte sa présence et sa connexion. S'il est déconnecté, le bouton devient « Se reconnecter à
  Claude » et lance `claude auth login` dans une fenêtre visible (un code peut être à y coller). S'il manque, le bouton « Faire relire par Claude » est
  remplacé par « Comment installer Claude Code » : ouvre la page officielle d'Anthropic et affiche la
  commande à copier ; **l'utilisateur l'installe lui-même** (le logiciel n'exécute aucun script téléchargé).
- Prérequis éventuels de Claude Code (par exemple Git pour Windows) : vérifiés et signalés de la même
  façon, d'après la documentation officielle consultée au moment du développement.

## 5. Écran principal (direction D « Atelier clair »)

```
┌ Convertisseur Markdown — version 1.0.0 ─────────────────────────────── [⛶] ┐
│ [Tous 4 | À revoir 2 | Corrects 1 | En cours 1]   ☑ Sous-dossiers           │
│                                    [＋ Fichiers] [＋ Dossier] [Convertir]   │
│ ☐ Programme de philosophie.pdf   Aucune alerte             ● Correct       │
│ ☑ DECAPE - Exemple sujet.pdf     12 images · aucun titre   ● À revoir      │
│ ☑ Cours scanné Rousseau.pdf      PDF scanné                ● À revoir      │
│ ☐ Grille d'évaluation HLP.docx   ▬▬▬▬▭▭ conversion…         ● En cours      │
│ 2 cochés pour la relecture   [Ouvrir le dossier] [Faire relire par Claude] │
└─────────────────────────────────────────────────────────────────────────────┘
```

- **Clic sur une ligne** : panneau de détail à droite — alertes expliquées, méthode, aperçu du début du
  `.md`, « Ouvrir le .md », « Afficher dans le dossier », « Reconvertir » (confirmation : « Le .md
  actuel, peut-être corrigé à la main, sera remplacé »).
- États : Ajouté · En cours · Correct · À revoir · .md existant · Échec · Relecture… · Contrôlé · À vérifier.
- **Relecture** : à **chaque** lancement, fenêtre de confirmation qui liste les fichiers concernés et
  rappelle que **leur contenu et celui de leurs originaux seront envoyés à Anthropic, service en ligne,
  via le compte Claude de l'utilisateur, sous sa responsabilité** ; case « Je comprends » à cocher avant
  de pouvoir confirmer. Progression par fichier si la sortie `stream-json` de Claude Code le permet
  (à vérifier), sinon indicateur d'activité ; bouton « Arrêter » ; compte rendu dans le panneau de détail ;
  fichier rediagnostiqué.
- Consigne envoyée à Claude Code : celle de `clic-droit.ps1` (comparer à l'original, corriger titres,
  tableaux, listes, coupures, images porteuses de texte, fautes évidentes hors citations, ne rien
  inventer ni supprimer, ne modifier que les `.md` listés, compte rendu en français). Modèle
  imposé : Opus 5.6 (précision avant rapidité). Outils permis :
  `Read Edit Write Glob Grep` et `Bash` limité au Python intégré ; mode `acceptEdits` ; dossier du fichier.
- Style : Outfit (repli Roboto) **embarquées** ; texte 13 px ; fond `#FBFBFC`, encre `#1E2230`,
  accent `#5B5BD6`, succès `#17794A`, alerte `#B45309`, erreur à définir (contraste AA).
- Mouvement (apple-design) : réponse à l'appui ; panneau de détail en ressort amorti sans rebond,
  interruptible, sortie par le même côté ; changements d'état en fondu ; `prefers-reduced-motion`
  respecté.
- Obligatoires de la skill : version dans le titre, plein écran (F11 / Échap), « À propos »,
  « Sécurité et confidentialité » imprimable, aucune fenêtre ni info-bulle du navigateur, taille du
  texte réglable, tout au clavier.

## 6. Données

- **Aucune donnée conservée** : la liste vit en mémoire et disparaît à la fermeture. Les `.md` sont
  écrits à côté des originaux, en clair, comme les originaux.
- `reglages.json` (`appDataDir`) : case « Sous-dossiers », dernier dossier ouvert, taille du texte.
- Journal technique (`appLogDir`) : erreurs et durées, **sans nom de fichier ni contenu**.
- Aucun fichier temporaire du moteur hors du dossier temporaire de Windows ; ceux qu'il crée (images
  pour l'OCR) sont supprimés à la fin de chaque fichier.

## 7. Application des règles de la skill `crea-app-perso`

| Règle | Application |
|---|---|
| R1 aucun réseau | **Appliquée pour tout le logiciel et le moteur.** Seule exception : dérogation D2 (relecture par Claude Code, sur clic). |
| R2 espace · R5 chiffrement · R6 synchronisation | **Sans objet** : aucune donnée conservée. |
| R3 · R4 · R8 | Appliquées. |
| R7 autorisations minimales, CSP | Appliquée ; aucun plugin `fs`, `shell` ni `http` ; commandes Rust à liste fixe. |
| R9 version, signature, diffusion | Appliquée (`publier.ps1`) ; l'installateur signé est aussi joint aux Releases GitHub. Le Python intégré et ses DLL sont signés par leurs éditeurs ; l'installateur est signé par l'auteur. |
| R10 documentation et audit | Appliquée. |
| R11 | Lecture validée par l'auteur : « Claude Code » nommé seulement là où l'utilisateur en a besoin (interface, README, politique) ; aucune mention ailleurs (commits, auteurs, branches, notes de version, commentaires du code). `CLAUDE.md` et `.claude/` exclus du dépôt. |
| § 4 dépôt privé | Dépôt public validé par l'auteur : aucune clé dans le logiciel. |
| § 9 bis fonctions communes | Sans objet pour .docx/.odt, exports, imports métier, code de gestion ; impression conservée pour la politique. |

## 8. Dérogations (à valider par écrit)

| # | Dérogation | Limites |
|---|---|---|
| D1 | Lancer depuis Rust le Python intégré et `claude` | chemins et arguments fixes ; aucun shell ; chemins de documents validés côté Rust (existence, extension, pas de lien symbolique) |
| D2 | Envoi de documents à Anthropic par Claude Code | seulement sur clic, fichiers cochés, **confirmation à chaque relecture** avec case « Je comprends » ; choix et responsabilité de l'utilisateur, écrits dans la politique et le README |
| D3 | `opener` : ouvrir un `.md`, le montrer dans l'Explorateur | chemins `.md` de la liste de la session |

Risque résiduel à écrire : pendant une relecture, Claude Code peut modifier des fichiers du dossier sans
confirmation (consigne limitée aux `.md` listés, non garantie techniquement).

## 9. Licence et publication

- **AGPL-3.0** pour tout le dépôt (PyMuPDF 2.1 : « Dual Licensed - GNU AFFERO GPL 3.0 or Artifex
  Commercial License », lu dans ses métadonnées le 29/11/2026). MarkItDown 0.1.9 (MIT), pdfminer.six (MIT),
  mammoth (BSD-2), openpyxl (MIT), pandas (BSD-3), Python (PSF), Tesseract et ses données (Apache-2.0,
  à confirmer à la lecture de leurs fichiers de licence) : compatibles. Toutes les licences tierces sont
  jointes dans `moteur\licences\` et listées dans « À propos ».
- Polices Outfit et Roboto : licences lues dans leurs fichiers et jointes (SIL OFL et Apache-2.0 attendues).
- README GitHub en français : présentation, captures, installation, utilisation, **confidentialité**
  (tout est local, sauf la relecture facultative par Claude Code), Claude Code comme option, licence.
- Le dépôt ne contient pas le Python intégré ni les bibliothèques : un script de préparation
  (`preparer-moteur.ps1`) les télécharge aux versions figées, **vérifie leurs empreintes SHA-256**, et
  les place dans `src-tauri\moteur\` avant la construction.

## 10. Qualité

- Python : tests de `diagnostic.py` (chaque alerte déclenchée et non déclenchée), du format `--json`,
  de la protection des `.md` existants, et **test d'absence de réseau** (le moteur tourne avec les accès
  réseau bloqués et convertit quand même).
- Rust : validation des chemins, construction des arguments, environnement du processus, lecture des
  lignes JSON, détection de `claude` ; `cargo check`.
- JavaScript (Node + jsdom) : filtres, états, panneau de détail, confirmations (dont la case
  « Je comprends »), titre avec version, plein écran, absence de fenêtres natives, noms piégés échappés.
- Recette : **poste Windows sans Python ni Tesseract** (le logiciel doit tout faire seul) ; PDF simple,
  à tableaux, Google Docs à cadres, scanné ; `.docx` ; `.xlsx` ; `.md` déjà corrigé à la main ;
  taille réelle de l'installateur ; relecture par Claude sur un petit fichier fictif.

## 11. Points à valider par l'auteur

1. Dérogations D1 à D3 (§ 8) — la D4 (téléchargements) disparaît avec le moteur intégré.
2. Nom « Convertisseur Markdown », identifiant `fr.yanntanguy.app.convertisseurmd`,
   dossier `C:\Dev\convertisseur-markdown`.
3. Règles et seuils d'alerte (§ 4.2).
4. Protection des `.md` existants : jamais remplacés sans « Reconvertir » confirmé (§ 4.1).
5. Claude Code : détecté seulement, installation par l'utilisateur à partir de la page officielle (§ 4.3).
6. Tesseract intégré pour un OCR hors ligne, au prix d'un installateur plus lourd (§ 3.1).

## 12. Laissé au constructeur

Composants d'interface, valeurs exactes des ressorts, découpage des fichiers `dist/`, format des
événements Tauri, couleur d'erreur (contraste AA), textes d'aide, détail des versions figées.
