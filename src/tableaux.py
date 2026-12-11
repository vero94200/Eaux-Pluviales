"""Conversion entre le tableau de saisie des surfaces et les objets Surface.

Aucune dépendance à Streamlit ni à pandas : on travaille sur des listes de dictionnaires.
"""
from __future__ import annotations

import math

from .modeles import Surface, TypeSurface

COL_NOM = "Nom"
COL_TYPE = "Type"
COL_AIRE = "Aire (m²)"
COL_CR = "Cr (vide = Cr du type)"
COLONNES = [COL_NOM, COL_TYPE, COL_AIRE, COL_CR]


def _vide(x) -> bool:
    return x is None or x == "" or (isinstance(x, float) and math.isnan(x))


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
