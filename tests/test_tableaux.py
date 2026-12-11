import math

import pytest

from src.modeles import Projet, Surface, charger_types_surface
from src.tableaux import (
    COL_AIRE, COL_CR, COL_NOM, COL_TYPE,
    lignes_depuis_surfaces, surfaces_depuis_lignes,
)

TYPES = charger_types_surface()
LIB_TOITURE = next(t for t in TYPES if t.code == "toiture").libelle


def test_cr_du_type_repris_si_vide():
    surf, err = surfaces_depuis_lignes(
        [{COL_NOM: "Bat A", COL_TYPE: LIB_TOITURE, COL_AIRE: 500.0, COL_CR: None}], TYPES
    )
    assert not err
    assert surf[0].cr == pytest.approx(0.95)
    assert surf[0].type_code == "toiture"


def test_cr_saisi_prioritaire_et_nan_accepte():
    surf, err = surfaces_depuis_lignes(
        [
            {COL_NOM: "a", COL_TYPE: LIB_TOITURE, COL_AIRE: 100.0, COL_CR: 0.7},
            {COL_NOM: "b", COL_TYPE: LIB_TOITURE, COL_AIRE: 100.0, COL_CR: math.nan},
        ],
        TYPES,
    )
    assert not err
    assert surf[0].cr == pytest.approx(0.7)
    assert surf[1].cr == pytest.approx(0.95)


def test_lignes_vides_ignorees():
    surf, err = surfaces_depuis_lignes(
        [{COL_NOM: None, COL_TYPE: None, COL_AIRE: math.nan, COL_CR: None}], TYPES
    )
    assert surf == [] and err == []


def test_erreurs_signalees():
    _, err = surfaces_depuis_lignes(
        [
            {COL_NOM: "x", COL_TYPE: LIB_TOITURE, COL_AIRE: None, COL_CR: None},  # aire manquante
            {COL_NOM: "y", COL_TYPE: None, COL_AIRE: 100.0, COL_CR: None},  # ni type ni Cr
            {COL_NOM: "z", COL_TYPE: None, COL_AIRE: 100.0, COL_CR: 1.5},  # Cr invalide
        ],
        TYPES,
    )
    assert len(err) == 3


def test_aller_retour_surfaces():
    surfaces = [Surface("Toit", 400, 0.95, "toiture"), Surface("Sur mesure", 250, 0.77, "")]
    lignes = lignes_depuis_surfaces(surfaces, TYPES)
    assert lignes[0][COL_CR] is None  # Cr identique à celui du type
    assert lignes[1][COL_CR] == pytest.approx(0.77)
    retour, err = surfaces_depuis_lignes(lignes, TYPES)
    assert not err
    assert [(s.nom, s.aire_m2, round(s.cr, 6)) for s in retour] == [
        ("Toit", 400, 0.95),
        ("Sur mesure", 250, 0.77),
    ]


def test_projet_aller_retour_dict():
    p = Projet("Chantier X", "EXEMPLE_FICTIF", 10, 3.0, [Surface("Toit", 400, 0.95, "toiture")])
    p2 = Projet.depuis_dict(p.vers_dict())
    assert p2.nom == "Chantier X"
    assert p2.surfaces[0].type_code == "toiture"
    assert p2.surface_active_m2 == pytest.approx(p.surface_active_m2)
