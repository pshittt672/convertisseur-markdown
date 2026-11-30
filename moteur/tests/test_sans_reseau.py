"""Tests du moteur INTÉGRÉ (tâche 5) : conversion sans réseau et isolement du Python du poste.

Nécessite src-tauri\\moteur\\ (outils\\preparer-moteur.ps1) ; sinon les tests sont ignorés.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import donnees  # noqa: E402

RACINE = Path(__file__).resolve().parents[2]
INTEGRE = RACINE / "src-tauri" / "moteur"
PYTHON = INTEGRE / "python" / "python.exe"
CONVERTIR = INTEGRE / "scripts" / "convertir.py"
TESSERACT = INTEGRE / "tesseract" / "tesseract.exe"

# Lanceur : remplace toute ouverture de connexion réseau par une erreur, puis lance convertir.py.
LANCEUR = (
    "import socket, sys, runpy\n"
    "def interdit(*a, **k):\n"
    "    raise OSError('réseau interdit')\n"
    "socket.socket.connect = interdit\n"
    "socket.socket.connect_ex = interdit\n"
    "socket.socket.sendto = interdit\n"
    "socket.create_connection = interdit\n"
    "socket.getaddrinfo = interdit\n"
    "sys.argv = sys.argv[1:]\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
)


def environnement(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.update(extra)
    return env


@unittest.skipUnless(PYTHON.exists(), "moteur intégré absent : lancer outils\\preparer-moteur.ps1")
class TestMoteurIntegre(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_sans_reseau(self):
        fichiers = [donnees.pdf_texte(self.d / "texte.pdf"), donnees.pdf_scanne(self.d / "scanne.pdf"),
                    donnees.docx_simple(self.d / "simple.docx"), donnees.xlsx_simple(self.d / "classeur.xlsx")]
        res = subprocess.run(
            [str(PYTHON), "-I", "-S", "-c", LANCEUR, str(CONVERTIR), "--json",
             "--tesseract", str(TESSERACT), "--tessdata", str(INTEGRE / "tesseract" / "tessdata"),
             *map(str, fichiers)],
            capture_output=True, text=True, encoding="utf-8", env=environnement(), timeout=600)
        lignes = [json.loads(l) for l in res.stdout.splitlines() if l.startswith("{")]
        resultats = {Path(l["source"]).name: l for l in lignes if "bilan" not in l}
        self.assertEqual({n: r["statut"] for n, r in resultats.items()},
                         {"texte.pdf": "ok", "scanne.pdf": "ok", "simple.docx": "ok", "classeur.xlsx": "ok"},
                         res.stderr[-2000:])
        self.assertTrue(resultats["scanne.pdf"]["methode"].startswith("OCR"))
        self.assertIn("fictif", (self.d / "scanne.md").read_text(encoding="utf-8").lower())
        self.assertNotIn("réseau interdit", res.stderr)

    def test_isolement_du_poste(self):
        piege = self.d / "piege"
        piege.mkdir()
        (piege / "pymupdf.py").write_text("raise ImportError('faux pymupdf du poste')", encoding="utf-8")
        res = subprocess.run(
            [str(PYTHON), "-I", "-S", "-c", "import pymupdf, sys; print(pymupdf.__file__)"],
            capture_output=True, text=True, encoding="utf-8",
            env=environnement(PYTHONPATH=str(piege)), timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(Path(res.stdout.strip()).resolve().is_relative_to(INTEGRE.resolve()), res.stdout)


if __name__ == "__main__":
    unittest.main()
