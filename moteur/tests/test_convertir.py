"""Tests du moteur de conversion (tâche 3). Lancer : python -I -m unittest discover -s moteur/tests -t moteur"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

MOTEUR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MOTEUR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import donnees  # noqa: E402


def lancer(*args: str) -> list[dict]:
    """Lance convertir.py --json et renvoie les lignes JSON de la sortie standard."""
    res = subprocess.run(
        [sys.executable, "-I", str(MOTEUR / "convertir.py"), "--json", *args],
        capture_output=True, text=True, encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    return [json.loads(l) for l in res.stdout.splitlines() if l.strip().startswith("{")]


def fichiers(lignes):
    return [l for l in lignes if "bilan" not in l]


class TestConvertir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_json_une_ligne_par_fichier(self):
        a = donnees.pdf_texte(self.dossier / "a.pdf")
        b = donnees.pdf_tableau_deux_pages(self.dossier / "b.pdf")
        lignes = lancer(str(a), str(b))
        f = fichiers(lignes)
        self.assertEqual([l["statut"] for l in f], ["ok", "ok"])
        for l in f:
            for cle in ("source", "cible", "statut", "methode", "avertissement", "erreur", "alertes"):
                self.assertIn(cle, l)
            self.assertIsInstance(l["alertes"], list)
        self.assertEqual(lignes[-1], {"bilan": {"ok": 2, "existant": 0, "echec": 0}})

    def test_md_existant_jamais_ecrase(self):
        md = self.dossier / "a.md"
        md.write_text("corrigé à la main", encoding="utf-8")
        os.utime(md, (1, 1))  # .md plus ancien que le PDF
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        f = fichiers(lancer(str(pdf)))
        self.assertEqual(f[0]["statut"], "existant")
        self.assertEqual(md.read_text(encoding="utf-8"), "corrigé à la main")

    def test_existant_diagnostique(self):
        md = self.dossier / "a.md"
        md.write_text("# Titre\n\nun reste\x0cde saut de page\n", encoding="utf-8")
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        f = fichiers(lancer(str(pdf)))
        self.assertEqual(f[0]["statut"], "existant")
        self.assertIn("restes", [a["code"] for a in f[0]["alertes"]])

    def test_sans_pandas_ni_magika(self):
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        docx = donnees.docx_simple(self.dossier / "b.docx")
        xlsx = donnees.xlsx_simple(self.dossier / "c.xlsx")
        code = ("import sys, runpy\n"
                "sys.modules['pandas'] = None\nsys.modules['magika'] = None\n"
                "sys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n")
        res = subprocess.run([sys.executable, "-I", "-c", code, str(MOTEUR / "convertir.py"), "--json",
                              str(pdf), str(docx), str(xlsx)],
                             capture_output=True, text=True, encoding="utf-8")
        f = [json.loads(l) for l in res.stdout.splitlines() if l.startswith("{") and "bilan" not in l]
        self.assertEqual([l["statut"] for l in f], ["ok", "ok", "ok"], res.stderr[-1500:])
        tableur = (self.dossier / "c.md").read_text(encoding="utf-8")
        self.assertIn("## Notes fictives", tableur)
        self.assertIn("| Élève | Note |", tableur)
        self.assertIn("| Élève A | 12 |", tableur)

    @unittest.skipUnless(os.path.isfile(r"C:\Program Files\Tesseract-OCR\tesseract.exe"), "Tesseract absent du poste")
    def test_ocr_chemins_en_forme_longue(self):
        # Tauri donne des chemins « \\?\C:\… » : Tesseract ne les comprend pas (défaut constaté en essai réel).
        racine = r"\\?\C:\Program Files\Tesseract-OCR"
        pdf = donnees.pdf_scanne(self.dossier / "scanne.pdf")
        f = fichiers(lancer(str(pdf), "--tesseract", racine + r"\tesseract.exe", "--tessdata", racine + r"\tessdata"))
        self.assertEqual(f[0]["statut"], "ok", f[0].get("erreur"))
        self.assertTrue(f[0]["methode"].startswith("OCR"))

    def test_xlsx_ligne_aberrante_sans_saturer_la_memoire(self):
        xlsx = donnees.xlsx_ligne_aberrante(self.dossier / "piege.xlsx")
        debut = time.monotonic()
        f = fichiers(lancer(str(xlsx)))
        self.assertLess(time.monotonic() - debut, 30, "la conversion doit s'arrêter vite")
        self.assertEqual(f[0]["statut"], "echec")
        self.assertIn("lignes", f[0]["erreur"])

    def test_docx_bombe_de_decompression_refusee(self):
        docx = donnees.docx_bombe(self.dossier / "bombe.docx")
        f = fichiers(lancer(str(docx)))
        self.assertEqual(f[0]["statut"], "echec")
        self.assertIn("décompress", f[0]["erreur"])

    def test_reparation_des_liens_en_temps_lineaire(self):
        # ReDoS trouvé à l'audit : texte de l'adresse espacé caractère par caractère, sans correspondance finale
        from mise_en_page import _reparer_liens
        uri = "https://exemple.fr/" + "a" * 45
        piege = " ".join(uri[:-1]) + " X"
        debut = time.monotonic()
        _reparer_liens(piege, {uri})
        self.assertLess(time.monotonic() - debut, 1.0)
        self.assertEqual(_reparer_liens("voir " + uri[:20] + "\n" + uri[20:] + " fin", {uri}), f"voir <{uri}> fin")

    def test_meme_nom_deux_formats(self):
        docx = donnees.docx_simple(self.dossier / "rapport.docx")
        xlsx = donnees.xlsx_simple(self.dossier / "rapport.xlsx")
        f = fichiers(lancer(str(docx), str(xlsx)))
        self.assertEqual(f[0]["statut"], "ok")
        self.assertEqual(f[1]["statut"], "echec")
        self.assertIn("rapport.docx", f[1]["erreur"])
        self.assertIn("renomm", f[1]["erreur"])
        self.assertIn("Titre fictif du document", (self.dossier / "rapport.md").read_text(encoding="utf-8"))

    def test_forcer_remplace(self):
        md = self.dossier / "a.md"
        md.write_text("corrigé à la main", encoding="utf-8")
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        f = fichiers(lancer(str(pdf), "--forcer"))
        self.assertEqual(f[0]["statut"], "ok")
        self.assertIn("Titre fictif", md.read_text(encoding="utf-8"))

    def test_pdf_chiffre_echec_clair(self):
        chiffre = donnees.pdf_chiffre(self.dossier / "a-protege.pdf")
        suivant = donnees.pdf_texte(self.dossier / "b-suivant.pdf")
        f = fichiers(lancer(str(chiffre), str(suivant)))
        self.assertEqual(f[0]["statut"], "echec")
        self.assertIn("protégé par mot de passe", f[0]["erreur"])
        self.assertEqual(f[1]["statut"], "ok")

    def test_md_verrouille(self):
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        md = self.dossier / "a.md"
        md.write_text("ancien", encoding="utf-8")
        with open(md, "a", encoding="utf-8"):  # ouvert par « un autre logiciel »
            f = fichiers(lancer(str(pdf), "--forcer"))
        self.assertEqual(f[0]["statut"], "echec")
        self.assertEqual(list(self.dossier.glob("*.convertisseur-tmp")), [])
        self.assertEqual(md.read_text(encoding="utf-8"), "ancien")

    def test_noms_difficiles(self):
        sous = self.dossier / "é è ’"
        sous.mkdir()
        pdf = donnees.pdf_texte(sous / "Cours d’été – Café.pdf")
        f = fichiers(lancer(str(pdf)))
        self.assertEqual(f[0]["statut"], "ok")
        self.assertTrue((sous / "Cours d’été – Café.md").exists())

    def test_chemin_long(self):
        profond = self.dossier
        while len(str(profond)) < 270:
            profond = profond / ("dossier-assez-long-" + str(len(str(profond))))
        os.makedirs("\\\\?\\" + str(profond) if os.name == "nt" else profond)
        cible_pdf = profond / "document.pdf"
        tmp = donnees.pdf_texte(self.dossier / "court.pdf")
        os.replace(tmp, "\\\\?\\" + str(cible_pdf) if os.name == "nt" else cible_pdf)
        f = fichiers(lancer(str(cible_pdf)))
        self.assertEqual(f[0]["statut"], "ok", f[0].get("erreur"))

    def test_ecriture_atomique(self):
        import convertir
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        md = self.dossier / "a.md"
        md.write_text("ancien", encoding="utf-8")
        with mock.patch.object(convertir.os, "replace", side_effect=OSError("arrêt simulé")):
            r = convertir.convertir_fichier(pdf, convertir.charger_markitdown(), forcer=True)
        self.assertEqual(r["statut"], "echec")
        self.assertEqual(md.read_text(encoding="utf-8"), "ancien")
        self.assertEqual(list(self.dossier.glob("*.convertisseur-tmp")), [])


    def test_temporaire_orphelin_supprime_a_la_conversion(self):
        # reste d'une conversion arrêtée brutalement (gestionnaire des tâches) : le .md n'a jamais été écrit
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        orphelin = self.dossier / "a.md.convertisseur-tmp"
        orphelin.write_text("moitié de conversion", encoding="utf-8")
        f = fichiers(lancer(str(pdf)))
        self.assertEqual(f[0]["statut"], "ok")
        self.assertFalse(orphelin.exists())

    def test_temporaire_orphelin_supprime_meme_si_le_md_existe(self):
        # reconversion (« Reconvertir ») arrêtée brutalement : l'ancien .md est resté intact
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        (self.dossier / "a.md").write_text("ancien", encoding="utf-8")
        orphelin = self.dossier / "a.md.convertisseur-tmp"
        orphelin.write_text("moitié de conversion", encoding="utf-8")
        f = fichiers(lancer(str(pdf)))
        self.assertEqual(f[0]["statut"], "existant")
        self.assertFalse(orphelin.exists())

    def test_fichier_tmp_de_l_utilisateur_conserve(self):
        # seul le fichier temporaire propre au logiciel est supprimé, jamais un fichier de l'utilisateur
        pdf = donnees.pdf_texte(self.dossier / "a.pdf")
        a_lui = self.dossier / "a.md.tmp"
        a_lui.write_text("fichier de l'utilisateur", encoding="utf-8")
        f = fichiers(lancer(str(pdf), "--forcer"))
        self.assertEqual(f[0]["statut"], "ok")
        self.assertEqual(a_lui.read_text(encoding="utf-8"), "fichier de l'utilisateur")

if __name__ == "__main__":
    unittest.main()
