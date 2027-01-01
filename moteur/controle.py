#!/usr/bin/env python3
"""Contrôle déterministe d'un .md relu face à son document d'origine, sans rien modifier.

Les nombres et les mots sont comptés page par page (repères « ## Page N » d'un PDF), en tolérant les
différences de mise en forme. En cas de doute, l'écart est signalé.

Usage : python controle.py --json --source DOCUMENT --md FICHIER [--debut N --fin N]
        une ligne JSON {"source", "md", "statut", "ecarts", "erreur"} ; statut « controle » seulement
        sans aucun écart ni erreur.

Limites : le sens, l'ordre et la place des éléments dans un tableau ne sont pas contrôlés (seuls les
comptes le sont), ni la ponctuation (hors signe moins), ni les mots de moins de 3 lettres.
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

# Les modules voisins doivent être trouvés même en mode isolé (-I).
_DOSSIER = str(Path(__file__).resolve().parent)
if _DOSSIER not in sys.path:
    sys.path.insert(0, _DOSSIER)

from garde import chemin_systeme, verifier_document  # noqa: E402
from reference import images_significatives, texte_docx, texte_xlsx  # noqa: E402

for flux in (sys.stdout, sys.stderr):
    try:
        flux.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

MARGE = 0.12          # part de la hauteur de page où se trouvent en-têtes et pieds de page
SEUIL_PROCHE = 0.75   # ressemblance (difflib) à partir de laquelle un mot est dit « corrigé »

RE_JETON = re.compile(r"(?:(?<![\w.\-])-(?=\d))?\d+(?:\.\d+)*|[^\W\d_]{3,}")
RE_REPERE = re.compile(r"^## Page (\d+)[ \t]*$", re.M)
RE_NOTE = re.compile(r"\[\^(\d+)\]:?")
RE_EXPOSANT = re.compile(r"<sup>\[?(\d+)\]?</sup>", re.I)  # appel de note écrit en exposant
RE_NOMBRE_NOTE = re.compile(r"(\d+(?:[.,]\d+)?)[.,]?[*_]*\[\^(\d+)\]")  # nombre suivi d'un appel de note
RE_MILLIERS = re.compile(r"(?<![\d.,])\d{1,3}(?: \d{3})+(?!\d)")
RE_LISTE_NUMEROTEE = re.compile(r"^[ \t]*\d+[.)][ \t]", re.M)


# --------------------------------------------------------------------------- normalisation

def normaliser(texte: str) -> str:
    """Forme commune à l'original et au .md : Unicode, tirets, casse, milliers, virgule décimale."""
    t = unicodedata.normalize("NFKC", texte).replace("\r", "").replace("\xad", "").replace("\u200b", "")
    t = re.sub("[\u2010-\u2015\u2212]", "-", t).replace("œ", "oe").replace("Œ", "OE").casefold()
    t = re.sub(r"[*`~_]", "", t)
    t = RE_MILLIERS.sub(lambda m: m.group().replace(" ", ""), t)
    return re.sub(r"(?<=\d) ?,(?=\d)", ".", t)  # « 70 ,5 » se lit 70,5


def jetons(texte: str) -> Counter:
    """Nombres et mots (3 lettres au moins) d'un texte normalisé, avec leur nombre d'occurrences."""
    return Counter(RE_JETON.findall(texte))


def est_nombre(jeton: str) -> bool:
    return jeton[-1].isdigit()


def sans_descriptions(texte: str) -> tuple[str, list[str]]:
    """Retire les passages *[Image …]* (crochets internes et plusieurs lignes admis) et les renvoie."""
    reste, descriptions, fin = [], [], 0
    for m in re.finditer(r"\*\[Image", texte):
        if m.start() < fin:
            continue
        niveau = 0
        for i in range(m.start() + 1, len(texte)):
            niveau += {"[": 1, "]": -1}.get(texte[i], 0)
            if not niveau:
                if texte[i + 1:i + 2] == "*":
                    reste.append(texte[fin:m.start()])
                    descriptions.append(texte[m.start():i + 2])
                    fin = i + 2
                break
    reste.append(texte[fin:])
    return " ".join(reste), descriptions


def nettoyer_md(texte: str) -> str:
    """Retire la syntaxe Markdown et le HTML simple (les appels de note sont relevés avant)."""
    t = re.sub(r"<!--.*?-->", " ", texte, flags=re.S)
    t = re.sub(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>\n]*)?/?>", " ", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)          # image incorporée
    t = re.sub(r"\]\([^)\s]*\)", "]", t)                 # lien : seul le texte affiché compte
    t = RE_NOTE.sub(" ", t)
    t = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>])", r"\1", t)
    return html.unescape(t)


