"""Corrections de mise en forme des PDF convertis en Markdown.

Trois méthodes, choisies automatiquement par `ameliorer_pdf` :
- « cadres »  : documents Google Docs/Slides dont les cadres sont dessinés par des traits ;
                cadres reconstruits en tableaux, texte justifié recollé, liens réparés ;
- « tableaux » : PDF avec de vrais tableaux (documents officiels) ; tableaux reconstruits
                cellule par cellule, en-têtes et pieds de page répétés supprimés ;
- « markitdown » : texte simple ; seulement nettoyé.

Garde-fou : le résultat est comparé mot à mot à MarkItDown. S'il manque du texte
(hors en-têtes/pieds de page et adresses web), on garde MarkItDown nettoyé.
"""
from __future__ import annotations

import collections
import re

import pymupdf

# ----------------------------------------------------------------------------- nettoyage

PUCES_PRIVEES = ""   # puces des polices Symbol/Wingdings


def nettoyer_md(t: str) -> str:
    """Nettoyage commun à toutes les méthodes."""
    t = t.replace("\x0c", "\n").replace("\xad", "").replace("​", "")
    t = t.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("ﬄ", "ffl")
    t = re.sub(r"(?<=\S)[ \t]{2,}(?=\S)", " ", t)                      # espaces de justification
    t = re.sub(r"^[ \t]*[" + PUCES_PRIVEES + r"][ \t]*", "- ", t, flags=re.M)
    t = re.sub(r"[ \t]+$", "", t, flags=re.M)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip() + "\n"


# ----------------------------------------------------------------------------- outils communs

def _cle(txt):
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", txt)).strip()


def _en_marge(page, b):
    return b[3] < 110 or b[1] > page.rect.height - 90


def mobilier_de_page(doc):
    """Textes des marges haute/basse répétés sur au moins 2 pages (en-têtes, pieds, numéros)."""
    if len(doc) < 2:
        return set()
    c = collections.Counter()
    for page in doc:
        c.update({_cle(b[4]) for b in page.get_text("blocks") if b[6] == 0 and _en_marge(page, b)})
    return {k for k, n in c.items() if n >= 2 or re.fullmatch(r"#", k)}


def _reparer_liens(texte, liens):
    """Remplace une adresse coupée sur plusieurs lignes par l'adresse exacte du PDF."""
    # Séparateur non ambigu (une seule lecture possible) : temps linéaire, même sur un texte piégé.
    # Adresses plafonnées en longueur et en nombre (document forgé).
    for uri in sorted(liens, key=len, reverse=True)[:200]:
        if len(uri) < 12 or len(uri) > 2000:
            continue
        motif = r"(?:\s|<br>)*".join(re.escape(c) for c in uri)
        texte = re.sub(motif, lambda m: f"<{uri}>", texte)
    return texte


# ----------------------------------------------------------------------------- méthode « tableaux »

PUCES_CELLULE = r"[–•°▪■◦\-]"


def _nettoyer_ligne(t):
    t = t.replace("\xad", "").replace("\x0c", "")
    t = re.sub(r"^\s*[" + PUCES_PRIVEES + r"]\s*", "- ", t)
    t = re.sub(r"(?<=\S) {2,}", " ", t)
    return t.strip()


def _texte_cellule(page, rect):
    if rect is None:
        return None
    brut = page.get_text("text", clip=pymupdf.Rect(rect), sort=True)
    out = ""
    for l in (_nettoyer_ligne(l) for l in brut.splitlines() if l.strip()):
        if not out:
            out = l
        elif re.match(PUCES_CELLULE + r"\s", l):
            out += "<br>" + l
        else:
            out += " " + l
    return out.replace("|", "\\|")


def _lignes_tableau(page, tb):
    rows = []
    for r in tb.rows:
        cells = [_texte_cellule(page, c) for c in r.cells]
        for i in range(1, len(cells)):          # cellule fusionnée horizontalement
            if cells[i] is None and cells[i - 1]:
                cells[i] = cells[i - 1]
        rows.append([c or "" for c in cells])
    return rows


