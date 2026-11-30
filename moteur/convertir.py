#!/usr/bin/env python3
"""Convertit des fichiers .docx, .xlsx et .pdf en Markdown, entièrement sur le poste.

Chaque fichier converti est écrit à côté de l'original (rapport.docx -> rapport.md).
Un .md existant n'est jamais remplacé, sauf avec --forcer.
Les PDF scannés (pages sans texte) passent par l'OCR Tesseract si son chemin est fourni.

Usage :
    python convertir.py CHEMIN [CHEMIN ...] [--recursif] [--forcer] [--json]
                        [--ocr auto|toujours|jamais] [--langues fra+eng]
                        [--tesseract CHEMIN_EXE] [--tessdata DOSSIER]

Avec --json, une ligne JSON par fichier sur la sortie standard, puis une ligne {"bilan": …}.
Code de sortie : 0 si aucun échec, 1 sinon.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path

# Les modules voisins (mise_en_page, diagnostic) doivent être trouvés même en mode isolé (-I).
_DOSSIER = str(Path(__file__).resolve().parent)
if _DOSSIER not in sys.path:
    sys.path.insert(0, _DOSSIER)

EXTENSIONS = {".docx", ".xlsx", ".pdf"}
SEUIL_TEXTE_PAGE = 25  # en dessous de ce nombre de caractères, une page est considérée comme scannée

from garde import chemin_systeme  # noqa: E402  (forme « \\?\ » des chemins de plus de 240 caractères)

# Sous Windows, la console n'est pas toujours en UTF-8 : on force la sortie pour les accents.
for flux in (sys.stdout, sys.stderr):
    try:
        flux.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


# --------------------------------------------------------------------------- outils

def _magika_neutre() -> None:
    """Remplace Magika (détection du type de fichier par un modèle d'IA, 50 Mo) par un module neutre.

    Le moteur fournit toujours le chemin du fichier, donc son extension : MarkItDown s'en contente
    quand Magika répond par un statut autre que « ok » (voir markitdown/_markitdown.py)."""
    import types

    class _Resultat:
        status = "indisponible"

    class Magika:
        def identify_stream(self, flux):
            return _Resultat()

    module = types.ModuleType("magika")
    module.Magika = Magika
    sys.modules["magika"] = module


def charger_markitdown():
    try:
        import magika  # noqa: F401  (présent sur un poste de développement)
    except ImportError:
        _magika_neutre()
    from markitdown import MarkItDown
    return MarkItDown()


def _cellule_md(valeur) -> str:
    if valeur is None:
        return ""
    texte = str(valeur).replace("\r", " ").replace("\n", "<br>").replace("|", "\\|")
    return texte.strip()


def convertir_xlsx(source: Path) -> tuple[str, str]:
    """Classeur Excel -> une section « ## Feuille » et un tableau Markdown par feuille (valeurs enregistrées)."""
    import openpyxl
    classeur = openpyxl.load_workbook(chemin_systeme(source), read_only=True, data_only=True)
    try:
        sections = []
        from garde import MAX_LIGNES_FEUILLE, verifier_feuille
        for feuille in classeur.worksheets:
            verifier_feuille(feuille)
            lignes = []
            for i, rangee in enumerate(feuille.iter_rows(values_only=True)):
                if i >= MAX_LIGNES_FEUILLE:
                    raise ValueError(f"Feuille « {feuille.title} » trop longue : plus de {MAX_LIGNES_FEUILLE} lignes")
                lignes.append([_cellule_md(v) for v in rangee])
            lignes = [l for l in lignes if any(l)]
            if not lignes:
                continue
            largeur = max(len(l) for l in lignes)
            lignes = [l + [""] * (largeur - len(l)) for l in lignes]
            tableau = ["| " + " | ".join(lignes[0]) + " |", "|" + "---|" * largeur]
            tableau += ["| " + " | ".join(l) + " |" for l in lignes[1:]]
            sections.append(f"## {feuille.title}\n\n" + "\n".join(tableau))
        return "\n\n".join(sections) + "\n", "openpyxl"
    finally:
        classeur.close()


def forme_simple(chemin: str | None) -> str | None:
    """Retire le préfixe « \\\\?\\ » d'un chemin local : Tesseract ne sait pas le lire."""
    if chemin and chemin.startswith("\\\\?\\") and not chemin.startswith("\\\\?\\UNC\\"):
        return chemin[4:]
    return chemin


def trouver_tesseract(explicite: str | None) -> str | None:
    """Seul le Tesseract fourni par le logiciel est utilisé (aucune recherche sur le poste)."""
    explicite = forme_simple(explicite)
    if explicite and os.path.isfile(explicite):
        return explicite
    return None


# --------------------------------------------------------------------------- conversions

def convertir_office(source: Path, md) -> tuple[str, str]:
    return md.convert(chemin_systeme(source)).text_content, "markitdown"


def ouvrir_pdf(source: Path):
    import pymupdf
    return pymupdf.open(chemin_systeme(source))


def ocr_page(page, tesseract: str, langues: str) -> str:
    import pytesseract
    from PIL import Image

    pytesseract.pytesseract.tesseract_cmd = tesseract
    pix = page.get_pixmap(dpi=300)
    image = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(image, lang=langues).strip()


def pdf_texte(source: Path, md):
    """PDF avec texte : MarkItDown, puis corrections de mise en forme (tableaux, cadres, nettoyage)."""
    texte = md.convert(chemin_systeme(source)).text_content
    from mise_en_page import ameliorer_pdf
    return ameliorer_pdf(chemin_systeme(source), texte)


def convertir_pdf(source: Path, md, mode_ocr: str, langues: str, tesseract: str | None):
    """Renvoie (markdown, méthode, avertissement éventuel)."""
    doc = ouvrir_pdf(source)
    try:
        if doc.needs_pass:
            raise ValueError("PDF protégé par mot de passe : impossible de le lire sans le mot de passe")
        if mode_ocr == "jamais":
            return pdf_texte(source, md)
        scannees = [i for i, page in enumerate(doc)
                    if len(page.get_text("text").strip()) < SEUIL_TEXTE_PAGE and page.get_images()]
        a_ocr = list(range(len(doc))) if mode_ocr == "toujours" else scannees
        if not a_ocr:
            return pdf_texte(source, md)
        if tesseract is None:
            texte, methode, _ = pdf_texte(source, md)
            return texte, methode, (f"{len(a_ocr)} page(s) scannée(s) non lues : "
                                    "reconnaissance de caractères indisponible")
        morceaux = []
        a_ocr_set = set(a_ocr)
        for i, page in enumerate(doc):
            if i in a_ocr_set:
                contenu = ocr_page(page, tesseract, langues) or "*(page vide ou illisible)*"
            else:
                contenu = page.get_text("text").strip()
            morceaux.append(f"## Page {i + 1}\n\n{contenu}")
        methode = f"OCR ({len(a_ocr)}/{len(morceaux)} pages, langues {langues})"
        return "\n\n".join(morceaux) + "\n", methode, None
    finally:
        doc.close()


# --------------------------------------------------------------------------- orchestration

# Suffixe propre au logiciel : un fichier « .tmp » de l'utilisateur n'est jamais écrasé ni supprimé.
SUFFIXE_TEMPORAIRE = ".convertisseur-tmp"


def temporaire_de(cible: Path) -> Path:
    return Path(str(cible) + SUFFIXE_TEMPORAIRE)


def supprimer_temporaire_orphelin(cible: Path) -> None:
    """Supprime le fichier temporaire laissé par une conversion arrêtée brutalement (gestionnaire des tâches)."""
    try:
        os.remove(chemin_systeme(temporaire_de(cible)))
    except OSError:
        pass


def ecrire_atomique(cible: Path, texte: str) -> None:
    """Écrit dans un fichier temporaire puis le substitue : jamais de .md à moitié écrit."""
    tmp = temporaire_de(cible)
    try:
        with open(chemin_systeme(tmp), "w", encoding="utf-8", newline="\n") as f:
            f.write(texte)
        os.replace(chemin_systeme(tmp), chemin_systeme(cible))
    except BaseException:
        try:
            os.remove(chemin_systeme(tmp))
        except OSError:
            pass
        raise


def alertes_de(cible: Path, source: Path, methode: str | None, avertissement: str | None) -> list[dict]:
    """Diagnostic du .md ; une erreur de diagnostic ne fait jamais échouer la conversion."""
    try:
        from diagnostic import diagnostiquer
        return diagnostiquer(Path(chemin_systeme(cible)), Path(chemin_systeme(source)), methode, avertissement)
    except Exception as exc:
        return [{"code": "diagnostic_impossible", "message": "Diagnostic impossible",
                 "detail": f"{type(exc).__name__}: {exc}"}]


def convertir_fichier(source: Path, md, forcer: bool = False, mode_ocr: str = "auto",
                      langues: str = "fra+eng", tesseract: str | None = None) -> dict:
    """Convertit un fichier et renvoie un dict : source, cible, statut (ok | existant | echec),
    methode, avertissement, erreur, alertes. Ne lève jamais d'exception."""
    cible = source.with_suffix(".md")
    r = {"source": str(source), "cible": str(cible), "statut": "echec", "methode": None,
         "avertissement": None, "erreur": None, "alertes": [], "taille": 0}
    supprimer_temporaire_orphelin(cible)
    if not forcer and os.path.exists(chemin_systeme(cible)):
        r["statut"] = "existant"
        r["alertes"] = alertes_de(cible, source, None, None)
        return r
    try:
        from garde import verifier_document
        verifier_document(chemin_systeme(source))
        ext = source.suffix.lower()
        if ext == ".pdf":
            texte, r["methode"], r["avertissement"] = convertir_pdf(source, md, mode_ocr, langues, tesseract)
        elif ext == ".xlsx":
            texte, r["methode"] = convertir_xlsx(source)
        else:
            texte, r["methode"] = convertir_office(source, md)
        if not texte.strip():
            raise ValueError("aucun texte extrait (document vide ou image sans reconnaissance de caractères)")
        ecrire_atomique(cible, texte)
        r.update(statut="ok", taille=len(texte))
        r["alertes"] = alertes_de(cible, source, r["methode"], r["avertissement"])
    except Exception as exc:  # un fichier en échec ne bloque pas les autres
        r["erreur"] = str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__}: {exc}"
    return r


