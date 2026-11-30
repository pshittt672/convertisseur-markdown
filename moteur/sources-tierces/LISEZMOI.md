# Sources des composants sous GPL et LGPL

Le moteur intégré contient deux bibliothèques dont la licence oblige à fournir les sources avec le programme :

| Bibliothèque | Fichier livré | Licence | Sources fournies dans ce dossier |
|---|---|---|---|
| JBIG-KIT 2.1 | `tesseract\libjbig-0.dll` | GPL-2.0-or-later | `mingw-w64-jbigkit-2.1-5.src.tar.zst` |
| GNU libiconv 1.17 | `tesseract\libiconv-2.dll` | LGPL-2.1-or-later | `libiconv-1.17.tar.gz` et `libiconv-1.17-4-recette-msys2\` |

## Origine et correspondance

- **JBIG-KIT** : avant signature, la DLL livrée était identique octet pour octet (même empreinte SHA-256,
  `275a827b…`) à celle du paquet MSYS2 `mingw-w64-x86_64-jbigkit-2.1-5` (voir « Signature des DLL »).
  L'archive `mingw-w64-jbigkit-2.1-5.src.tar.zst` est l'archive de sources officielle de ce paquet (https://repo.msys2.org/mingw/sources/). Elle contient les sources d'origine
  (`jbigkit-2.1.tar.gz`), les correctifs et la recette de compilation (`PKGBUILD`).
- **GNU libiconv** : la DLL livrée vient du paquet MSYS2 `mingw-w64-x86_64-libiconv-1.17-4`. Ce paquet et son
  archive de sources ne sont plus proposés par MSYS2. Ce dossier en contient donc les éléments :
  - `libiconv-1.17.tar.gz` : les sources d'origine (https://ftp.gnu.org/pub/gnu/libiconv/), dont l'empreinte
    est celle qu'exige la recette ;
  - `libiconv-1.17-4-recette-msys2\` : la recette de compilation et les correctifs, tels qu'ils étaient dans le
    dépôt https://github.com/msys2/MINGW-packages (dossier `mingw-w64-libiconv`, révision `093ab1925338`, du
    02/02/2024).

  La correspondance avec la DLL est déduite de l'historique de la recette et du compilateur inscrit dans la DLL
  (GCC 13.2.0 Rev3). Elle n'a pas pu être vérifiée octet pour octet, faute de paquet encore disponible.

Les archives sont téléchargées par `outils\preparer-moteur.ps1`, qui vérifie leur empreinte SHA-256 avant de les
copier.

## Signature des DLL

À la construction de l'installateur, chaque DLL du moteur qui n'est pas signée reçoit la signature numérique de
l'éditeur du logiciel. Cette signature est ajoutée à la fin du fichier, sans changer le code compilé. L'empreinte
SHA-256 des DLL livrées est donc différente de celle des paquets MSYS2.

Vérification faite le 30/11/2026 sur `libjbig-0.dll`, après retrait de la signature avec `signtool remove /s`
(outil de Microsoft) : le fichier ne diffère de celui du paquet MSYS2 que par la somme de contrôle de l'en-tête
(1 octet, recalculée à la signature) et par 5 octets nuls ajoutés à la fin (alignement). Le code est identique.

## Recompiler

Les recettes sont prévues pour l'environnement MSYS2 (https://www.msys2.org/), avec la commande `makepkg-mingw`
lancée dans le dossier qui contient le fichier `PKGBUILD`.

Pour remplacer une bibliothèque, il suffit de remplacer la DLL correspondante dans le dossier `tesseract` du
logiciel installé, ce que la LGPL et la GPL autorisent.