# --------------------------------------------------------------------------- original PDF

def mobilier(doc) -> list[list[str]]:
    """Pour chaque page, les lignes d'en-tête et de pied à ne pas exiger : répétées sur plus de la moitié
    des pages, ou numéro de page isolé."""
    marges = []
    for page in doc:
        lignes = []
        for bloc in page.get_text("dict")["blocks"]:
            for ligne in bloc.get("lines", []):
                zone = ligne["bbox"] * page.rotation_matrix if page.rotation else ligne["bbox"]
                if zone[3] < MARGE * page.rect.height or zone[1] > (1 - MARGE) * page.rect.height:
                    texte = normaliser("".join(s["text"] for s in ligne["spans"])).strip()
                    if texte:
                        lignes.append(texte)
        marges.append(lignes)
    n = len(marges)

    def souvent(compte: int) -> bool:
        return compte >= 2 and compte > n / 2

    def cle(ligne: str) -> str:
        return re.sub(r"\d+", "#", ligne)

    repetes = Counter(c for lignes in marges for c in {cle(l) for l in lignes if not l.isdigit()})
    # numéro imprimé différent du numéro de page (couverture) : écart constant sur la plupart des pages
    decalages = Counter(d for i, lignes in enumerate(marges, start=1)
                        for d in {int(l) - i for l in lignes if l.isdigit() and len(l) < 5})
    resultat = []
    for i, lignes in enumerate(marges, start=1):
        resultat.append([l for l in lignes
                         if (l.isdigit() and len(l) < 5 and (int(l) == i or souvent(decalages[int(l) - i])))
                         or (not l.isdigit() and souvent(repetes[cle(l)]))])
    return resultat


# --------------------------------------------------------------------------- comparaison

def chercher_coupes(manque: dict, ajout: dict, originaux: dict) -> None:
    """Jeton du .md que l'original coupe sur plusieurs lignes (« 120,\\n5 ») : consomme ses fragments."""
    coupure = r"(?:-?[ \t]*\n\s*)?"
    pris = set()
    for n in ajout:
        voisines = [n] if n is None else [n, n - 1, n + 1]
        for jeton in list(ajout[n].elements()):
            corps = coupure.join("[.,]" if c == "." else re.escape(c) for c in jeton)
            if est_nombre(jeton):
                motif = rf"(?<!\d)(?<!\d[.,]){corps}(?!\d)(?![.,]\d)"
            else:
                motif = rf"(?<![^\W\d_]){corps}(?![^\W\d_])"
            for k, m in ((k, m) for k in voisines if k in originaux for m in re.finditer(motif, originaux[k])):
                if "\n" not in m.group() or (k, m.start()) in pris:
                    continue
                fragments = jetons(m.group())
                if all(manque[k][f] >= c for f, c in fragments.items()):
                    manque[k] -= fragments
                    ajout[n][jeton] -= 1
                    pris.add((k, m.start()))
                    break


def comparer(originaux: dict, textes_md: dict, exiges: dict, toleres: dict) -> tuple[dict, dict]:
    """Renvoie, par page, les jetons absents du .md et les jetons ajoutés par le .md."""
    manque, ajout, descriptions, notes = {}, {}, {}, {}
    for n in originaux:
        brut = RE_EXPOSANT.sub(r"[^\1]", textes_md.get(n, ""))
        notes[n] = Counter(RE_NOTE.findall(brut))
        reste, descs = sans_descriptions(brut)
        descriptions[n] = jetons(normaliser(nettoyer_md(" ".join(descs))))
        ecrit = jetons(normaliser(nettoyer_md(reste)))
        # appel de note collé à un nombre : « 2033 » + note 2 est extrait « 20332 » de l'original
        for m in RE_NOMBRE_NOTE.finditer(reste):
            nombre, note = normaliser(m.group(1)), m.group(2)
            for colle in (nombre + note, f"{nombre}.{note}"):
                if ecrit[nombre] > 0 and notes[n][note] > 0 and exiges[n][colle] > ecrit[colle]:
                    ecrit[nombre] -= 1
                    ecrit[colle] += 1
                    notes[n][note] -= 1
                    break
        manque[n] = exiges[n] - ecrit
        ajout[n] = ecrit - exiges[n]
    chercher_coupes(manque, ajout, originaux)
    for n in originaux:
        ajout[n] -= toleres[n]
    for n in originaux:  # contenu déplacé sur la page voisine
        if n is None:
            continue
        for k in (n - 1, n + 1):
            if k in originaux:
                communs = manque[n] & ajout[k]
                manque[n] -= communs
                ajout[k] -= communs
    for n in originaux:  # un élément manquant peut figurer dans une description d'image ou un appel de note
        manque[n] = manque[n] - notes[n] - descriptions[n]
        manque[n] = +manque[n]
        ajout[n] = +ajout[n]
    return manque, ajout


