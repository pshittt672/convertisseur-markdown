#!/usr/bin/env python3
"""Prépare l'original de chaque document pour la relecture : texte page par page et images des pages.

La relecture compare ainsi le .md à ces fichiers en les lisant, sans lancer aucun programme.

Usage : python reference.py --json --sortie DOSSIER [--pages 20] DOCUMENT [...]
        une ligne JSON {"source", "texte", "images", "erreur"} par document.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

from defusedxml import ElementTree  # refuse les entités XML et les « bombes » d'expansion

# Le module voisin garde.py doit être trouvé même en mode isolé (-I).
_DOSSIER = str(Path(__file__).resolve().parent)
if _DOSSIER not in sys.path:
    sys.path.insert(0, _DOSSIER)

from garde import MAX_LIGNES_FEUILLE, chemin_systeme, verifier_document, verifier_feuille  # noqa: E402

for flux in (sys.stdout, sys.stderr):
    try:
        flux.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

DPI_IMAGES = 100
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def texte_pdf(source: Path, dossier: Path, pages_max: int) -> tuple[str, list[str]]:
    import pymupdf
    with pymupdf.open(chemin_systeme(source)) as doc:
        if doc.needs_pass:
            raise ValueError("PDF protégé par mot de passe : impossible de le lire sans le mot de passe")
        morceaux, images = [], []
        for i, page in enumerate(doc):
            morceaux.append(f"--- Page {i + 1} ---\n{page.get_text('text').strip()}")
            if i < pages_max:
                image = dossier / f"page-{i + 1:03d}.png"
                page.get_pixmap(dpi=DPI_IMAGES).save(str(image))
                images.append(str(image))
        return "\n\n".join(morceaux) + "\n", images


def texte_docx(source: Path) -> str:
    """Texte brut des paragraphes (XML lu par defusedxml : entités et expansions refusées)."""
    with zipfile.ZipFile(chemin_systeme(source)) as z:
        racine = ElementTree.fromstring(z.read("word/document.xml"))
    paragraphes = ["".join(t.text or "" for t in p.iter(f"{W}t")) for p in racine.iter(f"{W}p")]
    return "\n".join(p for p in paragraphes if p.strip()) + "\n"


def texte_xlsx(source: Path) -> str:
    import openpyxl
    classeur = openpyxl.load_workbook(chemin_systeme(source), read_only=True, data_only=True)
    try:
        morceaux = []
        for feuille in classeur.worksheets:
            verifier_feuille(feuille)
            lignes = []
            for i, r in enumerate(feuille.iter_rows(values_only=True)):
                if i >= MAX_LIGNES_FEUILLE:
                    raise ValueError(f"Feuille « {feuille.title} » trop longue : plus de {MAX_LIGNES_FEUILLE} lignes")
                lignes.append("\t".join("" if v is None else str(v) for v in r))
            morceaux.append(f"--- Feuille {feuille.title} ---\n" + "\n".join(l for l in lignes if l.strip()))
        return "\n\n".join(morceaux) + "\n"
    finally:
        classeur.close()


def preparer(source: Path, sortie: Path, numero: int, pages_max: int) -> dict:
    r = {"source": str(source), "texte": None, "images": [], "erreur": None}
    dossier = sortie / f"{numero:03d}-{source.stem[:60]}"
    try:
        dossier.mkdir(parents=True, exist_ok=True)
        verifier_document(chemin_systeme(source))
        ext = source.suffix.lower()
        if ext == ".pdf":
            texte, r["images"] = texte_pdf(source, dossier, pages_max)
        elif ext == ".docx":
            texte = texte_docx(source)
        elif ext == ".xlsx":
            texte = texte_xlsx(source)
        else:
            raise ValueError("format non pris en charge")
        fichier = dossier / "texte.txt"
        fichier.write_text(texte, encoding="utf-8")
        r["texte"] = str(fichier)
    except Exception as exc:
        r["erreur"] = str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__}: {exc}"
    return r


def main() -> int:
    parser = argparse.ArgumentParser(description="Prépare l'original des documents pour la relecture.")
    parser.add_argument("documents", nargs="+")
    parser.add_argument("--sortie", required=True)
    parser.add_argument("--pages", type=int, default=20, help="Nombre maximal de pages rendues en image")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    sortie = Path(args.sortie)
    for i, brut in enumerate(args.documents, start=1):
        r = preparer(Path(brut), sortie, i, max(0, args.pages))
        print(json.dumps(r, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
