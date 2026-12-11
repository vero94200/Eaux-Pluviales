import math

import pytest

from src.hydrologie import CoeffMontana, TableMontana
from src.ouvrages import (
    debit_orifice_l_s,
    diametre_orifice_m,
    geometrie_bassin,
    volume_methode_des_pluies,
    volume_tronc_pyramide,
)

# Table FICTIVE à une seule plage, pour comparer à la solution analytique.
A, B = 5.0, 0.6
TABLE = TableMontana([CoeffMontana("P", 10, 6, 1440, A, B)])
SA = 10_000.0  # m² actifs


def analytique(q_l_s):
    """Max de V(t) = Sa a t^(1-b)/1000 - 60 q t/1000, au point où dV/dt = 0."""
    t_star = (SA * A * (1 - B) / (60 * q_l_s)) ** (1 / B)
    v = SA * A * t_star ** (1 - B) / 1000 - 60 * q_l_s * t_star / 1000
    return t_star, v


def test_volume_conforme_a_la_solution_analytique():
    res = volume_methode_des_pluies(SA, 10.0, TABLE, "P", 10, pas_min=0.1)
    t_star, v_star = analytique(10.0)
    assert res.duree_critique_min == pytest.approx(t_star, abs=0.5)
    assert res.volume_utile_m3 == pytest.approx(v_star, rel=1e-4)


def test_plus_de_debit_de_fuite_moins_de_volume():
    v1 = volume_methode_des_pluies(SA, 5.0, TABLE, "P", 10).volume_utile_m3
    v2 = volume_methode_des_pluies(SA, 20.0, TABLE, "P", 10).volume_utile_m3
    assert v1 > v2 > 0


def test_plus_de_surface_active_plus_de_volume():
    v1 = volume_methode_des_pluies(5_000, 10.0, TABLE, "P", 10).volume_utile_m3
    v2 = volume_methode_des_pluies(10_000, 10.0, TABLE, "P", 10).volume_utile_m3
    assert v2 > v1


def test_vidange():
    res = volume_methode_des_pluies(SA, 10.0, TABLE, "P", 10)
    assert res.vidange_h == pytest.approx(res.volume_utile_m3 * 1000 / 10 / 3600)


def test_debit_de_sortie_nul():
    res = volume_methode_des_pluies(SA, 0.0, TABLE, "P", 10)
    assert res.vidange_h is None
    assert res.duree_critique_min == pytest.approx(1440, abs=1)
    assert any("nul" in a for a in res.avertissements)


def test_aucun_stockage_si_debit_enorme():
    res = volume_methode_des_pluies(SA, 1e6, TABLE, "P", 10)
    assert res.volume_utile_m3 == 0
    assert res.avertissements


def test_entrees_invalides():
    with pytest.raises(ValueError):
        volume_methode_des_pluies(0, 10, TABLE, "P", 10)
    with pytest.raises(ValueError):
        volume_methode_des_pluies(SA, -1, TABLE, "P", 10)
    with pytest.raises(ValueError):
        volume_methode_des_pluies(SA, 10, TABLE, "INCONNU", 10)


def test_orifice_aller_retour():
    d = diametre_orifice_m(5.0, 1.2)
    assert debit_orifice_l_s(d, 1.2) == pytest.approx(5.0)
    assert 0.03 < d < 0.12  # ordre de grandeur plausible pour 5 l/s


def test_orifice_entrees_invalides():
    with pytest.raises(ValueError):
        diametre_orifice_m(0, 1.0)


def test_geometrie_restitue_le_volume():
    g = geometrie_bassin(500.0, 1.2, 3.0, 2.0)
    assert g.longueur_fond_m == pytest.approx(2 * g.largeur_fond_m)
    assert g.longueur_miroir_m == pytest.approx(g.longueur_fond_m + 2 * 3.0 * 1.2)
    v = volume_tronc_pyramide(g.surface_fond_m2, g.surface_miroir_m2, 1.2)
    assert v == pytest.approx(500.0, rel=1e-6)


def test_geometrie_talus_nuls_est_un_prisme():
    g = geometrie_bassin(100.0, 1.0, 0.0, 1.0)
    assert g.surface_fond_m2 == pytest.approx(100.0)
    assert g.largeur_fond_m == pytest.approx(10.0)


def test_geometrie_trop_profond():
    with pytest.raises(ValueError):
        geometrie_bassin(5.0, 3.0, 3.0, 1.0)
