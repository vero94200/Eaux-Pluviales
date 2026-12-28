"""Conversion entre le tableau de saisie des surfaces et les objets Surface.

Aucune dépendance à Streamlit ni à pandas : on travaille sur des listes de dictionnaires.
"""
from __future__ import annotations

import math

from .modeles import Materiau, Surface, Troncon, TypeSurface

COL_NOM = "Nom"
COL_TYPE = "Type"
COL_AIRE = "Aire (m²)"
COL_CR = "Cr (vide = Cr du type)"
COLONNES = [COL_NOM, COL_TYPE, COL_AIRE, COL_CR]


def _vide(x) -> bool:
    return x is None or x == "" or (isinstance(x, float) and math.isnan(x))

# Types et aires proposés d'office dans un nouveau projet (codes de data/ruissellement.csv).
TYPES_PAR_DEFAUT = ["toiture", "chaussee_enrobe", "parking_enrobe", "trottoir", "espace_vert_plat"]
AIRES_PAR_DEFAUT = {
    "toiture": 1000.0,
    "chaussee_enrobe": 1000.0,
    "parking_enrobe": 100.0,
    "trottoir": 400.0,
    "espace_vert_plat": 500.0,
}


def lignes_par_defaut(types: list[TypeSurface]) -> list[dict]:
    """Lignes pré-remplies (nom, type, aire et Cr indicatifs) pour un projet sans surface."""
    par_code = {t.code: t for t in types}
    return [
        {
            COL_NOM: par_code[c].libelle,
            COL_TYPE: par_code[c].libelle,
            COL_AIRE: AIRES_PAR_DEFAUT.get(c),
            COL_CR: par_code[c].cr,
        }
        for c in TYPES_PAR_DEFAUT
        if c in par_code
    ]


def lignes_depuis_surfaces(surfaces: list[Surface], types: list[TypeSurface]) -> list[dict]:
    """Surfaces -> lignes du tableau de saisie."""
    libelle = {t.code: t.libelle for t in types}
    lignes = []
    for s in surfaces:
        type_defaut = next((t for t in types if t.code == s.type_code), None)
        cr_saisi = None if (type_defaut is not None and abs(type_defaut.cr - s.cr) < 1e-12) else s.cr
        lignes.append(
            {
                COL_NOM: s.nom,
                COL_TYPE: libelle.get(s.type_code),
                COL_AIRE: s.aire_m2,
                COL_CR: cr_saisi,
            }
        )
    return lignes


def surfaces_depuis_lignes(
    lignes: list[dict], types: list[TypeSurface]
) -> tuple[list[Surface], list[str]]:
    """Lignes du tableau -> (surfaces valides, messages d'erreur).

    Les lignes entièrement vides sont ignorées. Un Cr laissé vide reprend celui du type.
    """
    par_libelle = {t.libelle: t for t in types}
    surfaces: list[Surface] = []
    erreurs: list[str] = []

    for i, ligne in enumerate(lignes, start=1):
        nom = ligne.get(COL_NOM)
        libelle = ligne.get(COL_TYPE)
        aire = ligne.get(COL_AIRE)
        cr = ligne.get(COL_CR)
        if all(_vide(v) for v in (nom, libelle, aire, cr)):
            continue
        if (_vide(aire) or float(aire) <= 0) and _vide(cr) and (_vide(nom) or nom == libelle):
            continue  # ligne pré-remplie par défaut, pas encore renseignée
        if _vide(aire) or float(aire) <= 0:
            erreurs.append(f"Ligne {i} : l'aire doit être renseignée et supérieure à 0.")
            continue

        type_surface = par_libelle.get(libelle) if not _vide(libelle) else None
        if _vide(cr):
            if type_surface is None:
                erreurs.append(f"Ligne {i} : choisissez un type ou saisissez un Cr.")
                continue
            cr_utilise = type_surface.cr
        else:
            cr_utilise = float(cr)

        nom_utilise = str(nom) if not _vide(nom) else (type_surface.libelle if type_surface else f"Surface {i}")
        try:
            surfaces.append(
                Surface(
                    nom=nom_utilise,
                    aire_m2=float(aire),
                    cr=cr_utilise,
                    type_code=type_surface.code if type_surface else "",
                )
            )
        except ValueError as e:
            erreurs.append(f"Ligne {i} : {e}")

    return surfaces, erreurs


