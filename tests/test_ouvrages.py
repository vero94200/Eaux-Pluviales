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


# ---------------- Infiltration ----------------
from src.ouvrages import (
    avertissements_sol,
    debit_infiltration_l_s,
    epaisseur_structure_requise,
    longueur_tranchee_requise,
    verifier_ouvrage_infiltration,
)


def test_debit_infiltration():
    # 36 mm/h = 1e-5 m/s ; sur 100 m² -> 1e-3 m³/s = 1 l/s
    assert debit_infiltration_l_s(36, 100) == pytest.approx(1.0)
    assert debit_infiltration_l_s(36, 100, coeff_securite=2) == pytest.approx(0.5)
    with pytest.raises(ValueError):
        debit_infiltration_l_s(36, 100, coeff_securite=0.5)


def test_verification_coherente_avec_methode_des_pluies():
    r = verifier_ouvrage_infiltration(SA, 100.0, 50.0, 36, 2.0, 1.0, TABLE, "P", 10)
    q_total = debit_infiltration_l_s(36, 50.0, 2.0) + 1.0
    ref = volume_methode_des_pluies(SA, q_total, TABLE, "P", 10)
    assert r.volume_necessaire_m3 == pytest.approx(ref.volume_utile_m3)
    assert r.q_infiltration_l_s == pytest.approx(debit_infiltration_l_s(36, 50.0, 2.0))
    assert r.conforme == (100.0 >= ref.volume_utile_m3)


def test_longueur_requise_egalise_volumes():
    longueur = longueur_tranchee_requise(SA, 1.0, 1.0, 0.3, 36.0, 2.0, 0.0, TABLE, "P", 10)
    assert longueur > 0
    r = verifier_ouvrage_infiltration(
        SA, 0.3 * 1.0 * 1.0 * longueur, 1.0 * longueur, 36.0, 2.0, 0.0, TABLE, "P", 10
    )
    assert r.volume_utile_m3 == pytest.approx(r.volume_necessaire_m3, rel=1e-4)
    assert r.conforme or r.taux_utilisation < 1 + 1e-4


def _long(sa=SA, k=36.0, q_fuite=0.0, largeur=1.0, hauteur=1.0, n=0.3, cs=2.0):
    return longueur_tranchee_requise(sa, largeur, hauteur, n, k, cs, q_fuite, TABLE, "P", 10)


def test_longueur_decroit_avec_k_et_croit_avec_surface():
    assert _long(k=100.0) < _long(k=20.0)
    assert _long(sa=20_000) > _long(sa=10_000)
    assert _long(q_fuite=5.0) < _long(q_fuite=0.0)


def test_longueur_sans_sortie_est_volume_sur_section():
    # K = 0 et pas de fuite : V = volume sur la plus longue durée ; L = V / (n l h)
    v = volume_methode_des_pluies(SA, 0.0, TABLE, "P", 10).volume_utile_m3
    assert _long(k=0.0) == pytest.approx(v / (0.3 * 1.0 * 1.0), rel=1e-6)


def test_aucune_tranchee_si_fuite_enorme():
    assert _long(q_fuite=1e6) == 0.0


def test_epaisseur_structure():
    e = epaisseur_structure_requise(500.0, 0.0, 1.0, 0.3, 36.0, 2.0, 0.0, TABLE, "P", 10)
    q = debit_infiltration_l_s(36, 500.0, 2.0)
    v = volume_methode_des_pluies(500.0, q, TABLE, "P", 10).volume_utile_m3
    assert e == pytest.approx(v / (500.0 * 0.3))
    # un apport extérieur augmente l'épaisseur requise
    e2 = epaisseur_structure_requise(500.0, 1000.0, 1.0, 0.3, 36.0, 2.0, 0.0, TABLE, "P", 10)
    assert e2 > e


def test_validations_infiltration():
    with pytest.raises(ValueError):
        _long(n=0.0)
    with pytest.raises(ValueError):
        _long(sa=0.0)
    with pytest.raises(ValueError):
        epaisseur_structure_requise(0, 0, 1.0, 0.3, 36, 2, 0, TABLE, "P", 10)


def test_avertissements_sol():
    assert avertissements_sol(1.0)  # trop peu perméable
    assert not avertissements_sol(36.0, 2.0)
    assert any("nappe" in a for a in avertissements_sol(36.0, 0.5))
    assert avertissements_sol(100_000.0)
