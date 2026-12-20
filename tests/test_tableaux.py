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


def test_lignes_sans_aire_ignorees_si_demande():
    ligne = {COL_NOM: "Toiture", COL_TYPE: LIB_TOITURE, COL_AIRE: None, COL_CR: None}
    surf, err = surfaces_depuis_lignes([ligne], TYPES, ignorer_sans_aire=True)
    assert surf == [] and err == []
    _, err = surfaces_depuis_lignes([ligne], TYPES)
    assert len(err) == 1  # sans l'option, l'aire manquante reste une erreur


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


# ---------------- Tronçons ----------------
from src.modeles import Troncon, charger_materiaux
from src.tableaux import (
    COL_T_AIRE, COL_T_AMONT, COL_T_AVAL, COL_T_CR, COL_T_DN, COL_T_LONG, COL_T_MAT, COL_T_NOM, COL_T_PENTE,
    lignes_depuis_troncons, troncons_depuis_lignes,
)

MATS = charger_materiaux()


def _ligne(**kw):
    base = {
        COL_T_NOM: "T1", COL_T_AMONT: "R1", COL_T_AVAL: "R2", COL_T_LONG: 50.0, COL_T_PENTE: 1.0,
        COL_T_AIRE: 1000.0, COL_T_CR: None, COL_T_MAT: None, COL_T_DN: None,
    }
    base.update(kw)
    return base


def test_troncon_pente_en_pourcent_et_defauts():
    ts, err = troncons_depuis_lignes([_ligne()], MATS, cr_defaut=0.62)
    assert not err
    t = ts[0]
    assert t.pente_m_m == pytest.approx(0.01)
    assert t.cr_propre == pytest.approx(0.62)
    assert t.materiau == MATS[0].code
    assert t.dn_impose_mm is None


def test_troncon_sans_cr_ni_defaut_est_une_erreur():
    _, err = troncons_depuis_lignes([_ligne()], MATS, cr_defaut=0.0)
    assert len(err) == 1


def test_troncon_sans_aire_n_a_pas_besoin_de_cr():
    ts, err = troncons_depuis_lignes([_ligne(**{COL_T_AIRE: None})], MATS, cr_defaut=0.0)
    assert not err and ts[0].aire_propre_m2 == 0 and ts[0].cr_propre == 0


def test_troncon_erreurs_de_saisie():
    _, err = troncons_depuis_lignes(
        [
            _ligne(**{COL_T_AMONT: None}),
            _ligne(**{COL_T_LONG: 0}),
            _ligne(**{COL_T_PENTE: None}),
            _ligne(**{COL_T_CR: 1.5}),
        ],
        MATS,
        cr_defaut=0.5,
    )
    assert len(err) == 4


def test_troncon_aller_retour():
    ts = [Troncon("T1", "R1", "R2", 60, 0.005, 2000, 0.8, MATS[2].code, 400)]
    lignes = lignes_depuis_troncons(ts, MATS)
    assert lignes[0][COL_T_PENTE] == pytest.approx(0.5)
    retour, err = troncons_depuis_lignes(lignes, MATS, cr_defaut=0.5)
    assert not err
    assert retour[0].pente_m_m == pytest.approx(0.005)
    assert retour[0].materiau == MATS[2].code and retour[0].dn_impose_mm == 400