def _rendu_tableau_entete(rows):
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    entete = rows[0][0] == "" and all(rows[0][1:])
    tete, corps = (rows[0], rows[1:]) if entete else ([""] * n, rows)
    out = ["| " + " | ".join(tete) + " |", "|" + "---|" * n]
    for r in corps:
        if entete and r[0]:
            r = [f"**{r[0]}**"] + r[1:]
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def _suit(morceaux):
    """Vrai si au plus 2 petits blocs (moins de 60 caractères) séparent du tableau précédent."""
    n = 0
    for g, v in reversed(morceaux):
        if g == "table":
            return n <= 2
        if len(v) >= 60:
            return False
        n += 1
    return False


def methode_tableaux(doc, mobilier, retires=None):
    """`retires` reçoit le texte supprimé volontairement (en-têtes de tableau répétés)."""
    retires = retires if retires is not None else []
    morceaux = []
    for page in doc:
        tables = page.find_tables().tables
        elements = [(tb.bbox[1], "table", _lignes_tableau(page, tb)) for tb in tables]
        rects = [pymupdf.Rect(tb.bbox) for tb in tables]
        for b in page.get_text("blocks", sort=True):
            if b[6] != 0:
                continue
            if _en_marge(page, b) and _cle(b[4]) in mobilier:
                continue
            rb = pymupdf.Rect(b[:4])
            if any((rb & t).get_area() > 0.5 * rb.get_area() for t in rects):
                continue
            txt = "\n".join(_nettoyer_ligne(l) for l in b[4].splitlines() if l.strip())
            if txt:
                elements.append((b[1], "texte", txt))
        elements.sort(key=lambda e: e[0])
        for _, genre, val in elements:
            if genre == "table":
                prec = next((v for g, v in reversed(morceaux) if g == "table"), None)
                if prec and len(prec[0]) == len(val[0]) and _suit(morceaux):
                    if val[0] == prec[0]:                                  # en-tête répété
                        retires.append(" ".join(val[0]))
                        val = val[1:]
                    if val and val[0][0] == "" and any(val[0][1:]):        # ligne coupée
                        prec[-1] = [(a + " " + b).strip() for a, b in zip(prec[-1], val[0])]
                        val = val[1:]
                    prec.extend(val)
                    continue
            morceaux.append((genre, val))
    texte = "\n\n".join(_rendu_tableau_entete(v) if g == "table" else v for g, v in morceaux)
    # paragraphe coupé en deux blocs : une ligne qui commence par une minuscule continue la précédente
    return re.sub(r"(?<=[^\n|])\n\n(?=[a-zàâçéèêëîïôûùüÿœ])", "\n", texte)


# ----------------------------------------------------------------------------- méthode « cadres »

TOL = 3
NUM = re.compile(r"^(?:[IVX]+\.|\d+[).])\s")
PUCE = re.compile(r"^\s*(?:[●▪■•◦\-–]|o(?=\s))\s*​?\s*")


