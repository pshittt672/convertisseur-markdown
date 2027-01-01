# Convertisseur Markdown

Logiciel Windows qui convertit vos documents **PDF, Word (.docx) et Excel (.xlsx)** en fichiers **Markdown (.md)**,
**entièrement sur votre poste**, y compris les **PDF scannés grâce à la reconnaissance de texte (OCR)**. Il corrige
automatiquement la mise en forme et vous signale les fichiers qui restent à revoir.

- **Conversion locale** : aucun envoi de vos documents ; le moteur de conversion (Python, MarkItDown, PyMuPDF,
  Tesseract) est intégré au logiciel. Rien à installer pour convertir.
- **Reconnaissance de texte (OCR) des PDF scannés** : les pages qui ne contiennent qu'une image (scan,
  photocopie) sont lues automatiquement par Tesseract, en français et en anglais, sur votre poste. Le texte
  reconnu peut contenir des erreurs, surtout sur les chiffres et les noms propres : ces fichiers sont marqués
  « À revoir ».
- **Corrections automatiques** : tableaux reconstruits, cadres des documents Google Docs ou Slides, texte
  justifié recollé, liens coupés réparés, caractères parasites retirés.
- **Diagnostic** : chaque `.md` est vérifié (pages scannées, images non converties, absence de titres, texte
  haché, tableau douteux, restes de conversion) et marqué « Correct » ou « À revoir ».
- **Protection de votre travail** : un `.md` existant n'est jamais remplacé sans votre confirmation.
- **Relecture facultative par Claude Code** : pour les fichiers que vous choisissez, sur confirmation à chaque fois.

## Installation

1. Téléchargez l'installateur depuis la page **Releases** du dépôt.
2. Vérifiez-le :
   - **signature** : clic droit sur le fichier → Propriétés → Signatures numériques → Détails : la signature doit
     être indiquée comme valide ;
   - **empreinte** : dans PowerShell, `Get-FileHash .\ConvertisseurMarkdown_*_x64-setup.exe` doit donner
     l'empreinte SHA-256 publiée avec la release.
3. Lancez-le. Windows SmartScreen peut afficher un avertissement pour les premières versions : « Informations
   complémentaires », vérifiez que l'éditeur affiché est celui de la signature, puis « Exécuter quand même ».
   N'installez jamais un installateur sans signature valide ou dont l'empreinte ne correspond pas.

Configuration requise : Windows 10 ou 11, 64 bits.

### Prérequis facultatif : Claude Code (pour la relecture seulement)

La relecture utilise [Claude Code](https://code.claude.com/docs/en/setup), à installer vous-même et à connecter à
votre propre compte Claude. Le logiciel détecte s'il est présent ; sinon, le bouton « Comment installer Claude
Code » ouvre la page officielle. Si la connexion à votre compte a expiré, le bouton devient « Se reconnecter à
Claude ». Sans Claude Code, tout le reste fonctionne.

## Utilisation

1. **＋ Fichiers** ou **＋ Dossier** (case « Sous-dossiers » pour inclure les sous-dossiers).
2. **Convertir** : chaque `.md` est écrit à côté de son document d'origine.
3. Filtrez **À revoir** ; cliquez sur une ligne pour voir les alertes expliquées, un aperçu du `.md`, et les boutons
   « Ouvrir le .md », « Afficher dans le dossier », « Reconvertir ».
4. Facultatif : cochez des fichiers, puis **Faire relire par Claude**. Chaque document est relu deux fois, par groupes
   de 10 pages, puis comparé automatiquement à l'original. Résultat : « Contrôlé » (aucun écart de nombre ou de mot
   détecté) ou « À vérifier », avec la liste des écarts page par page. Aucun des deux ne garantit un .md parfait.

## Confidentialité

- La conversion, les corrections et le diagnostic ne quittent jamais votre poste.
- **Relecture** : le contenu des `.md` cochés et de leur original (texte et images de toutes les pages d'un PDF)
  est envoyé à Anthropic par Claude Code, avec votre compte, après confirmation et sous votre responsabilité.
  Claude Code est lancé avec le modèle Opus 5.6, en mode restreint, sans aucun outil d'exécution de programme, sur des copies placées dans un
  dossier temporaire ; seuls les `.md` qu'il a modifiés sont recopiés, et seulement si la relecture a réussi.
- Détails : [POLITIQUE_SECURITE.md](POLITIQUE_SECURITE.md) (également consultable et imprimable dans le logiciel).

## Construire le logiciel

Prérequis : Node.js, Rust, Tauri 2, Python 3.14 (pour préparer le moteur), Tesseract installé dans
`C:\Program Files\Tesseract-OCR` avec les langues `fra` et `eng`.

```powershell
npm install
powershell -ExecutionPolicy Bypass -File outils\preparer-moteur.ps1
npm run tauri dev
```

`preparer-moteur.ps1` télécharge Python « embeddable » depuis python.org (empreinte SHA-256 vérifiée), installe les
bibliothèques aux versions figées de `moteur\requirements.lock` (empreintes vérifiées) et copie Tesseract.

Tests : `npm run test:ui`, `cargo test --lib` (dans `src-tauri`), `python -I -m unittest discover -s moteur/tests -t moteur/tests`.

## Licence

**AGPL-3.0** (voir [LICENSE](LICENSE)), notamment parce que le logiciel utilise PyMuPDF, distribué sous AGPL-3.0.
Les licences des composants tiers sont livrées avec le logiciel et listées dans « À propos ».
