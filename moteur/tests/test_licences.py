"""Licences des composants de Tesseract livrés dans le moteur intégré.

Vérifie, sans réseau, que chaque fichier copié par outils/preparer-moteur.ps1 est rattaché à un composant
du tableau de moteur/licences/TESSERACT-ET-BIBLIOTHEQUES.md, que chaque texte de licence cité existe
dans moteur/licences/tiers/, et que les sources exigées par la GPL et la LGPL sont prévues.
"""
import re
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
TABLEAU = RACINE / "moteur" / "licences" / "TESSERACT-ET-BIBLIOTHEQUES.md"
TIERS = RACINE / "moteur" / "licences" / "tiers"
SOURCES = RACINE / "moteur" / "sources-tierces"
SCRIPT = RACINE / "outils" / "preparer-moteur.ps1"


def dll_copiees():
    texte = SCRIPT.read_text(encoding="utf-8-sig")
    bloc = re.search(r"\$TESS_DLL = @\((.*?)\)", texte, re.S).group(1)
    return set(re.findall(r"'([^']+\.dll)'", bloc))


def lignes_du_tableau():
    """(fichiers livrés, textes de licence) pour chaque ligne du tableau des composants."""
    lignes = []
    for ligne in TABLEAU.read_text(encoding="utf-8").splitlines():
        cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if len(cellules) < 5 or not cellules[1].startswith("`"):
            continue
        fichiers = set(re.findall(r"`([^`]+)`", cellules[1]))
        textes = set(re.findall(r"`([^`]+)`", cellules[4]))
        lignes.append((fichiers, textes))
    return lignes


class LicencesDeTesseract(unittest.TestCase):
    def test_chaque_fichier_livre_a_une_ligne(self):
        couverts = set().union(*(f for f, _ in lignes_du_tableau()))
        attendus = dll_copiees() | {"tesseract.exe", "fra.traineddata", "eng.traineddata"}
        self.assertEqual(len(dll_copiees()), 26)
        self.assertEqual(attendus - couverts, set(), "fichiers livrés sans licence dans le tableau")

    def test_chaque_ligne_cite_des_textes_presents(self):
        for fichiers, textes in lignes_du_tableau():
            self.assertTrue(textes, f"aucun texte de licence pour {sorted(fichiers)}")
            for t in textes:
                chemin = TIERS / t
                self.assertTrue(chemin.is_file(), f"texte absent : {chemin}")
                self.assertGreater(chemin.stat().st_size, 300, f"texte trop court : {chemin}")

    def test_aucun_texte_orphelin(self):
        cites = set().union(*(t for _, t in lignes_du_tableau()))
        presents = {p.name for p in TIERS.iterdir() if p.is_file()}
        self.assertEqual(presents - cites, set(), "textes présents mais cités nulle part")

    def test_sources_gpl_et_lgpl_prevues(self):
        script = SCRIPT.read_text(encoding="utf-8-sig")
        # Archives officielles, empreintes relevées le 30/11/2026
        self.assertIn("mingw-w64-jbigkit-2.1-5.src.tar.zst", script)
        self.assertIn("402e264e13ffd10424d3217e83076d9e1e3ab0db16303a33d42a4bd4cda4088b", script)
        self.assertIn("libiconv-1.17.tar.gz", script)
        self.assertIn("8f74213b56238c85a50a5329f77e06198771e70dd9a739779f4c02f65d971313", script)
        recette = SOURCES / "libiconv-1.17-4-recette-msys2"
        for f in ("PKGBUILD", "fix-pointer-buf.patch", "0002-fix-cr-for-awk-in-configure.all.patch",
                  "0003-add-cp65001-as-utf8-alias.patch", "0004-fix-makefile-devel-assuming-gcc.patch", "iconv.pc"):
            self.assertTrue((recette / f).is_file(), f"recette incomplète : {f}")
        self.assertTrue((SOURCES / "LISEZMOI.md").is_file())


if __name__ == "__main__":
    unittest.main()