def _segments(page):
    H, V = [], []
    for dr in page.get_drawings():
        for it in dr["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.y - b.y) < 1 and abs(a.x - b.x) > 5:
                H.append((min(a.x, b.x), a.y, max(a.x, b.x), a.y))
            elif abs(a.x - b.x) < 1 and abs(a.y - b.y) > 5:
                V.append((a.x, min(a.y, b.y), a.x, max(a.y, b.y)))
    return H, V


def _se_touchent(s, t):
    return not (s[2] + TOL < t[0] or t[2] + TOL < s[0] or s[3] + TOL < t[1] or t[3] + TOL < s[1])


def grilles(page):
    """Composantes connexes de traits -> grilles (bbox, H, V), les plus extérieures seulement."""
    H, V = _segments(page)
    segs = [("h", s) for s in H] + [("v", s) for s in V]
    if len(segs) > 1500:          # dessin très chargé (graphique) : pas un cadre de texte
        return []
    parent = list(range(len(segs)))

    def f(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if _se_touchent(segs[i][1], segs[j][1]):
                parent[f(i)] = f(j)
    groupes = {}
    for i, s in enumerate(segs):
        groupes.setdefault(f(i), []).append(s)
    out = []
    for g in groupes.values():
        hs = [s for k, s in g if k == "h"]
        vs = [s for k, s in g if k == "v"]
        if len(hs) < 2 or len(vs) < 2:
            continue
        r = pymupdf.Rect(min(s[0] for _, s in g), min(s[1] for _, s in g),
                         max(s[2] for _, s in g), max(s[3] for _, s in g))
        out.append((r, hs, vs))
    return [g for g in out if not any(o is not g and o[0].contains(g[0] + (2, 2, -2, -2)) for o in out)]


def _regrouper(vals):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > TOL:
            out.append(v)
    return out


def _cellules(grille):
    r, hs, vs = grille
    ys = _regrouper([s[1] for s in hs])
    lignes = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1 - y0 < 4:
            continue
        xs = _regrouper([s[0] for s in vs if s[1] <= y0 + TOL and s[3] >= y1 - TOL])
        lignes.append([pymupdf.Rect(a, y0, b, y1) for a, b in zip(xs, xs[1:]) if b - a > 4])
    return [l for l in lignes if l]


def _lignes_visuelles(page, clip, exclure=()):
    """Lignes regroupées par ligne de base (le texte justifié éclate un mot par « ligne »)."""
    brut = []
    for b in page.get_text("dict", clip=clip)["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            t = "".join(s["text"] for s in l["spans"])
            t = re.sub(r"\s+", " ", t.replace("​", "").replace("\xad", "")).strip()
            c = pymupdf.Rect(l["bbox"])
            if any(z.contains(pymupdf.Point((c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2)) for z in exclure):
                continue
            if t:
                brut.append((c, t))
    brut.sort(key=lambda e: ((e[0].y0 + e[0].y1) / 2, e[0].x0))
    rangs = []
    for r, t in brut:
        yc = (r.y0 + r.y1) / 2
        if rangs and abs(yc - rangs[-1]["yc"]) < 3:
            rangs[-1]["morceaux"].append((r.x0, t))
            rangs[-1]["r"] |= r
        else:
            rangs.append({"yc": yc, "r": pymupdf.Rect(r), "morceaux": [(r.x0, t)]})
    return [(g["r"], " ".join(t for _, t in sorted(g["morceaux"]))) for g in rangs]


def _paragraphes(page, clip, dur, exclure=()):
    rangs = _lignes_visuelles(page, clip, exclure)
    if not rangs:
        return []
    gauche = min(r.x0 for r, _ in rangs)
    droite = max(r.x1 for r, _ in rangs)
    largeur = max(droite - gauche, 1)
    paras, out, prec = [], "", None
    for r, l in rangs:
        m = PUCE.match(l)
        if m and len(l) > m.end():
            l = ("  - " if l.lstrip().startswith("o") else "- ") + l[m.end():]
        if prec is None:
            out = l
        else:
            pr = prec
            tot = droite - pr.x1 > 25            # la ligne précédente s'arrête avant la marge droite
            if r.y0 - pr.y1 > 0.8 * pr.height:
                paras.append(out)
                out = l
            elif m or NUM.match(l):
                out += dur + l
            elif re.search(r"\w-$", out) and l[0].islower():
                out += l
            elif tot and (re.search(r"[.?!:;»”\"]$", out) or not l[0].islower()
                          or droite - pr.x1 > 0.35 * largeur):
                out += dur + l
            else:
                out += " " + l
        prec = r
    paras.append(out)
    return [p for p in paras if p]


def _rendu_grille(page, g):
    rows = [["<br>".join(_paragraphes(page, c + (1, 1, -1, -1), "<br>")).replace("|", "\\|") for c in ligne]
            for ligne in _cellules(g)]
    n = max(len(r) for r in rows)
    return [r + [""] * (n - len(r)) for r in rows]


def _md_tableau(rows):
    n = len(rows[0])
    out = ["| " + " | ".join([""] * n) + " |", "|" + "---|" * n]
    return "\n".join(out + ["| " + " | ".join(r) + " |" for r in rows])


def methode_cadres(doc, mobilier, retires=None):
    morceaux = []
    for page in doc:
        gs = grilles(page)
        elements = [(g[0].y0, "table", _rendu_grille(page, g)) for g in gs]
        for b in page.get_text("blocks", sort=True):
            if b[6] != 0 or not b[4].strip():
                continue
            if _en_marge(page, b) and _cle(b[4]) in mobilier:
                continue
            rb = pymupdf.Rect(b[:4])
            if any(g[0].contains(rb) for g in gs):
                continue
            for p in _paragraphes(page, rb, "\n", [g[0] for g in gs]):
                elements.append((b[1], "texte", p))
        elements.sort(key=lambda e: e[0])
        for i, (y, genre, val) in enumerate(elements):
            if genre == "table" and morceaux and morceaux[-1][0] == "table" and len(morceaux[-1][1][0]) == len(val[0]):
                prec = morceaux[-1][1]
                debut = next((c for c in val[0] if c), "")
                if i == 0 and y < 90 and debut and (debut[0].islower() or debut[0] in ";,"):
                    prec[-1] = [" ".join(x for x in (a, b) if x) for a, b in zip(prec[-1], val[0])]
                    val = val[1:]                   # phrase coupée par le saut de page
                prec.extend(val)                    # cadres qui se suivent : un seul tableau
                continue
            if genre == "texte" and morceaux and morceaux[-1][0] == "texte" and val[:1].islower() \
                    and not re.search(r"[.?!:;»”]$", morceaux[-1][1]):
                morceaux[-1] = ("texte", morceaux[-1][1] + " " + val)   # phrase coupée entre deux blocs
                continue
            morceaux.append((genre, val))
    return "\n\n".join(_md_tableau(v) if g == "table" else v for g, v in morceaux)


# ----------------------------------------------------------------------------- choix et contrôle

def _mots(t):
    t = t.replace("<br>", " ")
    t = re.sub(r"https?://\S+", " ", t)
    return collections.Counter(w.lower() for w in re.findall(r"\w+", t))


def ameliorer_pdf(source, texte_markitdown: str):
    """Renvoie (markdown, méthode, avertissement éventuel)."""
    base = nettoyer_md(texte_markitdown)
    try:
        doc = pymupdf.open(str(source))
    except Exception as exc:
        return base, "markitdown", f"mise en page non analysée ({exc})"
    with doc:
        producteur = (doc.metadata.get("producer") or "") + (doc.metadata.get("creator") or "")
        n_grilles = sum(len(grilles(p)) for p in doc)
        n_tableaux = sum(1 for p in doc for t in p.find_tables().tables if t.row_count >= 2 and t.col_count >= 2)
        if n_grilles and "Google" in producteur:
            methode, fonction = "cadres", methode_cadres
        elif n_tableaux:
            methode, fonction = "tableaux", methode_tableaux
        elif n_grilles:
            methode, fonction = "cadres", methode_cadres
        else:
            return base, "markitdown", None
        mobilier = mobilier_de_page(doc)
        liens = {l["uri"] for p in doc for l in p.get_links() if l.get("uri")}
        retires = []
        try:
            candidat = nettoyer_md(_reparer_liens(fonction(doc, mobilier, retires), liens))
        except Exception as exc:
            return base, "markitdown", f"mise en page « {methode} » impossible ({type(exc).__name__}: {exc})"
    # mots tolérés comme absents : en-têtes/pieds de page, morceaux d'adresses web, puces « o »
    toleres = set(_mots(" ".join(mobilier) + " " + " ".join(retires))) | {"o"}
    for u in list(liens) + re.findall(r"https?://\S+", base):
        toleres |= set(w.lower() for w in re.findall(r"\w+", u))
    manque = {w: n for w, n in (_mots(base) - _mots(candidat)).items() if w not in toleres}
    total = sum(_mots(base).values()) or 1
    if sum(manque.values()) > max(3, total // 200):
        exemples = ", ".join(sorted(manque)[:8])
        return base, "markitdown", (f"mise en page « {methode} » écartée : {sum(manque.values())} mot(s) "
                                    f"auraient été perdus ({exemples}…)")
    return candidat, f"markitdown + {methode}", None