def ecart(page, genre: str, message: str) -> dict:
    return {"page": page, "type": genre, "message": message}


def liste(elements) -> str:
    return ", ".join(j.replace(".", ",") if est_nombre(j) else j for j in elements)


def ecarts_de_contenu(page, manque: Counter, ajout: Counter) -> list[dict]:
    absents = [j for j in manque.elements() if not est_nombre(j)]
    ajoutes = [j for j in ajout.elements() if not est_nombre(j)]
    corriges, restants = [], []
    for mot in absents:
        proches = difflib.get_close_matches(mot, ajoutes, n=1, cutoff=SEUIL_PROCHE)
        if proches:
            ajoutes.remove(proches[0])
            corriges.append(f"{mot} → {proches[0]}")
        else:
            restants.append(mot)
    groupes = (("nombre_manquant", "Nombres absents du .md : ", [j for j in manque.elements() if est_nombre(j)]),
               ("nombre_ajoute", "Nombres absents de l'original : ", [j for j in ajout.elements() if est_nombre(j)]),
               ("mot_corrige", "Mots modifiés : ", corriges),
               ("mot_manquant", "Mots absents du .md : ", restants),
               ("mot_ajoute", "Mots absents de l'original : ", ajoutes))
    return [ecart(page, genre, debut + (", ".join(v) if genre == "mot_corrige" else liste(v)))
            for genre, debut, v in groupes if v]


def ecart_image(page, images: int, signalees: int) -> dict:
    message = f"{images} image{'s' if images > 1 else ''} : valeurs à vérifier à l'œil sur l'original"
    if signalees < images:
        message += " ; au moins une image n'est pas signalée dans le .md"
    return ecart(page, "image", message)


# --------------------------------------------------------------------------- documents

def decouper(md: str, attendues: range) -> tuple[dict, list[dict]]:
    """Découpe le .md sur ses repères de page ; signale repères absents, en double ou hors ordre."""
    reperes = list(RE_REPERE.finditer(md))
    numeros = [int(m.group(1)) for m in reperes]
    pages: dict[int, str] = {}
    for i, (m, n) in enumerate(zip(reperes, numeros)):
        suite = reperes[i + 1].start() if i + 1 < len(reperes) else len(md)
        debut = 0 if i == 0 else m.end()  # le texte placé avant le premier repère lui est rattaché
        morceau = md[debut:m.start()] + md[m.end():suite] if i == 0 else md[debut:suite]
        pages[n] = pages.get(n, "") + "\n" + morceau
    compte = Counter(numeros)
    ecarts = [ecart(n, "page", "Repère de page absent du .md") for n in attendues if not compte[n]]
    ecarts += [ecart(n, "page", "Repère de page en double") for n, c in compte.items() if c > 1]
    ecarts += [ecart(n, "page", "Repère de page inattendu") for n in compte if n not in attendues]
    plus_haut = 0
    for n in dict.fromkeys(numeros):
        if n < plus_haut:
            ecarts.append(ecart(n, "page", "Repère de page hors ordre"))
        plus_haut = max(plus_haut, n)
    return pages, ecarts


