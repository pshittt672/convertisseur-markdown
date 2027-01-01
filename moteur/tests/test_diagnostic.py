"""Tests du diagnostic des .md (tâche 4). Seuils : conception § 4.2."""
from __future__ import annotations

import contextlib
import io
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
sys.path.insert(0, str(MOTEUR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import donnees  # noqa: E402
from diagnostic import diagnostiquer  # noqa: E402

MOTS = " ".join(["mot"] * 10)  # 10 mots


def codes(alertes):
    return [a["code"] for a in alertes]


class TestDiagnostic(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def md(self, texte: str, nom: str = "doc.md") -> Path:
        p = self.d / nom
        p.write_text(texte, encoding="utf-8")
        return p

    def test_md_propre(self):
        texte = "# Titre\n\n" + "\n\n".join([MOTS + " " + MOTS + " et une phrase complète."] * 5)
        self.assertEqual(diagnostiquer(self.md(texte), None, "markitdown", None), [])

    def test_mise_en_page_ecartee(self):
        md = self.md("# T\n\ntexte")
        a = diagnostiquer(md, None, "markitdown", "mise en page « tableaux » écartée : 12 mot(s) …")
        self.assertIn("mise_en_page_ecartee", codes(a))
        self.assertEqual(a[0]["message"], "Mise en page non corrigée : du texte aurait été perdu")
        self.assertNotIn("mise_en_page_ecartee", codes(diagnostiquer(md, None, "markitdown", None)))

    def test_pdf_scanne(self):
        md = self.md("# T\n\ntexte")
        a = diagnostiquer(md, None, "OCR (1/1 pages, langues fra+eng)", None)
        self.assertIn("pdf_scanne", codes(a))
        self.assertIn("PDF scanné", [x for x in a if x["code"] == "pdf_scanne"][0]["message"])
        self.assertNotIn("pdf_scanne", codes(diagnostiquer(md, None, "markitdown + tableaux", None)))

    def test_images(self):
        pdf = self.d / "images.pdf"
        doc = pymupdf.open()
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), False)
        logo = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 60), False)
        logo.set_rect(logo.irect, (200, 10, 10))
        for n in range(3):
            page = doc.new_page()
            page.insert_image(pymupdf.Rect(400, 20, 470, 90), pixmap=logo)  # logo sur chaque page
            pix.set_rect(pix.irect, (10 * n, 100, 150))
            page.insert_image(pymupdf.Rect(72, 200, 172, 300), pixmap=pix)
        doc.save(str(pdf))
        a = diagnostiquer(self.md("# T\n\ntexte", "images.md"), pdf, "markitdown", None)
        img = [x for x in a if x["code"] == "images"]
        self.assertEqual(len(img), 1)
        self.assertEqual(img[0]["message"], "3 images non converties")
        decrites = self.md("# T\n\n" + "*[Image : carré]*\n\n" * 3, "images.md")
        self.assertNotIn("images", codes(diagnostiquer(decrites, pdf, "markitdown", None)))

    def test_pages_scannees_pas_comptees_comme_images(self):
        # Une page scannée est une image pleine page déjà lue par l'OCR : ce n'est pas une image « perdue ».
        pdf = self.d / "scan.pdf"
        doc = pymupdf.open()
        for n in range(3):
            page = doc.new_page()
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 80), False)
            pix.set_rect(pix.irect, (200 + n, 200, 200))
            page.insert_image(page.rect, pixmap=pix)
        doc.save(str(pdf))
        a = diagnostiquer(self.md("# T\n\ntexte", "scan.md"), pdf, "OCR (3/3 pages, langues fra+eng)", None)
        self.assertNotIn("images", codes(a))
        self.assertIn("pdf_scanne", codes(a))

    def test_images_absentes(self):
        pdf = donnees.pdf_texte(self.d / "texte.pdf")
        self.assertNotIn("images", codes(diagnostiquer(self.md("# T\n\ntexte", "texte.md"), pdf, "markitdown", None)))

    def test_sans_titre(self):
        long_sans = "\n\n".join([MOTS * 5 + "."] * 9)          # 450 mots
        self.assertIn("sans_titre", codes(diagnostiquer(self.md(long_sans), None, None, None)))
        self.assertNotIn("sans_titre", codes(diagnostiquer(self.md("# Titre\n\n" + long_sans), None, None, None)))
        court = "\n\n".join([MOTS * 5 + "."] * 6)              # 300 mots
        self.assertNotIn("sans_titre", codes(diagnostiquer(self.md(court), None, None, None)))

    def test_texte_hache(self):
        longues = [MOTS + " suite de la phrase."] * 12
        courtes = ["mot isolé"] * 8                            # 8 / 20 = 40 %
        texte = "# T\n" + "\n".join(longues + courtes)
        a = diagnostiquer(self.md(texte), None, None, None)
        self.assertIn("texte_hache", codes(a))
        self.assertIn("8 lignes très courtes", [x for x in a if x["code"] == "texte_hache"][0]["message"])

    def test_liste_courte_pas_hachee(self):
        texte = "# T\n" + "\n".join([MOTS + " suite de la phrase."] * 5) + "\n" + "\n".join(["- point"] * 20)
        self.assertNotIn("texte_hache", codes(diagnostiquer(self.md(texte), None, None, None)))

    def test_tableau_douteux(self):
        tableau = ("# T\n\nIntro.\n\n| a | b | c |\n|---|---|---|\n| x |  |  |\n|  |  | y |\n|  |  |  |\n|  | z |  |\n")
        a = diagnostiquer(self.md(tableau), None, None, None)
        t = [x for x in a if x["code"] == "tableau_douteux"]
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0]["message"], "Tableau douteux (ligne 5)")

    def test_tableau_correct(self):
        tableau = "# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n"
        self.assertNotIn("tableau_douteux", codes(diagnostiquer(self.md(tableau), None, None, None)))

    def test_restes(self):
        texte = "# T\n\nsaut\x0cde page, puce , ligature ﬁn, espace​nul\nvoir https://exemple.fr/chemin-\nsuite\n"
        a = [x for x in diagnostiquer(self.md(texte), None, None, None) if x["code"] == "restes"]
        self.assertEqual(len(a), 1)
        for mot in ("saut de page", "puce", "ligature", "caractère invisible", "adresse web coupée"):
            self.assertIn(mot, a[0]["message"])

    def test_ligne_de_commande_json(self):
        md = self.md("texte sans titre")
        res = subprocess.run([sys.executable, "-I", str(MOTEUR / "diagnostic.py"), "--json", str(md)],
                             capture_output=True, text=True, encoding="utf-8")
        ligne = json.loads(res.stdout.strip().splitlines()[0])
        self.assertEqual(ligne["cible"], str(md))
        self.assertIsInstance(ligne["alertes"], list)

    @unittest.skipUnless(os.name == "nt", "propre à Windows")
    def test_chemin_long_lu_en_forme_longue(self):
        # Sans le réglage « chemins longs » de Windows, un chemin de plus de 260 caractères
        # n'est lisible que sous la forme « \\?\ » : c'est elle qui doit être donnée à PyMuPDF.
        pdf = donnees.pdf_au_chemin_long(self.d)
        md = pdf.with_suffix(".md")
        with open("\\\\?\\" + str(md), "w", encoding="utf-8") as f:
            f.write("# Titre\n\nTexte fictif.\n")
        vus, vrai = [], pymupdf.open
        def ouvrir(chemin, *a, **k):
            vus.append(str(chemin))
            return vrai(chemin, *a, **k)
        with mock.patch.object(pymupdf, "open", side_effect=ouvrir):
            diagnostiquer(md, pdf, None, None)
        self.assertTrue(vus, "PyMuPDF n'a pas été appelé")
        self.assertTrue(vus[0].startswith("\\\\?\\"), vus[0])

    def test_erreur_inattendue_n_arrete_pas_les_autres_fichiers(self):
        import diagnostic
        a, b = self.md("# A\n", "a.md"), self.md("# B\n", "b.md")
        vrai = diagnostic.diagnostiquer
        def faux(md, *args):
            if Path(md).name == "a.md":
                raise ValueError("défaut simulé")
            return vrai(md, *args)
        sortie = io.StringIO()
        with mock.patch.object(diagnostic, "diagnostiquer", side_effect=faux), \
                mock.patch.object(sys, "argv", ["diagnostic.py", "--json", str(a), str(b)]), \
                contextlib.redirect_stdout(sortie):
            diagnostic.main()
        lignes = [json.loads(l) for l in sortie.getvalue().splitlines()]
        self.assertEqual([Path(l["cible"]).name for l in lignes], ["a.md", "b.md"])
        self.assertIn("défaut simulé", lignes[0]["erreur"])
        self.assertNotIn("erreur", lignes[1])


if __name__ == "__main__":
    unittest.main()
