#!/usr/bin/env python3
"""Prépare l'original de chaque document pour la relecture : texte page par page et images des pages.

La relecture compare ainsi le .md à ces fichiers en les lisant, sans lancer aucun programme.

Usage : python reference.py --json --sortie DOSSIER DOCUMENT [...]
        une ligne JSON {"source", "texte", "images", "pages", "erreur"} par document ;
        "pages" (PDF seulement) : {"numero", "texte", "images"} pour chaque page.

La recherche des images significatives sert aussi à controle.py.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from collections import Counter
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

DPI_IMAGES = 150
PART_IMAGE_MIN = 0.03      # une image plus petite (en part de la page) est un décor : puce, logo
AGRANDI_MAX_PIXELS = 2000  # grand côté d'un agrandissement
AGRANDI_MAX_DPI = 300
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def images_significatives(doc) -> list[list]:
    """Pour chaque page d'un PDF, les zones des images incorporées visibles qui portent du contenu :
    au moins 3 % de la page, hors décors répétés sur plus de la moitié des pages (à partir de 3 pages)."""
    # Limite : les graphiques vectoriels (dessinés par des traits) ne sont pas détectés.
    import pymupdf
    pages = []
    for page in doc:
        vues = {}
        for info in page.get_image_info(hashes=True):
            zone = (pymupdf.Rect(info["bbox"]) * page.rotation_matrix) & page.rect
            if not zone.is_empty and zone.get_area() >= PART_IMAGE_MIN * page.rect.get_area():
                vues[(info["digest"], tuple(round(v) for v in zone))] = zone
        pages.append(vues)
    presence = Counter(d for vues in pages for d in {d for d, _ in vues})
    decors = {d for d, n in presence.items() if len(pages) >= 3 and n > len(pages) / 2}
    # deux images superposées à la même place (image et son calque) n'en font qu'une à vérifier
    return [list({coins: zone for (d, coins), zone in vues.items() if d not in decors}.values()) for vues in pages]


def texte_pdf(source: Path, dossier: Path) -> tuple[str, list[dict]]:
    """Texte complet, et pour chaque page son texte, son image et l'agrandissement de ses images."""
    import pymupdf
    with pymupdf.open(chemin_systeme(source)) as doc:
        if doc.needs_pass:
            raise ValueError("PDF protégé par mot de passe : impossible de le lire sans le mot de passe")
        morceaux, pages = [], []
        for numero, (page, zones) in enumerate(zip(doc, images_significatives(doc)), start=1):
            contenu = page.get_text("text").strip()
            morceaux.append(f"--- Page {numero} ---\n{contenu}")
            fichier = dossier / f"page-{numero:03d}.txt"
            fichier.write_text(contenu + "\n", encoding="utf-8")
            image = dossier / f"page-{numero:03d}.png"
            page.get_pixmap(dpi=DPI_IMAGES).save(str(image))
            images = [str(image)]
            for k, zone in enumerate(zones, start=1):
                # 1999 : l'arrondi aux pixels entiers ne doit pas dépasser la limite
                zoom = min(AGRANDI_MAX_DPI / 72, (AGRANDI_MAX_PIXELS - 1) / max(zone.width, zone.height))
                agrandi = dossier / f"page-{numero:03d}-image-{k}.png"
                page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=zone).save(str(agrandi))
                images.append(str(agrandi))
            pages.append({"numero": numero, "texte": str(fichier), "images": images})
        return "\n\n".join(morceaux) + "\n", pages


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


def preparer(source: Path, sortie: Path, numero: int) -> dict:
    r = {"source": str(source), "texte": None, "images": [], "pages": [], "erreur": None}
    # Windows retire les espaces et points finaux d'un nom de dossier : le chemin gardé ne correspondrait plus
    dossier = sortie / f"{numero:03d}-{source.stem[:60]}".rstrip(" .")
    try:
        dossier.mkdir(parents=True, exist_ok=True)
        verifier_document(chemin_systeme(source))
        ext = source.suffix.lower()
        if ext == ".pdf":
            texte, r["pages"] = texte_pdf(source, dossier)
            r["images"] = [i for p in r["pages"] for i in p["images"]]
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
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    sortie = Path(args.sortie)
    for i, brut in enumerate(args.documents, start=1):
        r = preparer(Path(brut), sortie, i)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
