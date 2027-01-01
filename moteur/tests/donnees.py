"""Fabrique des documents de test au contenu fictif (aucune donnée réelle)."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf

TEXTE = ("La liberté consiste à pouvoir faire tout ce qui ne nuit pas à autrui. "
         "Ce paragraphe fictif sert uniquement aux tests du convertisseur. ") * 4


def pdf_au_chemin_long(base: Path, nom: str = "document.pdf", longueur: int = 270) -> Path:
    """PDF fictif rangé dans des dossiers imbriqués dont le chemin dépasse `longueur` caractères (Windows)."""
    import os
    profond = base
    while len(str(profond)) < longueur:
        profond = profond / ("dossier-assez-long-" + str(len(str(profond))))
    os.makedirs("\\\\?\\" + str(profond))
    os.replace(pdf_texte(base / "court.pdf"), "\\\\?\\" + str(profond / nom))
    return profond / nom


def pdf_texte(chemin: Path, texte: str = TEXTE) -> Path:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), "Titre fictif\n\n" + texte, fontsize=11)
    doc.save(str(chemin))
    return chemin


def pdf_pages(chemin: Path, textes: list[str], images: dict | None = None) -> Path:
    """PDF fictif : une page par texte ; `images` associe un numéro de page à des rectangles d'image."""
    doc = pymupdf.open()
    for n, texte in enumerate(textes, start=1):
        page = doc.new_page()
        if texte:
            page.insert_text((72, 120), texte, fontsize=11)
        for k, rect in enumerate((images or {}).get(n, [])):
            motif = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
            motif.set_rect(motif.irect, (40 * n % 256, 90 * k % 256, 150))
            page.insert_image(pymupdf.Rect(rect), pixmap=motif, keep_proportion=False)
    doc.save(str(chemin))
    return chemin


def pdf_tableau_deux_pages(chemin: Path) -> Path:
    doc = pymupdf.open()
    for n in range(2):
        page = doc.new_page()
        page.insert_text((72, 60), "Document d'essai fictif", fontsize=9)
        page.insert_text((72, 800), f"Page {n + 1} / 2 - document d'essai", fontsize=9)
        y0 = 120
        for i in range(6):
            y = y0 + i * 40
            page.draw_line((72, y), (520, y))
            if i < 5:
                vals = (["Critère", "Niveau 1", "Niveau 2"] if i == 0
                        else [f"Critère {n}{i}", f"Description fictive {i}", f"Autre texte {i}"])
                for j, v in enumerate(vals):
                    page.insert_text((78 + j * 150, y + 24), v, fontsize=10)
        for x in (72, 222, 372, 520):
            page.draw_line((x, y0), (x, y0 + 200))
    doc.save(str(chemin))
    return chemin


def pdf_scanne(chemin: Path) -> Path:
    """Une page qui ne contient qu'une image de texte (aucun texte extractible)."""
    source = pymupdf.open()
    p = source.new_page(width=420, height=200)
    p.insert_text((30, 100), "Texte fictif dans une image", fontsize=22)
    image = p.get_pixmap(dpi=200)
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=200)
    page.insert_image(page.rect, pixmap=image)
    doc.save(str(chemin))
    return chemin


def pdf_chiffre(chemin: Path, mot_de_passe: str = "fictif") -> Path:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Contenu protégé fictif")
    doc.save(str(chemin), encryption=pymupdf.PDF_ENCRYPT_AES_256,
             owner_pw=mot_de_passe, user_pw=mot_de_passe)
    return chemin


def docx_simple(chemin: Path) -> Path:
    """Document Word minimal écrit à la main (un titre, un paragraphe)."""
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    corps = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
             '<w:p><w:r><w:t>Titre fictif du document</w:t></w:r></w:p>'
             '<w:p><w:r><w:t>Un paragraphe fictif pour les tests.</w:t></w:r></w:p>'
             '</w:body></w:document>')
    with zipfile.ZipFile(chemin, "w") as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", corps)
    return chemin


def xlsx_ligne_aberrante(chemin: Path) -> Path:
    """Classeur fictif dont une ligne porte le numéro 4 milliards (attaque mémoire constatée à l'audit)."""
    import re
    xlsx_simple(chemin)
    temporaire = chemin.with_suffix(".tmp.xlsx")
    with zipfile.ZipFile(chemin) as source, zipfile.ZipFile(temporaire, "w", zipfile.ZIP_DEFLATED) as cible:
        for info in source.infolist():
            donnees = source.read(info.filename)
            if info.filename.startswith("xl/worksheets/sheet"):
                texte = donnees.decode("utf-8")
                texte = re.sub(r'<row r="3"', '<row r="4000000000"', texte)
                texte = re.sub(r'r="([A-Z]+)3"', r'r="\g<1>4000000000"', texte)
                texte = re.sub(r'<dimension ref="[^"]*"/>', '<dimension ref="A1:B4000000000"/>', texte)
                donnees = texte.encode("utf-8")
            cible.writestr(info, donnees)
    temporaire.replace(chemin)
    return chemin


def docx_bombe(chemin: Path, mega_octets: int = 80) -> Path:
    """Document Word fictif minuscule qui se décompresse en un énorme fichier (bombe de décompression)."""
    docx_simple(chemin)
    temporaire = chemin.with_suffix(".tmp.docx")
    with zipfile.ZipFile(chemin) as source, zipfile.ZipFile(temporaire, "w", zipfile.ZIP_DEFLATED) as cible:
        for info in source.infolist():
            cible.writestr(info.filename, source.read(info.filename))
        cible.writestr("word/media/remplissage.bin", b"\0" * (mega_octets * 1024 * 1024))
    temporaire.replace(chemin)
    return chemin


def xlsx_simple(chemin: Path) -> Path:
    import openpyxl
    classeur = openpyxl.Workbook()
    feuille = classeur.active
    feuille.title = "Notes fictives"
    feuille.append(["Élève", "Note"])
    feuille.append(["Élève A", 12])
    feuille.append(["Élève B", 15])
    classeur.save(str(chemin))
    return chemin
