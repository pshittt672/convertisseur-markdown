# Convertisseur Markdown — notes de développement

Présentation pour les utilisateurs : [README.md](README.md). Conception : [ANALYSE_PROJET.md](ANALYSE_PROJET.md).
Politique de sécurité : [POLITIQUE_SECURITE.md](POLITIQUE_SECURITE.md).

## Organisation

| Dossier | Rôle |
|---|---|
| `dist/` | interface (JavaScript sans framework, polices Outfit et Roboto embarquées) |
| `src-tauri/src/` | partie Rust : chemins validés, lancement du moteur et de Claude Code, réglages, politique |
| `moteur/` | sources du moteur Python (`convertir.py`, `mise_en_page.py`, `diagnostic.py`, `reference.py`, `controle.py`) et ses tests |
| `outils/preparer-moteur.ps1` | assemble le moteur intégré dans `src-tauri/moteur/` (exclu du dépôt) |
| `tests-ui/` | tests de l'interface (Node + jsdom) |

## Développement

```powershell
npm install
powershell -ExecutionPolicy Bypass -File outils\preparer-moteur.ps1
npm run tauri dev
```

- `preparer-moteur.ps1 -Verrouiller` recalcule `moteur\requirements.lock` (versions et empreintes) après une
  modification de `moteur\requirements.txt` ou de `moteur\contraintes.txt`.
- Tesseract doit être installé sur le poste de développement (`winget install --id UB-Mannheim.TesseractOCR -e`),
  avec les langues `fra` et `eng` : le script en copie l'exécutable, les 26 bibliothèques nécessaires et les langues.
- Après une modification d'un script du moteur, relancer `preparer-moteur.ps1` (ou copier le script dans
  `src-tauri\moteur\scripts\`).
- Le skill `convertir-md` garde sa propre copie de `convertir.py` et `mise_en_page.py` : reporter à la main les
  améliorations utiles dans les deux sens (fichier `moteur\MOTEUR_VERSION`).

## Tests

```powershell
npm run test:ui
cd src-tauri; cargo test --lib
python -I -m unittest discover -s moteur/tests -t moteur/tests
```

## Publication et envoi au dépôt

```powershell
powershell -ExecutionPolicy Bypass -File C:\Dev\socle-perso\publier.ps1 C:\Dev\convertisseur-markdown -Type mineure
powershell -ExecutionPolicy Bypass -File C:\Dev\socle-perso\envoyer.ps1 C:\Dev\convertisseur-markdown
```

`publier.ps1` augmente la version, construit et signe l'installateur ; `envoyer.ps1` envoie l'état actuel au dépôt
GitHub en un seul commit. Lancer `preparer-moteur.ps1` avant toute publication. Joindre l'installateur signé aux
Releases GitHub à la main.
