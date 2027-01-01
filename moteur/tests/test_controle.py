"""Tests du contrôle déterministe d'un .md relu face à son original (controle.py)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

MOTEUR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import donnees  # noqa: E402

PAGE_1 = "Rapport fictif de la résidence imaginaire\nLa capacité atteint 2 268 places en 2033\nUne douleur aiguë, un taux de 12,5 %"
PAGE_2 = "Les visites fictives augmentent\nTotal des séjours : 47"
PAGE_3 = "Conclusion inventée pour les essais\nBudget prévu : 900 euros"


def md_pages(*pages: str) -> str:
    return "\n\n".join(f"## Page {n}\n\n{p}" for n, p in enumerate(pages, start=1)) + "\n"


class TestControle(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def lancer(self, source: Path, md: str, *options: str) -> dict:
        cible = self.d / "relu.md"
        cible.write_text(md, encoding="utf-8")
        res = subprocess.run([sys.executable, "-I", "-B", str(MOTEUR / "controle.py"), "--json",
                              "--source", str(source), "--md", str(cible), *options],
                             capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(res.returncode, 0, res.stderr)
        lignes = res.stdout.splitlines()
        self.assertEqual(len(lignes), 1, res.stdout)
        return json.loads(lignes[0])

    def pdf(self, *textes: str, images: dict | None = None) -> Path:
        return donnees.pdf_pages(self.d / "original.pdf", list(textes or (PAGE_1, PAGE_2, PAGE_3)), images)

    def ecarts(self, r: dict) -> list[tuple]:
        return [(e["page"], e["type"]) for e in r["ecarts"]]

    def message(self, r: dict, genre: str) -> str:
        return " | ".join(e["message"] for e in r["ecarts"] if e["type"] == genre)

    # --- fidélité

    def test_md_fidele(self):
        md = md_pages("# " + PAGE_1.replace("2 268", "**2268**").replace("12,5", "12.5"),
                      "| " + PAGE_2.replace("\n", " |\n| ") + " |", PAGE_3)
        r = self.lancer(self.pdf(), md)
        self.assertEqual(r["ecarts"], [])
        self.assertEqual(r["statut"], "controle")
        self.assertIsNone(r["erreur"])

    # --- nombres et mots

    def test_nombre_change(self):
        r = self.lancer(self.pdf(), md_pages(PAGE_1, PAGE_2.replace("47", "74"), PAGE_3))
        self.assertEqual(r["statut"], "a_verifier")
        self.assertEqual(self.ecarts(r), [(2, "nombre_manquant"), (2, "nombre_ajoute")])
        self.assertIn("47", self.message(r, "nombre_manquant"))
        self.assertIn("74", self.message(r, "nombre_ajoute"))

    def test_nombre_supprime_compte_les_occurrences(self):
        r = self.lancer(self.pdf("Valeur 36 puis 36 et 120,5"), md_pages("Valeur 36 puis et"))
        self.assertEqual(self.ecarts(r), [(1, "nombre_manquant")])
        self.assertEqual(self.message(r, "nombre_manquant"), "Nombres absents du .md : 36, 120,5")

    def test_signe_moins_perdu(self):
        r = self.lancer(self.pdf("Écart fictif : -29 %"), md_pages("Écart fictif : 29 %"))
        self.assertIn((1, "nombre_manquant"), self.ecarts(r))

    def test_mot_supprime(self):
        r = self.lancer(self.pdf(), md_pages(PAGE_1, PAGE_2.replace("augmentent", ""), PAGE_3))
        self.assertEqual(self.ecarts(r), [(2, "mot_manquant")])
        self.assertIn("augmentent", self.message(r, "mot_manquant"))

    def test_mot_corrige(self):
        r = self.lancer(self.pdf(), md_pages(PAGE_1.replace("aiguë", "aigue"), PAGE_2, PAGE_3))
        self.assertEqual(self.ecarts(r), [(1, "mot_corrige")])
        self.assertIn("aiguë → aigue", self.message(r, "mot_corrige"))

    def test_mot_ajoute(self):
        r = self.lancer(self.pdf(), md_pages(PAGE_1, PAGE_2 + " fortement", PAGE_3))
        self.assertEqual(self.ecarts(r), [(2, "mot_ajoute")])

    # --- pages

    def test_page_disparue(self):
        r = self.lancer(self.pdf(), f"## Page 1\n\n{PAGE_1}\n\n## Page 3\n\n{PAGE_3}\n")
        self.assertIn((2, "page"), self.ecarts(r))
        self.assertIn((2, "mot_manquant"), self.ecarts(r))

    def test_page_en_double_et_desordre(self):
        md = f"## Page 2\n\n{PAGE_2}\n\n## Page 1\n\n{PAGE_1}\n\n## Page 3\n\n{PAGE_3}\n\n## Page 3\n"
        r = self.lancer(self.pdf(), md)
        self.assertEqual({t for _, t in self.ecarts(r)}, {"page"})
        self.assertIn("double", self.message(r, "page"))
        self.assertIn("ordre", self.message(r, "page"))

    def test_sans_aucun_repere(self):
        r = self.lancer(self.pdf(), "\n".join((PAGE_1, PAGE_2, PAGE_3)))
        self.assertEqual(self.ecarts(r), [(None, "page")])
        self.assertIn("impossible", self.message(r, "page"))

    def test_intervalle_de_pages(self):
        r = self.lancer(self.pdf(), f"## Page 2\n\n{PAGE_2}\n", "--debut", "2", "--fin", "2")
        self.assertEqual(r["ecarts"], [])
        r = self.lancer(self.pdf(), f"## Page 2\n\n{PAGE_2}\n", "--debut", "2", "--fin", "9")
        self.assertEqual(r["statut"], "a_verifier")
        self.assertIsNotNone(r["erreur"])

    def test_contenu_deplace_sur_la_page_voisine(self):
        r = self.lancer(self.pdf(), md_pages(PAGE_1 + "\nLes visites fictives augmentent",
                                             "Total des séjours : 47", PAGE_3))
        self.assertEqual(r["ecarts"], [])

    def test_en_tete_repete_et_numero_de_page(self):
        doc_textes = ["Bonjour fictif", "Salut inventé", "Adieu imaginaire"]
        import pymupdf
        doc = pymupdf.open()
        for n, texte in enumerate(doc_textes, start=1):
            page = doc.new_page()
            page.insert_text((72, 40), "Association imaginaire des essais")
            page.insert_text((72, 300), texte)
            page.insert_text((290, 820), str(n))
        source = self.d / "entetes.pdf"
        doc.save(str(source))
        sans = self.lancer(source, md_pages(*doc_textes))
        self.assertEqual(sans["ecarts"], [])
        avec = self.lancer(source, md_pages(*(f"Association imaginaire des essais\n\n{t}\n\n{n}"
                                              for n, t in enumerate(doc_textes, start=1))))
        self.assertEqual(avec["ecarts"], [])

    # --- coupures, milliers, notes

    def test_nombre_et_mot_coupes_sur_deux_lignes(self):
        r = self.lancer(self.pdf("Taux\n120,\n5\nLoire-\nAtlant\nique\ninforma-\ntion"),
                        md_pages("| Taux | 120,5 | Loire-Atlantique | information |"))
        self.assertEqual(r["ecarts"], [])

    def test_mots_colles_signales(self):
        r = self.lancer(self.pdf("Une grande salle"), md_pages("Une grandesalle"))
        self.assertEqual(r["statut"], "a_verifier")

    def test_milliers(self):
        r = self.lancer(self.pdf("Total 2268 et 36 208 lits"), md_pages("Total 2 268 et 36208 lits"))
        self.assertEqual(r["ecarts"], [])

    def test_appel_de_note_colle(self):
        r = self.lancer(self.pdf("Horizon 20332\n2 Source inventée"),
                        md_pages("Horizon 2033[^2]\n\n[^2]: Source inventée"))
        self.assertEqual(r["ecarts"], [])

    def test_appel_de_note_apres_un_point(self):
        r = self.lancer(self.pdf("Analyse de l'année 2023.11\nTaux de 70 ,5 %"),
                        md_pages("*Analyse de l'année 2023.*[^11]\nTaux de 70,5 %"))
        self.assertEqual(r["ecarts"], [])

    def test_appel_de_note_en_exposant(self):
        r = self.lancer(self.pdf("Horizon 20332"), md_pages("Horizon 2033<sup>2</sup>"))
        self.assertEqual(r["ecarts"], [])

    def test_legende_de_graphique_dans_la_description(self):
        source = self.pdf("Transfert vers domicile")
        r = self.lancer(source, md_pages("*[Image : graphique, transfert vers domicile]*"))
        self.assertEqual(r["ecarts"], [])
        r = self.lancer(source, md_pages("*[Image : graphique, transfert vers]*"))
        self.assertEqual(self.ecarts(r), [(1, "mot_manquant")])

    def test_appel_de_note_ne_masque_pas_un_nombre_change(self):
        r = self.lancer(self.pdf("Horizon 20332"), md_pages("Horizon 2034[^2]"))
        self.assertEqual(self.ecarts(r), [(1, "nombre_manquant"), (1, "nombre_ajoute")])

    # --- images et scans

    def test_page_image_avec_seul_numero(self):
        import pymupdf
        doc = pymupdf.open(str(self.pdf("", images={1: [(72, 300, 500, 700), (72, 300, 500, 700)]})))
        doc[0].insert_text((290, 820), "1")  # seul texte de la page : son numéro
        source = self.d / "image.pdf"
        doc.save(str(source))
        r = self.lancer(source, md_pages("*[Image : schéma fictif avec du texte]*\n\nTexte relevé sur l'image"))
        self.assertEqual(self.ecarts(r), [(1, "sans_texte"), (1, "image")])
        self.assertIn("1 image ", self.message(r, "image"))

    def test_image_non_signalee_puis_signalee(self):
        source = self.pdf(PAGE_1, PAGE_2, PAGE_3, images={2: [(72, 300, 500, 700)]})
        r = self.lancer(source, md_pages(PAGE_1, PAGE_2, PAGE_3))
        self.assertEqual(self.ecarts(r), [(2, "image")])
        self.assertIn("pas signalée", self.message(r, "image"))
        description = "*[Image : carte fictive [zone A]\navec 88 points et un légendaire schéma]*"
        r = self.lancer(source, md_pages(PAGE_1, PAGE_2 + "\n\n" + description, PAGE_3))
        self.assertEqual(self.ecarts(r), [(2, "image")])
        self.assertNotIn("pas signalée", self.message(r, "image"))
        self.assertIn("à vérifier", self.message(r, "image"))

    def test_nombre_manquant_satisfait_par_une_description(self):
        source = self.pdf("Carte fictive 47", images={1: [(72, 300, 500, 700)]})
        r = self.lancer(source, md_pages("Carte fictive\n\n*[Image : 47]*"))
        self.assertEqual(self.ecarts(r), [(1, "image")])

    def test_page_sans_texte(self):
        r = self.lancer(donnees.pdf_scanne(self.d / "scan.pdf"), md_pages("Texte fictif dans une image"))
        self.assertEqual(self.ecarts(r), [(1, "sans_texte"), (1, "image")])
        self.assertEqual(r["statut"], "a_verifier")

    # --- erreurs

    def test_source_illisible(self):
        faux = self.d / "casse.pdf"
        faux.write_bytes(b"ceci n'est pas un PDF")
        for source in (faux, self.d / "absent.pdf", donnees.pdf_chiffre(self.d / "protege.pdf")):
            r = self.lancer(source, md_pages("Rien"))
            self.assertEqual(r["statut"], "a_verifier", source)
            self.assertTrue(r["erreur"], source)

    # --- Word et Excel

    def test_docx(self):
        source = donnees.docx_simple(self.d / "b.docx")
        fidele = "# Titre fictif du document\n\nUn paragraphe fictif pour les tests.\n"
        self.assertEqual(self.lancer(source, fidele)["statut"], "controle")
        r = self.lancer(source, fidele.replace("paragraphe ", ""))
        self.assertEqual(self.ecarts(r), [(None, "mot_manquant")])
        with zipfile.ZipFile(source, "a") as z:
            z.writestr("word/media/image1.png", b"image fictive")
        self.assertEqual(self.ecarts(self.lancer(source, fidele)), [(None, "image")])

    def test_xlsx(self):
        source = donnees.xlsx_simple(self.d / "c.xlsx")
        fidele = "## Notes fictives\n\n| Élève | Note |\n|---|---|\n| Élève A | 12 |\n| Élève B | 15 |\n"
        self.assertEqual(self.lancer(source, fidele)["ecarts"], [])
        r = self.lancer(source, fidele.replace("15", "16"))
        self.assertEqual(self.ecarts(r), [(None, "nombre_manquant"), (None, "nombre_ajoute")])


if __name__ == "__main__":
    unittest.main()
