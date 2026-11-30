"""Tests de la préparation de l'original pour la relecture (reference.py)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf

MOTEUR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import donnees  # noqa: E402


def lancer(sortie: Path, *fichiers: Path, pages: int = 20) -> dict:
    res = subprocess.run([sys.executable, "-I", str(MOTEUR / "reference.py"), "--json", "--sortie", str(sortie),
                          "--pages", str(pages), *map(str, fichiers)],
                         capture_output=True, text=True, encoding="utf-8")
    lignes = [json.loads(l) for l in res.stdout.splitlines() if l.startswith("{")]
    return {Path(l["source"]).name: l for l in lignes}


class TestReference(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.sortie = self.d / "reference"

    def tearDown(self):
        self._tmp.cleanup()

    def test_pdf_texte_et_images(self):
        pdf = donnees.pdf_texte(self.d / "a.pdf")
        r = lancer(self.sortie, pdf)["a.pdf"]
        self.assertIsNone(r["erreur"])
        texte = Path(r["texte"]).read_text(encoding="utf-8")
        self.assertIn("--- Page 1 ---", texte)
        self.assertIn("Titre fictif", texte)
        self.assertEqual(len(r["images"]), 1)
        self.assertTrue(Path(r["images"][0]).is_file())
        self.assertTrue(Path(r["texte"]).resolve().is_relative_to(self.sortie.resolve()))

    def test_images_limitees(self):
        doc = pymupdf.open()
        for i in range(25):
            doc.new_page().insert_text((72, 72), f"Page fictive {i + 1}")
        pdf = self.d / "long.pdf"
        doc.save(str(pdf))
        r = lancer(self.sortie, pdf, pages=20)["long.pdf"]
        self.assertEqual(len(r["images"]), 20)
        self.assertIn("Page fictive 25", Path(r["texte"]).read_text(encoding="utf-8"))

    def test_docx_et_xlsx(self):
        docx = donnees.docx_simple(self.d / "b.docx")
        xlsx = donnees.xlsx_simple(self.d / "c.xlsx")
        r = lancer(self.sortie, docx, xlsx)
        self.assertIn("Un paragraphe fictif pour les tests.", Path(r["b.docx"]["texte"]).read_text(encoding="utf-8"))
        tableur = Path(r["c.xlsx"]["texte"]).read_text(encoding="utf-8")
        self.assertIn("Notes fictives", tableur)
        self.assertIn("Élève A", tableur)
        self.assertEqual(r["b.docx"]["images"], [])

    def test_meme_nom_dossiers_distincts(self):
        (self.d / "x").mkdir()
        a = donnees.pdf_texte(self.d / "x" / "cours.pdf")
        b = donnees.docx_simple(self.d / "cours.docx")
        r = lancer(self.sortie, a, b)
        self.assertNotEqual(Path(r["cours.pdf"]["texte"]).parent, Path(r["cours.docx"]["texte"]).parent)

    def test_docx_piege_refuse(self):
        import zipfile
        piege = self.d / "piege.docx"
        bombe = ('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
                 '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                 '<w:p><w:r><w:t>&b;</w:t></w:r></w:p></w:body></w:document>')
        with zipfile.ZipFile(piege, "w") as z:
            z.writestr("word/document.xml", bombe)
        r = lancer(self.sortie, piege)["piege.docx"]
        self.assertIsNotNone(r["erreur"])
        self.assertIsNone(r["texte"])

    def test_bombe_et_feuille_aberrante_refusees(self):
        bombe = donnees.docx_bombe(self.d / "bombe.docx")
        feuille = donnees.xlsx_ligne_aberrante(self.d / "piege.xlsx")
        r = lancer(self.sortie, bombe, feuille)
        self.assertIn("décompress", r["bombe.docx"]["erreur"])
        self.assertIn("lignes", r["piege.xlsx"]["erreur"])

    def test_pdf_chiffre_sans_plantage(self):
        chiffre = donnees.pdf_chiffre(self.d / "protege.pdf")
        suivant = donnees.pdf_texte(self.d / "suivant.pdf")
        r = lancer(self.sortie, chiffre, suivant)
        self.assertIn("mot de passe", r["protege.pdf"]["erreur"])
        self.assertIsNone(r["suivant.pdf"]["erreur"])

    @unittest.skipUnless(os.name == "nt", "propre à Windows")
    def test_chemin_long_lu_en_forme_longue(self):
        # Sans le réglage « chemins longs » de Windows, seul « \\?\ » permet de lire ce document.
        if str(MOTEUR) not in sys.path:
            sys.path.insert(0, str(MOTEUR))
        import reference
        pdf = donnees.pdf_au_chemin_long(self.d)
        vus, vrai = [], pymupdf.open
        def ouvrir(chemin, *a, **k):
            vus.append(str(chemin))
            return vrai(chemin, *a, **k)
        with mock.patch.object(pymupdf, "open", side_effect=ouvrir):
            r = reference.preparer(pdf, self.sortie, 1, 1)
        self.assertIsNone(r["erreur"])
        self.assertTrue(vus and vus[0].startswith("\\\\?\\"), vus)


if __name__ == "__main__":
    unittest.main()
