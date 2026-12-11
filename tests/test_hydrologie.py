import math

import pytest

from src.hydrologie import (
    CoeffMontana,
    TableMontana,
    coefficient_allongement,
    coefficients_caquot,
    debit_caquot,
    debit_rationnel_l_s,
    debit_rationnel_m3_s,
    hauteur_pluie_mm,
    intensite_mm_h,
    tc_kirpich_min,
    tc_passini_min,
    tc_ventura_min,
    temps_parcours_min,
)

# Coefficients FICTIFS, uniquement pour tester les formules.
A, B = 5.0, 0.6


# ---------------- Montana ----------------
def test_intensite_coherente_avec_hauteur():
    t = 15.0
    assert intensite_mm_h(A, B, t) == pytest.approx(hauteur_pluie_mm(A, B, t) / t * 60)


def test_intensite_valeur_connue():
    # i = 60 * 5 * 10^-0,6 = 75,36 mm/h
    assert intensite_mm_h(A, B, 10) == pytest.approx(60 * 5 * 10**-0.6)


def test_intensite_decroit_avec_duree():
    assert intensite_mm_h(A, B, 10) > intensite_mm_h(A, B, 60)


def test_duree_invalide():
    with pytest.raises(ValueError):
        intensite_mm_h(A, B, 0)


def test_table_selection_plage():
    table = TableMontana(
        [
            CoeffMontana("P", 10, 6, 60, 5.0, 0.6),
            CoeffMontana("P", 10, 60, 1440, 12.0, 0.75),
        ]
    )
    assert table.coefficients("P", 10, 30).a == 5.0
    assert table.coefficients("P", 10, 120).a == 12.0
    # hors plage -> plage la plus proche
    assert table.coefficients("P", 10, 3).a == 5.0
    assert table.postes() == ["P"]
    assert table.periodes("P") == [10]


def test_table_poste_inconnu():
    table = TableMontana([CoeffMontana("P", 10, 6, 60, 5.0, 0.6)])
    with pytest.raises(ValueError):
        table.coefficients("AUTRE", 10, 30)
    with pytest.raises(ValueError):
        table.coefficients("P", 100, 30)


def test_chargement_csv():
    table = TableMontana.depuis_csv()
    assert "EXEMPLE_FICTIF" in table.postes()


# ---------------- Rationnelle ----------------
def test_rationnel_1ha_100mm_h():
    # 1 ha à Cr = 1 sous 100 mm/h = 0,2778 m³/s
    assert debit_rationnel_m3_s(10_000, 100) == pytest.approx(1 / 3.6, rel=1e-9)
    assert debit_rationnel_l_s(10_000, 100) == pytest.approx(277.78, abs=0.01)


# ---------------- Temps de concentration ----------------
def test_tc_positifs_et_croissants_avec_longueur():
    assert tc_kirpich_min(500, 0.01) > 0
    assert tc_kirpich_min(1000, 0.01) > tc_kirpich_min(500, 0.01)
    assert tc_passini_min(10, 800, 0.01) > 0
    assert tc_ventura_min(10, 0.01) > 0


def test_tc_diminue_avec_pente():
    assert tc_kirpich_min(500, 0.02) < tc_kirpich_min(500, 0.005)
    assert tc_ventura_min(10, 0.02) < tc_ventura_min(10, 0.005)


def test_tc_kirpich_valeur():
    # 0,0195 * 1000^0,77 * 0,01^-0,385
    attendu = 0.0195 * 1000**0.77 * 0.01**-0.385
    assert tc_kirpich_min(1000, 0.01) == pytest.approx(attendu)


def test_temps_parcours():
    assert temps_parcours_min(300, 1.0) == pytest.approx(5.0)


# ---------------- Caquot ----------------
def test_coefficients_caquot():
    c = coefficients_caquot(A, B)
    b_c = -B
    assert c.k == pytest.approx(0.5**b_c * A / 6.6)
    assert c.u == pytest.approx(1 + 0.287 * b_c)
    assert c.v == pytest.approx(-0.41 * b_c)
    assert c.w == pytest.approx(0.95 + 0.507 * b_c)


def test_caquot_croissance_monotone():
    base = debit_caquot(A, B, 0.01, 0.7, 5).q_m3_s
    assert debit_caquot(A, B, 0.01, 0.7, 10).q_m3_s > base  # plus d'aire
    assert debit_caquot(A, B, 0.01, 0.9, 5).q_m3_s > base  # plus de ruissellement
    assert debit_caquot(A, B, 0.02, 0.7, 5).q_m3_s > base  # plus de pente


def test_caquot_allongement_neutre_pour_bassin_compact():
    # Bassin de forme "normale" (M = 2) : m = 1
    aire_ha = 4.0
    longueur = 2 * math.sqrt(aire_ha * 10_000)
    assert coefficient_allongement(longueur, aire_ha, B) == pytest.approx(1.0)


def test_caquot_bassin_allonge_reduit_le_debit():
    aire_ha = 4.0
    longueur = 4 * math.sqrt(aire_ha * 10_000)  # M = 4 > 2
    res = debit_caquot(A, B, 0.01, 0.7, aire_ha, longueur_m=longueur)
    assert res.coefficient_allongement < 1.0
    assert res.q_m3_s < res.q_non_corrige_m3_s


def test_caquot_avertissements_domaine():
    res = debit_caquot(A, B, 0.10, 0.1, 300)
    assert len(res.avertissements) == 3


def test_caquot_ordre_de_grandeur_proche_rationnel():
    # Sur un petit bassin, Caquot et rationnelle doivent rester du même ordre.
    q_caq = debit_caquot(A, B, 0.01, 0.8, 2.0, longueur_m=200).q_m3_s
    q_rat = debit_rationnel_m3_s(0.8 * 20_000, intensite_mm_h(A, B, 10))
    assert 0.2 < q_caq / q_rat < 5


def test_caquot_entrees_invalides():
    with pytest.raises(ValueError):
        debit_caquot(A, B, 0.0, 0.7, 5)
    with pytest.raises(ValueError):
        debit_caquot(A, B, 0.01, 0.0, 5)
    with pytest.raises(ValueError):
        debit_caquot(A, B, 0.01, 0.7, 0)


def test_poste_fictif():
    table = TableMontana.depuis_csv()
    assert table.poste_fictif("EXEMPLE_FICTIF")
    reel = TableMontana([CoeffMontana("Nantes", 10, 6, 60, 5.0, 0.6, source="Météo-France")])
    assert not reel.poste_fictif("Nantes")