def controler_pdf(source: Path, md: str, debut: int | None, fin: int | None) -> list[dict]:
    import pymupdf
    with pymupdf.open(chemin_systeme(source)) as doc:
        if doc.needs_pass:
            raise ValueError("PDF protégé par mot de passe : impossible de le lire sans le mot de passe")
        debut, fin = 1 if debut is None else debut, len(doc) if fin is None else fin
        if not 1 <= debut <= fin <= len(doc):
            raise ValueError(f"Pages {debut} à {fin} hors du document ({len(doc)} pages)")
        attendues = range(debut, fin + 1)
        textes = {n: doc[n - 1].get_text("text") for n in attendues}
        images = images_significatives(doc)
        marges = mobilier(doc)

    pages_md, ecarts = decouper(md, attendues)
    originaux = {n: normaliser(t) for n, t in textes.items()}
    toleres = {n: jetons("\n".join(marges[n - 1])) for n in attendues}
    exiges = {n: jetons(originaux[n]) - toleres[n] for n in attendues}
    # une page image dont le seul texte est son numéro ou son en-tête est traitée comme un scan
    scans = [n for n in attendues if not textes[n].strip() or (images[n - 1] and not exiges[n])]
    ecarts += [ecart(n, "sans_texte", "Page sans texte extractible (scan) : contrôle automatique impossible")
               for n in scans]
    signalees = {n: len(sans_descriptions(t)[1]) for n, t in pages_md.items()}
    reperes = bool(pages_md)
    if not reperes:
        ecarts = [e for e in ecarts if e["type"] != "page"]
        ecarts.append(ecart(None, "page", "Aucun repère « ## Page N » dans le .md : comparaison page par page "
                                          "impossible, document comparé en entier"))
        signalees = {None: len(sans_descriptions(md)[1])}
    total = sum(len(images[n - 1]) for n in attendues)
    for n in attendues:
        if images[n - 1]:
            vues = signalees.get(n, 0) if reperes else signalees[None] - total + len(images[n - 1])
            ecarts.append(ecart_image(n, len(images[n - 1]), vues))

    if not reperes:
        originaux = {None: "\n".join(originaux.values())}
        exiges = {None: sum(exiges.values(), Counter())}
        toleres = {None: sum(toleres.values(), Counter())}
        pages_md = {None: md}
    else:
        # pages inattendues du .md : leur contenu est compté comme ajouté
        for n in pages_md:
            if n not in originaux:
                originaux[n], exiges[n], toleres[n] = "", Counter(), Counter()
        for n in scans:  # rien à comparer : le texte lu sur l'image ne peut pas être vérifié
            originaux.pop(n)
    manque, ajout = comparer(originaux, pages_md, exiges, toleres)
    for n in originaux:
        ecarts += ecarts_de_contenu(n, manque[n], ajout[n])
    return sorted(ecarts, key=lambda e: e["page"] or 0)  # tri stable : l'ordre des types est conservé


def controler_office(source: Path, md: str) -> list[dict]:
    """Word et Excel : pas de pages, le document est comparé en entier."""
    ext = source.suffix.lower()
    if ext == ".docx":
        texte = texte_docx(source)
        # les numéros des listes automatiques de Word ne sont pas dans son texte
        texte, md = RE_LISTE_NUMEROTEE.sub("", texte), RE_LISTE_NUMEROTEE.sub("", md)
    else:
        # « --- Feuille X --- » : seul le nom d'une feuille non vide est attendu dans le .md
        texte = re.sub(r"^--- Feuille .* ---\n(?=\n|\Z)", "", texte_xlsx(source), flags=re.M)
        texte = re.sub(r"^--- Feuille (.*) ---$", r"\1", texte, flags=re.M)
    original = normaliser(texte)
    ecarts = []
    with zipfile.ZipFile(chemin_systeme(source)) as z:
        medias = [i for i in z.namelist() if i.startswith(("word/media/", "xl/media/")) and not i.endswith("/")]
    if medias:
        ecarts.append(ecart_image(None, len(medias), len(sans_descriptions(md)[1])))
    if not jetons(original):
        ecarts.append(ecart(None, "sans_texte", "Aucun texte extractible : contrôle automatique impossible"))
    manque, ajout = comparer({None: original}, {None: md}, {None: jetons(original)}, {None: Counter()})
    return ecarts + ecarts_de_contenu(None, manque[None], ajout[None])


def controler(source: Path, md: Path, debut: int | None = None, fin: int | None = None) -> dict:
    r = {"source": str(source), "md": str(md), "statut": "a_verifier", "ecarts": [], "erreur": None}
    try:
        verifier_document(chemin_systeme(source))
        verifier_document(chemin_systeme(md))
        with open(chemin_systeme(md), encoding="utf-8-sig") as f:
            texte = f.read()
        ext = source.suffix.lower()
        if ext == ".pdf":
            r["ecarts"] = controler_pdf(source, texte, debut, fin)
        elif ext in (".docx", ".xlsx"):
            r["ecarts"] = controler_office(source, texte)
        else:
            raise ValueError("format non pris en charge")
        if not r["ecarts"]:
            r["statut"] = "controle"
    except Exception as exc:  # jamais de faux « controle »
        r["erreur"] = str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__}: {exc}"
    return r


def main() -> int:
    parser = argparse.ArgumentParser(description="Contrôle un .md relu face à son document d'origine.")
    parser.add_argument("--source", required=True)
    parser.add_argument("--md", required=True)
    parser.add_argument("--debut", type=int, help="Première page du PDF attendue dans ce .md")
    parser.add_argument("--fin", type=int, help="Dernière page du PDF attendue dans ce .md")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    print(json.dumps(controler(Path(args.source), Path(args.md), args.debut, args.fin), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