# --------------------------------------------------------------------------
# Tronçons du réseau
# --------------------------------------------------------------------------
COL_T_NOM = "Tronçon"
COL_T_AMONT = "Regard amont"
COL_T_AVAL = "Regard aval"
COL_T_LONG = "Longueur (m)"
COL_T_PENTE = "Pente (%)"
COL_T_AIRE = "Bassin versant propre (m²)"
COL_T_CR = "Cr propre (vide = Cr moyen du projet)"
COL_T_MAT = "Matériau"
COL_T_DN = "DN imposé (mm, optionnel)"
COLONNES_TRONCONS = [
    COL_T_NOM, COL_T_AMONT, COL_T_AVAL, COL_T_LONG, COL_T_PENTE,
    COL_T_AIRE, COL_T_CR, COL_T_MAT, COL_T_DN,
]


def lignes_depuis_troncons(troncons: list[Troncon], materiaux: list[Materiau]) -> list[dict]:
    libelle = {m.code: m.libelle for m in materiaux}
    return [
        {
            COL_T_NOM: t.nom,
            COL_T_AMONT: t.regard_amont,
            COL_T_AVAL: t.regard_aval,
            COL_T_LONG: t.longueur_m,
            COL_T_PENTE: t.pente_m_m * 100.0,
            COL_T_AIRE: t.aire_propre_m2,
            COL_T_CR: t.cr_propre if t.aire_propre_m2 > 0 else None,
            COL_T_MAT: libelle.get(t.materiau),
            COL_T_DN: t.dn_impose_mm,
        }
        for t in troncons
    ]


def troncons_depuis_lignes(
    lignes: list[dict], materiaux: list[Materiau], cr_defaut: float = 0.0
) -> tuple[list[Troncon], list[str]]:
    """Lignes du tableau -> (tronçons valides, erreurs). Pente saisie en %."""
    par_libelle = {m.libelle: m for m in materiaux}
    troncons: list[Troncon] = []
    erreurs: list[str] = []

    for i, l in enumerate(lignes, start=1):
        if all(_vide(v) for v in l.values()):
            continue
        nom = l.get(COL_T_NOM)
        nom = str(nom).strip() if not _vide(nom) else f"T{i}"
        amont, aval = l.get(COL_T_AMONT), l.get(COL_T_AVAL)
        if _vide(amont) or _vide(aval):
            erreurs.append(f"Ligne {i} ({nom}) : regards amont et aval à renseigner.")
            continue
        longueur, pente = l.get(COL_T_LONG), l.get(COL_T_PENTE)
        if _vide(longueur) or float(longueur) <= 0:
            erreurs.append(f"Ligne {i} ({nom}) : longueur à renseigner (> 0).")
            continue
        if _vide(pente) or float(pente) <= 0:
            erreurs.append(f"Ligne {i} ({nom}) : pente à renseigner (> 0, en %).")
            continue
        aire = 0.0 if _vide(l.get(COL_T_AIRE)) else float(l[COL_T_AIRE])
        cr = l.get(COL_T_CR)
        if _vide(cr):
            if aire > 0 and cr_defaut <= 0:
                erreurs.append(f"Ligne {i} ({nom}) : saisissez un Cr (aucune surface définie dans le projet).")
                continue
            cr_utilise = cr_defaut if aire > 0 else 0.0
        else:
            cr_utilise = float(cr)
        mat = par_libelle.get(l.get(COL_T_MAT)) if not _vide(l.get(COL_T_MAT)) else None
        code_mat = mat.code if mat else (materiaux[0].code if materiaux else "beton")
        dn = None if _vide(l.get(COL_T_DN)) else float(l[COL_T_DN])
        try:
            troncons.append(
                Troncon(
                    nom=nom,
                    regard_amont=str(amont).strip(),
                    regard_aval=str(aval).strip(),
                    longueur_m=float(longueur),
                    pente_m_m=float(pente) / 100.0,
                    aire_propre_m2=aire,
                    cr_propre=cr_utilise,
                    materiau=code_mat,
                    dn_impose_mm=dn,
                )
            )
        except ValueError as e:
            erreurs.append(f"Ligne {i} : {e}")
    return troncons, erreurs


def reporter_cotes(nouveaux: list[Troncon], anciens: list[Troncon]) -> list[Troncon]:
    """Reprend les cotes (TN, radier) des anciens tronçons de même nom.

    Le tableau de la page Réseau ne contient pas les cotes : sans ce report, elles seraient perdues
    à chaque recalcul.
    """
    par_nom = {t.nom: t for t in anciens}
    for t in nouveaux:
        a = par_nom.get(t.nom)
        if a is not None:
            t.cote_tn_amont_m = a.cote_tn_amont_m
            t.cote_tn_aval_m = a.cote_tn_aval_m
            t.cote_radier_amont_m = a.cote_radier_amont_m
    return nouveaux