def lister_fichiers(chemins: list[str], recursif: bool) -> list[Path]:
    fichiers: list[Path] = []
    for brut in chemins:
        p = Path(brut)
        if os.path.isfile(chemin_systeme(p)):
            if p.suffix.lower() in EXTENSIONS:
                fichiers.append(p)
        elif os.path.isdir(chemin_systeme(p)):
            motif = "**/*" if recursif else "*"
            fichiers.extend(
                f for f in sorted(p.glob(motif))
                if f.is_file() and f.suffix.lower() in EXTENSIONS and not f.name.startswith("~$")
            )
    return fichiers


def main() -> int:
    parser = argparse.ArgumentParser(description="Convertit .docx, .xlsx et .pdf en Markdown.")
    parser.add_argument("chemins", nargs="+", help="Fichiers ou dossiers à convertir")
    parser.add_argument("--recursif", action="store_true", help="Parcourir aussi les sous-dossiers")
    parser.add_argument("--forcer", action="store_true", help="Remplacer les .md existants")
    parser.add_argument("--json", action="store_true", help="Une ligne JSON par fichier")
    parser.add_argument("--ocr", choices=["auto", "toujours", "jamais"], default="auto")
    parser.add_argument("--langues", default="fra+eng", help="Langues Tesseract (défaut : fra+eng)")
    parser.add_argument("--tesseract", default=None, help="Chemin de tesseract.exe fourni par le logiciel")
    parser.add_argument("--tessdata", default=None, help="Dossier des langues de Tesseract")
    args = parser.parse_args()

    if args.tessdata:
        os.environ["TESSDATA_PREFIX"] = forme_simple(args.tessdata)
    md = charger_markitdown()
    tesseract = trouver_tesseract(args.tesseract) if args.ocr != "jamais" else None
    bilan = {"ok": 0, "existant": 0, "echec": 0}
    produits: dict[str, Path] = {}  # .md produit pendant ce lancement -> document d'origine
    for source in lister_fichiers(args.chemins, args.recursif):
        cle = os.path.normcase(os.path.abspath(source.with_suffix(".md")))
        if cle in produits:
            autre = produits[cle].name
            r = {"source": str(source), "cible": str(source.with_suffix(".md")), "statut": "echec",
                 "methode": None, "avertissement": None, "alertes": [], "taille": 0,
                 "erreur": (f"{autre} porte le même nom et a déjà produit {source.with_suffix('.md').name} : "
                            f"renommez l'un des deux documents pour convertir celui-ci")}
        else:
            r = convertir_fichier(source, md, args.forcer, args.ocr, args.langues, tesseract)
            if r["statut"] == "ok":
                produits[cle] = source
        bilan[r["statut"]] += 1
        if args.json:
            r.pop("taille", None)
            print(json.dumps(r, ensure_ascii=False), flush=True)
        elif r["statut"] == "ok":
            print(f"OK        {source} -> {Path(r['cible']).name}  [{r['methode']}]")
            if r["avertissement"]:
                print(f"  ATTENTION : {r['avertissement']}")
        elif r["statut"] == "existant":
            print(f"EXISTANT  {source} (le .md existe déjà ; --forcer pour le remplacer)")
        else:
            print(f"ÉCHEC     {source} : {r['erreur']}")
    if args.json:
        print(json.dumps({"bilan": bilan}, ensure_ascii=False), flush=True)
    else:
        print(f"\nBILAN : {bilan['ok']} converti(s), {bilan['existant']} existant(s), {bilan['echec']} échec(s)")
    return 1 if bilan["echec"] else 0


if __name__ == "__main__":
    sys.exit(main())
