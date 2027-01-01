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


def lancer(sortie: Path, *fichiers: Path) -> dict:
    res = subprocess.run([sys.executable, "-I", str(MOTEUR / "reference.py"), "--json", "--sortie", str(sortie),
                          *map(str, fichiers)],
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

    def test_nom_coupe_sur_une_espace(self):
        """Nom long coupé juste après une espace : Windows retire l'espace finale du dossier."""
        pdf = donnees.pdf_texte(self.d / f"{'a' * 59} (1).pdf")
        r = lancer(self.sortie, pdf)[pdf.name]
        self.assertIsNone(r["erreur"])
        self.assertTrue(Path(r["texte"]).is_file())

    def test_toutes_les_pages_decrites(self):
        pdf = donnees.pdf_pages(self.d / "long.pdf", [f"Page fictive {i + 1}" for i in range(25)])
        r = lancer(self.sortie, pdf)["long.pdf"]
        self.assertEqual([p["numero"] for p in r["pages"]], list(range(1, 26)))
        self.assertEqual(len(r["images"]), 25)
        self.assertTrue(all(Path(i).is_file() for i in r["images"]))
        self.assertIn("Page fictive 25", Path(r["pages"][24]["texte"]).read_text(encoding="utf-8"))
        self.assertNotIn("Page fictive 24", Path(r["pages"][24]["texte"]).read_text(encoding="utf-8"))
        self.assertIn("Page fictive 25", Path(r["texte"]).read_text(encoding="utf-8"))

    def test_page_en_150_dpi(self):
        pdf = donnees.pdf_pages(self.d / "a.pdf", ["Page fictive"])
        r = lancer(self.sortie, pdf)["a.pdf"]
        largeur = pymupdf.Pixmap(r["images"][0]).width
        self.assertAlmostEqual(largeur, 595 * 150 / 72, delta=2)

    def test_agrandissement_des_images_significatives(self):
        # grande image sur la page 2, puce minuscule ignorée, décor répété sur les 3 pages ignoré
        decor = (0, 0, 595, 200)
        pdf = donnees.pdf_pages(self.d / "a.pdf", ["Un", "Deux", "Trois"],
                                {2: [(72, 300, 500, 700), (10, 780, 20, 790)]})
        doc = pymupdf.open(str(pdf))
        motif = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 30, 30), False)
        motif.set_rect(motif.irect, (1, 2, 3))
        for page in doc:
            page.insert_image(pymupdf.Rect(decor), pixmap=motif)
        pdf = self.d / "decor.pdf"
        doc.save(str(pdf))
        r = lancer(self.sortie, pdf)["decor.pdf"]
        noms = [[Path(i).name for i in p["images"]] for p in r["pages"]]
        self.assertEqual(noms, [["page-001.png"], ["page-002.png", "page-002-image-1.png"], ["page-003.png"]])
        agrandi = pymupdf.Pixmap(r["pages"][1]["images"][1])
        self.assertLessEqual(max(agrandi.width, agrandi.height), 2000)
        self.assertGreater(agrandi.width, 428 * 150 / 72)
        self.assertEqual(len(r["images"]), 4)

    def test_docx_et_xlsx(self):
        docx = donnees.docx_simple(self.d / "b.docx")
        xlsx = donnees.xlsx_simple(self.d / "c.xlsx")
        r = lancer(self.sortie, docx, xlsx)
        self.assertIn("Un paragraphe fictif pour les tests.", Path(r["b.docx"]["texte"]).read_text(encoding="utf-8"))
        tableur = Path(r["c.xlsx"]["texte"]).read_text(encoding="utf-8")
        self.assertIn("Notes fictives", tableur)
        self.assertIn("Élève A", tableur)
        self.assertEqual(r["b.docx"]["images"], [])
        self.assertEqual(r["b.docx"]["pages"], [])
        self.assertEqual(r["c.xlsx"]["pages"], [])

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
            r = reference.preparer(pdf, self.sortie, 1)
        self.assertIsNone(r["erreur"])
        self.assertTrue(vus and vus[0].startswith("\\\\?\\"), vus)


if __name__ == "__main__":
    unittest.main()
