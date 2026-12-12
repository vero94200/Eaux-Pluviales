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
    assert "Nantes-Bouguenais" in table.postes()
    assert not table.poste_fictif("Nantes-Bouguenais")


def test_coefficients_nantes_csv():
    """Les coefficients réels de Nantes (tableaux 2 et 3 de la fiche Montana) sont chargés."""
    table = TableMontana.depuis_csv()
    c = table.coefficients("Nantes-Bouguenais", 10, 30)
    assert (c.a, c.b) == (5.053, 0.617)
    # à la limite des deux plages : 360 min relève du tableau 2 (6 mn - 6 h)
    c = table.coefficients("Nantes-Bouguenais", 100, 360)
    assert (c.a, c.b) == (9.658, 0.605)
    c = table.coefficients("Nantes-Bouguenais", 100, 360.1)
    assert (c.a, c.b) == (44.148, 0.901)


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
    table = TableMontana([CoeffMontana("EXEMPLE_FICTIF", 10, 6, 60, 5.0, 0.6)])
    assert table.poste_fictif("EXEMPLE_FICTIF")
    reel = TableMontana([CoeffMontana("Nantes", 10, 6, 60, 5.0, 0.6, source="Météo-France")])
    assert not reel.poste_fictif("Nantes")


# ---------------- Conventions et lecture du CSV Montana ----------------
from src.hydrologie import convertir_a_montana


@pytest.mark.parametrize(
    "convention, a_saisi, intensite_ref_mm_h",
    [
        ("hauteur_mm_min", 5.0, lambda a, b, t: 60 * a * t ** (-b)),
        ("intensite_mm_min_min", 5.0, lambda a, b, t: 60 * a * t ** (-b)),
        ("intensite_mm_h_min", 300.0, lambda a, b, t: a * t ** (-b)),
        ("hauteur_mm_h", 5.0, lambda a, b, t: (a * (t / 60) ** (1 - b)) / (t / 60)),
    ],
)
def test_conventions_donnent_la_meme_intensite(convention, a_saisi, intensite_ref_mm_h):
    b, t = 0.6, 10.0
    a_std = convertir_a_montana(a_saisi, b, convention)
    assert intensite_mm_h(a_std, b, t) == pytest.approx(intensite_ref_mm_h(a_saisi, b, t))


def test_convention_inconnue():
    with pytest.raises(ValueError):
        convertir_a_montana(5.0, 0.6, "n_importe_quoi")


def _csv(tmp_path, lignes):
    f = tmp_path / "montana.csv"
    f.write_text(
        "poste,periode_retour_ans,duree_min_min,duree_max_min,a,b,convention,periode_reference,source\n"
        + "\n".join(lignes) + "\n",
        encoding="utf-8",
    )
    return f


def test_csv_ignore_les_lignes_vides_et_convertit(tmp_path):
    f = _csv(tmp_path, [
        "Vide,10,6,1440,,,hauteur_mm_min,,",
        "Poste A,10,6,1440,9.634,0.757,hauteur_mm_min,2005-2021,Météo-France",
        "Poste B,10,6,1440,726,0.815,intensite_mm_h_min,,Annexe",
    ])
    table = TableMontana.depuis_csv(f)
    assert table.postes() == ["Poste A", "Poste B"]
    assert table.coefficients("Poste B", 10, 30).a == pytest.approx(726 / 60)
    assert not table.poste_fictif("Poste A")


def test_csv_detecte_une_convention_probablement_fausse(tmp_path):
    f = _csv(tmp_path, ["Poste B,10,6,1440,726,0.815,hauteur_mm_min,,"])
    with pytest.raises(ValueError, match="intensite_mm_h_min"):
        TableMontana.depuis_csv(f)


def test_csv_valeurs_invalides(tmp_path):
    with pytest.raises(ValueError, match="b doit"):
        TableMontana.depuis_csv(_csv(tmp_path, ["P,10,6,1440,9.6,1.2,hauteur_mm_min,,"]))
    with pytest.raises(ValueError, match="a doit"):
        TableMontana.depuis_csv(_csv(tmp_path, ["P,10,6,1440,-1,0.7,hauteur_mm_min,,"]))


def test_modele_fourni_se_charge_sans_poste():
    from src.modeles import DATA_DIR
    assert TableMontana.depuis_csv(DATA_DIR / "montana_modele.csv").postes() == []


def test_virgule_decimale_acceptee(tmp_path):
    table = TableMontana.depuis_csv(_csv(tmp_path, ["P,10,6,1440,\"9,634\",\"0,757\",hauteur_mm_min,,"]))
    assert table.coefficients("P", 10, 30).a == pytest.approx(9.634)
