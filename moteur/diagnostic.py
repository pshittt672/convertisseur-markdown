#!/usr/bin/env python3
"""Diagnostic d'un fichier Markdown converti : signale les défauts de mise en forme détectables.

Codes, messages et seuils : document de conception, § 4.2.

Usage : python diagnostic.py --json FICHIER.md [...]
        (une ligne JSON {"cible", "alertes"} par fichier ; l'original de même nom est utilisé s'il existe)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

# Le module voisin garde.py doit être trouvé même en mode isolé (-I).
_DOSSIER = str(Path(__file__).resolve().parent)
if _DOSSIER not in sys.path:
    sys.path.insert(0, _DOSSIER)

from garde import chemin_systeme  # noqa: E402  (chemins de plus de 240 caractères)

for flux in (sys.stdout, sys.stderr):
    try:
        flux.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

MOTS_SANS_TITRE = 400          # au-delà, un document sans titre est signalé
LIGNE_COURTE = 25              # caractères
PART_LIGNES_COURTES = 0.30     # au-delà de 30 % de lignes courtes : texte haché
MIN_LIGNES_HACHE = 10          # en dessous, trop peu de lignes pour juger
PART_CELLULES_VIDES = 0.50     # au-delà de 50 % de cellules vides : tableau douteux
TAILLE_IMAGE_MIN = 40          # points ; plus petit : puce ou décor
PART_PAGE_SCANNEE = 0.80       # image couvrant plus de 80 % de la page : page scannée (lue par l'OCR)

RE_TITRE = re.compile(r"^#{1,6}\s")
RE_LISTE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
RE_SEPARATEUR = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
RE_URL_COUPEE = re.compile(r"https?://\S*[-/_]$")


def alerte(code: str, message: str, detail: str | None = None) -> dict:
    return {"code": code, "message": message, "detail": detail}


def _compter_images(source: Path) -> int:
    """Images de plus de 40 × 40 pt, hors images répétées sur chaque page (logos, en-têtes)."""
    import pymupdf
    with pymupdf.open(chemin_systeme(source)) as doc:
        if doc.needs_pass:
            return 0
        par_page = []
        for page in doc:
            vues = []
            aire_page = max(page.rect.width * page.rect.height, 1)
            for info in page.get_image_info(xrefs=True):
                x0, y0, x1, y1 = info["bbox"]
                if (x1 - x0) * (y1 - y0) > PART_PAGE_SCANNEE * aire_page:
                    continue  # page scannée, pas une illustration
                if x1 - x0 >= TAILLE_IMAGE_MIN and y1 - y0 >= TAILLE_IMAGE_MIN:
                    vues.append(info.get("xref") or info.get("digest"))
            par_page.append(vues)
        n_pages = len(par_page)
        presence = Counter(x for vues in par_page for x in set(vues))
        repetees = {x for x, n in presence.items() if n_pages > 1 and n == n_pages}
        return sum(1 for vues in par_page for x in vues if x not in repetees)


def _tableaux(lignes: list[str]):
    """Renvoie (numéro de la 1re ligne, lignes du tableau) pour chaque tableau Markdown."""
    debut, bloc = None, []
    for i, l in enumerate(lignes + [""], start=1):
        if l.strip().startswith("|"):
            if debut is None:
                debut = i
            bloc.append(l)
        elif bloc:
            yield debut, bloc
            debut, bloc = None, []


def _cellules(ligne: str) -> list[str]:
    l = ligne.strip()
    if l.startswith("|"):
        l = l[1:]
    if l.endswith("|") and not l.endswith("\\|"):
        l = l[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", l)]


def diagnostiquer(md: Path, source: Path | None, methode: str | None, avertissement: str | None) -> list[dict]:
    with open(chemin_systeme(md), encoding="utf-8", errors="replace") as f:
        texte = f.read()
    lignes = texte.split("\n")
    alertes: list[dict] = []

    if avertissement and "écartée" in avertissement:
        alertes.append(alerte("mise_en_page_ecartee", "Mise en page non corrigée : du texte aurait été perdu",
                              avertissement))
    if methode and methode.startswith("OCR"):
        alertes.append(alerte("pdf_scanne", "PDF scanné : texte reconnu automatiquement, "
                                            "vérifier chiffres et noms propres", methode))

    if source is not None and Path(source).suffix.lower() == ".pdf" and os.path.exists(chemin_systeme(source)):
        try:
            n = _compter_images(Path(source))
        except Exception:
            n = 0
        if n > texte.count("*[Image"):  # images déjà décrites par la relecture : plus rien à signaler
            alertes.append(alerte("images", f"{n} image{'s' if n > 1 else ''} non convertie{'s' if n > 1 else ''}"))

    if not any(RE_TITRE.match(l) for l in lignes) and len(re.findall(r"\w+", texte)) > MOTS_SANS_TITRE:
        alertes.append(alerte("sans_titre", "Aucun titre détecté"))

    utiles = [l.strip() for l in lignes
              if l.strip() and not RE_TITRE.match(l) and not RE_LISTE.match(l) and not l.strip().startswith("|")]
    courtes = [l for l in utiles if len(l) < LIGNE_COURTE]
    if len(utiles) >= MIN_LIGNES_HACHE and len(courtes) > PART_LIGNES_COURTES * len(utiles):
        alertes.append(alerte("texte_hache", f"Texte haché : {len(courtes)} lignes très courtes"))

    for debut, bloc in _tableaux(lignes):
        rangees = [_cellules(l) for l in bloc if not RE_SEPARATEUR.match(l.strip())]
        corps = rangees[1:] if len(rangees) > 1 else rangees
        largeurs = {len(r) for r in rangees}
        cellules = [c for r in corps for c in r]
        vides = sum(1 for c in cellules if not c)
        if len(largeurs) > 1 or (cellules and vides > PART_CELLULES_VIDES * len(cellules)):
            alertes.append(alerte("tableau_douteux", f"Tableau douteux (ligne {debut})"))

    restes = []
    if "\x0c" in texte:
        restes.append("saut de page")
    if re.search(r"[-]", texte):
        restes.append("puce de police spéciale")
    if re.search(r"[ﬀ-ﬆ]", texte):
        restes.append("ligature")
    if re.search(r"[​­]", texte):
        restes.append("caractère invisible")
    if any(RE_URL_COUPEE.search(l.rstrip()) for l in lignes):
        restes.append("adresse web coupée")
    if restes:
        alertes.append(alerte("restes", "Restes de conversion : " + ", ".join(restes)))
    return alertes


def source_probable(md: Path) -> Path | None:
    for ext in (".pdf", ".docx", ".xlsx"):
        candidat = md.with_suffix(ext)
        if os.path.exists(chemin_systeme(candidat)):
            return candidat
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnostique des fichiers Markdown convertis.")
    parser.add_argument("fichiers", nargs="+")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    for brut in args.fichiers:
        md = Path(brut)
        try:
            ligne = {"cible": str(md), "alertes": diagnostiquer(md, source_probable(md), None, None)}
        except Exception as exc:  # un fichier en erreur n'empêche pas le diagnostic des suivants
            ligne = {"cible": str(md), "alertes": [], "erreur": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(ligne, ensure_ascii=False) if args.json else ligne, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
