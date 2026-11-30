# Tesseract et ses bibliothèques (livrés dans le moteur intégré)

Tesseract 5.4.0 (compilation UB Mannheim pour Windows) est livré avec les 26 bibliothèques qu'il importe et les
données de langue `fra` et `eng`. Ces bibliothèques viennent des paquets MSYS2 (mingw-w64) : chaque fichier porte
la mention « Built by MSYS2 project ».

Vérification du 30/11/2026 :

- **Licences** : lues sur la page officielle de chaque paquet (packages.msys2.org), puis dans le texte de licence
  du projet. Pour JBIG-KIT, la licence a aussi été lue dans l'en-tête de son code source (`libjbig/jbig.c`).
- **Versions** : relevées avec `tesseract --version` et dans les fichiers eux-mêmes.
- **Textes de licence** : téléchargés depuis le dépôt officiel de chaque projet, à la version livrée quand elle est
  connue, et rangés dans `tiers/`.

| Composant | Fichier(s) livrés | Version | Licence vérifiée | Texte(s) dans `tiers/` |
|---|---|---|---|---|
| Tesseract OCR | `tesseract.exe`, `libtesseract-5.dll` | 5.4.0.20240606 | Apache-2.0 | `tesseract-LICENSE.txt` |
| Données de langue tessdata | `fra.traineddata`, `eng.traineddata` | — | Apache-2.0 | `tessdata-LICENSE.txt`, `tessdata_fast-LICENSE.txt` |
| Leptonica | `libleptonica-6.dll` | 1.84.1 | BSD-2-Clause | `leptonica-LICENSE.txt` |
| libarchive | `libarchive-13.dll` | 3.7.4 | BSD-2-Clause | `libarchive-COPYING.txt` |
| OpenSSL (libcrypto) | `libcrypto-3-x64.dll` | 3.3.1 | Apache-2.0 | `openssl-LICENSE.txt` |
| GCC, bibliothèques d'exécution | `libgcc_s_seh-1.dll`, `libstdc++-6.dll` | 14.1.0 | GPL-3.0-or-later WITH GCC-exception-3.1 | `gcc-COPYING3.txt`, `gcc-COPYING.RUNTIME.txt` |
| MinGW-w64 winpthreads | `libwinpthread-1.dll` | non inscrite (texte : branche principale) | MIT AND BSD-3-Clause | `winpthreads-COPYING.txt` |
| GNU libiconv | `libiconv-2.dll` | 1.17 (paquet MSYS2 1.17-4) | LGPL-2.1-or-later | `libiconv-COPYING.LIB.txt` |
| zlib | `zlib1.dll` | 1.3.1 | Zlib | `zlib-LICENSE.txt` |
| libpng | `libpng16-16.dll` | 1.6.43 | libpng-2.0 | `libpng-LICENSE.txt` |
| libjpeg-turbo | `libjpeg-8.dll` | 3.0.1 | IJG AND BSD-3-Clause AND Zlib | `libjpeg-turbo-LICENSE.md`, `libjpeg-turbo-README.ijg.txt` |
| LibTIFF | `libtiff-6.dll` | 4.6.0 | libtiff | `libtiff-LICENSE.md` |
| libwebp (avec libwebpmux et libsharpyuv) | `libwebp-7.dll`, `libwebpmux-3.dll`, `libsharpyuv-0.dll` | 1.4.0 | BSD-3-Clause, avec concession de brevets | `libwebp-COPYING.txt`, `libwebp-PATENTS.txt` |
| OpenJPEG | `libopenjp2-7.dll` | 2.5.2 | BSD-2-Clause | `openjpeg-LICENSE.txt` |
| giflib | `libgif-7.dll` | 5.2.1 | MIT | `giflib-COPYING.txt` |
| Expat | `libexpat-1.dll` | 2.6.2 | MIT | `expat-COPYING.txt` |
| bzip2 | `libbz2-1.dll` | 1.0.8 | bzip2-1.0.6 | `bzip2-LICENSE.txt` |
| LZ4 (bibliothèque) | `liblz4.dll` | 1.9.4 | BSD-2-Clause | `lz4-lib-LICENSE.txt` |
| XZ Utils (liblzma) | `liblzma-5.dll` | 5.6.2 | 0BSD | `xz-COPYING.txt`, `xz-COPYING.0BSD.txt` |
| Zstandard | `libzstd.dll` | 1.5.6 | BSD-3-Clause (licence choisie parmi BSD-3-Clause ou GPL-2.0) | `zstd-LICENSE.txt` |
| libdeflate | `libdeflate.dll` | non inscrite (texte : branche principale) | MIT | `libdeflate-COPYING.txt` |
| BLAKE2 (libb2) | `libb2-1.dll` | 0.98.1 | CC0-1.0 | `libb2-COPYING.txt` |
| JBIG-KIT | `libjbig-0.dll` | 2.1 (paquet MSYS2 2.1-5) | GPL-2.0-or-later | `jbigkit-COPYING.txt` |
| LERC | `libLerc.dll` | non inscrite (texte : branche principale) | Apache-2.0 | `lerc-LICENSE.txt`, `lerc-NOTICE.txt` |

Les paquets MSYS2 de XZ, LZ4, Zstandard et libiconv contiennent aussi des programmes sous GPL ou LGPL. Seules leurs
bibliothèques sont livrées, et elles sont sous les licences indiquées ci-dessus.

## Compatibilité avec la licence du logiciel (AGPL-3.0)

- Les licences Apache-2.0, BSD, MIT, Zlib, libpng, libtiff, bzip2, 0BSD et CC0 sont compatibles avec la GPL-3.0
  et l'AGPL-3.0.
- **JBIG-KIT** (GPL-2.0-or-later) est relié à tesseract.exe (Apache-2.0) par LibTIFF. Une GPL-2.0 *seule* aurait
  été incompatible avec l'Apache-2.0. La clause « or (at your option) any later version » permet de l'appliquer
  sous GPL-3.0, compatible avec l'Apache-2.0 et l'AGPL-3.0.
- **GNU libiconv** (LGPL-2.1-or-later) peut être reliée à un programme sous une autre licence, à condition de
  fournir ses sources (voir ci-dessous).
- **Bibliothèques d'exécution de GCC** : l'exception GCC 3.1 permet de les distribuer sans imposer la GPL au
  programme. Aucune source n'est exigée.

Tesseract est lancé comme un programme séparé du logiciel : il ne forme pas une même œuvre avec le moteur.

## Sources fournies (GPL et LGPL)

Le dossier `sources-tierces` du moteur intégré contient les sources complètes de JBIG-KIT et de GNU libiconv, à la
version exacte livrée. L'installateur les contient donc aussi. Le détail est dans le fichier `LISEZMOI.md` de ce
dossier.

Ce tableau rend compte de vérifications documentaires. Il ne constitue pas un avis juridique.
