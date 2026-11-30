"""Garde-fous contre les documents piégés (taille, bombe de décompression, feuilles démesurées),
et forme « \\\\?\\ » des chemins de plus de 240 caractères.

Utilisé par convertir.py, diagnostic.py et reference.py.
"""
from __future__ import annotations

import os
import zipfile
from pathlib import Path

TAILLE_MAX_FICHIER = 200 * 1024 * 1024   # 200 Mo
DECOMPRESSION_MAX = 60 * 1024 * 1024     # 60 Mo décompressés au plus pour un .docx ou un .xlsx
MAX_LIGNES_FEUILLE = 50_000              # lignes par feuille Excel
LONGUEUR_CHEMIN_MAX = 240                # au-delà, Windows exige la forme longue \\?\ pour certains appels


def chemin_systeme(p: str | Path) -> str:
    """Chemin utilisable par Windows même au-delà de 260 caractères."""
    texte = str(p)
    if os.name == "nt" and len(texte) >= LONGUEUR_CHEMIN_MAX and not texte.startswith("\\\\?\\"):
        return "\\\\?\\" + os.path.abspath(texte)
    return texte


def verifier_document(source: str | Path) -> None:
    """Lève ValueError si le document dépasse les limites ; mesure réellement la décompression."""
    chemin = str(source)
    if os.path.getsize(chemin) > TAILLE_MAX_FICHIER:
        raise ValueError("Fichier trop volumineux (plus de 200 Mo) : conversion refusée")
    if Path(chemin).suffix.lower() not in (".docx", ".xlsx"):
        return
    try:
        archive = zipfile.ZipFile(chemin)
    except zipfile.BadZipFile:
        raise ValueError("Fichier Word ou Excel endommagé (archive illisible)")
    with archive:
        total = 0
        for info in archive.infolist():
            with archive.open(info) as flux:
                while morceau := flux.read(1024 * 1024):
                    total += len(morceau)
                    if total > DECOMPRESSION_MAX:
                        raise ValueError("Archive suspecte : elle se décompresserait en plus de 60 Mo "
                                         "(possible bombe de décompression) : conversion refusée")


def verifier_feuille(feuille) -> None:
    """Refuse une feuille Excel annoncée comme démesurée (numéro de ligne aberrant)."""
    if (feuille.max_row or 0) > MAX_LIGNES_FEUILLE:
        raise ValueError(f"Feuille « {feuille.title} » trop longue : plus de {MAX_LIGNES_FEUILLE} lignes")
