import math

import pytest

from src.hydrologie import CoeffMontana, TableMontana, debit_caquot
from src.modeles import Materiau, Troncon
from src.reseau import (
    BassinEq,
    ErreurReseau,
    ParametresReseau,
    analyser_topologie,
    assemblage_parallele,
    assemblage_serie,
    calculer_reseau,
    capacite_pleine_section_m3_s,
    diametre_theorique_m,
    ecoulement_partiel,
    vitesse_pleine_section_m_s,
)

# Données FICTIVES : uniquement pour tester la mécanique de calcul.
A, B = 5.0, 0.6
TABLE = TableMontana([CoeffMontana("P", 10, 6, 1440, A, B)])
MATERIAUX = [Materiau("beton", "Béton", 70.0)]
PARAMS = ParametresReseau(poste="P", periode_retour_ans=10)


def tr(nom, am, av, L=100.0, I=0.01, aire=10_000.0, cr=0.8, **kw):
    return Troncon(nom, am, av, L, I, aire, cr, **kw)


# ---------------- Assemblages ----------------
def test_serie_meme_pente():
    eq = assemblage_serie([BassinEq(10_000, 0.8, 0.01, 100), BassinEq(0, 0.0, 0.01, 50)])
    assert eq.aire_m2 == pytest.approx(10_000)
    assert eq.cr == pytest.approx(0.8)
    assert eq.longueur_m == pytest.approx(150)
    assert eq.pente_m_m == pytest.approx(0.01)


def test_serie_pentes_differentes_formule():
    b1, b2 = BassinEq(5_000, 0.9, 0.04, 100), BassinEq(5_000, 0.5, 0.01, 300)
    eq = assemblage_serie([b1, b2])
    attendu = (400 / (100 / math.sqrt(0.04) + 300 / math.sqrt(0.01))) ** 2
    assert eq.pente_m_m == pytest.approx(attendu)
    assert eq.cr == pytest.approx(0.7)
    # la pente équivalente reste comprise entre les pentes extrêmes
    assert 0.01 < eq.pente_m_m < 0.04


def test_parallele_branches_identiques():
    b = BassinEq(10_000, 0.8, 0.01, 100, qp_m3_s=0.05)
    eq = assemblage_parallele([b, b])
    assert eq.aire_m2 == pytest.approx(20_000)
    assert eq.pente_m_m == pytest.approx(0.01)
    assert eq.longueur_m == pytest.approx(100)


def test_parallele_pente_ponderee_par_debit_et_plus_long():
    b1 = BassinEq(10_000, 0.8, 0.02, 100, qp_m3_s=0.30)
    b2 = BassinEq(10_000, 0.8, 0.005, 400, qp_m3_s=0.10)
    eq = assemblage_parallele([b1, b2])
    assert eq.pente_m_m == pytest.approx((0.02 * 0.30 + 0.005 * 0.10) / 0.40)
    assert eq.longueur_m == pytest.approx(400)  # b2 : L/√I plus grand


# ---------------- Hydraulique ----------------
def test_capacite_et_diametre_reciproques():
    d = diametre_theorique_m(0.5, 70, 0.01)
    assert capacite_pleine_section_m3_s(d, 70, 0.01) == pytest.approx(0.5)


def test_capacite_ordre_de_grandeur():
    # DN1000, Ks 70, 1 % : de l'ordre de 2 m³/s
    assert 2.0 < capacite_pleine_section_m3_s(1.0, 70, 0.01) < 2.4


def test_vitesse_pleine_section():
    d = 0.4
    q = capacite_pleine_section_m3_s(d, 70, 0.005)
    assert vitesse_pleine_section_m_s(d, 70, 0.005) == pytest.approx(q / (math.pi * d**2 / 4))


def test_demi_debit_demi_hauteur():
    d, ks, i = 0.5, 70, 0.01
    q_ps = capacite_pleine_section_m3_s(d, ks, i)
    h, v = ecoulement_partiel(q_ps / 2, d, ks, i)
    assert h == pytest.approx(0.5, abs=1e-6)
    assert v == pytest.approx(vitesse_pleine_section_m_s(d, ks, i), rel=1e-6)


def test_mise_en_charge():
    d, ks, i = 0.5, 70, 0.01
    assert ecoulement_partiel(1.2 * capacite_pleine_section_m3_s(d, ks, i), d, ks, i) is None


def test_debit_nul():
    assert ecoulement_partiel(0.0, 0.5, 70, 0.01) == (0.0, 0.0)


# ---------------- Topologie ----------------
def test_ordre_amont_aval():
    ts = [tr("T2", "R2", "R3"), tr("T1", "R1", "R2")]
    ordre, ups = analyser_topologie(ts)
    assert ordre == [1, 0]
    assert ups[0] == [1]


def test_erreurs_topologie():
    with pytest.raises(ErreurReseau):  # noms en double
        analyser_topologie([tr("T", "R1", "R2"), tr("T", "R2", "R3")])
    with pytest.raises(ErreurReseau):  # boucle
        analyser_topologie([tr("T1", "R1", "R2"), tr("T2", "R2", "R1")])
    with pytest.raises(ErreurReseau):  # divergence
        analyser_topologie([tr("T1", "R1", "R2"), tr("T2", "R1", "R3")])
    with pytest.raises(ErreurReseau):  # amont = aval
        analyser_topologie([tr("T1", "R1", "R1")])


# ---------------- Réseau complet ----------------
def test_un_troncon_egal_a_caquot_direct():
    res = calculer_reseau([tr("T1", "R1", "R2", L=120, I=0.01, aire=20_000, cr=0.8)], MATERIAUX, TABLE, PARAMS)
    r = res.troncons[0]
    attendu = debit_caquot(A, B, 0.01, 0.8, 2.0, longueur_m=120).q_m3_s
    assert r.qp_m3_s == pytest.approx(attendu)
    assert r.aire_cumulee_ha == pytest.approx(2.0)


def test_chaine_en_serie_meme_pente():
    ts = [tr("T1", "R1", "R2", L=100, I=0.01, aire=20_000, cr=0.8), tr("T2", "R2", "R3", L=80, I=0.01, aire=0)]
    res = calculer_reseau(ts, MATERIAUX, TABLE, PARAMS)
    q1 = debit_caquot(A, B, 0.01, 0.8, 2.0, longueur_m=100).q_m3_s
    q2 = debit_caquot(A, B, 0.01, 0.8, 2.0, longueur_m=180).q_m3_s
    assert res.troncons[0].qp_m3_s == pytest.approx(q1)
    assert res.troncons[1].qp_m3_s == pytest.approx(max(q1, q2))  # plancher = débit amont
    assert res.exutoires == ["T2"]


def test_debit_aval_jamais_inferieur_a_l_amont():
    # Caquot seul donne ici un débit plus faible à l'aval (cheminement allongé, pente plus forte)
    ts = [
        tr("T1", "R1", "R2", L=100, I=0.002, aire=20_000, cr=0.9),
        tr("T2", "R2", "R3", L=100, I=0.04, aire=0),
    ]
    r = {x.nom: x for x in calculer_reseau(ts, MATERIAUX, TABLE, PARAMS).troncons}
    assert r["T2"].qp_m3_s == pytest.approx(r["T1"].qp_m3_s)
    assert any("relevé au débit" in a for a in r["T2"].avertissements)


def test_confluence_aires_additives_et_debit_croissant():
    ts = [
        tr("T1", "R1", "R3", aire=10_000),
        tr("T2", "R2", "R3", aire=15_000),
        tr("T3", "R3", "R4", L=60, aire=0),
    ]
    res = {r.nom: r for r in calculer_reseau(ts, MATERIAUX, TABLE, PARAMS).troncons}
    assert res["T3"].aire_cumulee_ha == pytest.approx(2.5)
    assert res["T3"].qp_m3_s > max(res["T1"].qp_m3_s, res["T2"].qp_m3_s)


def test_resultats_dans_l_ordre_de_saisie():
    ts = [tr("T2", "R2", "R3", aire=0), tr("T1", "R1", "R2")]
    res = calculer_reseau(ts, MATERIAUX, TABLE, PARAMS)
    assert [r.nom for r in res.troncons] == ["T2", "T1"]


def test_diametre_commercial_suffisant_et_minimum_respecte():
    res = calculer_reseau([tr("T1", "R1", "R2", aire=5_000)], MATERIAUX, TABLE, PARAMS)
    r = res.troncons[0]
    assert r.dn_mm >= PARAMS.diametre_min_mm
    assert r.dn_mm >= r.diametre_calcule_mm
    assert r.q_pleine_section_m3_s >= r.qp_m3_s
    assert r.taux_remplissage <= 1.0


def test_diametre_ne_diminue_pas_vers_l_aval():
    # Amont : faible pente (gros diamètre) ; aval : très forte pente (petit diamètre calculé).
    ts = [
        tr("T1", "R1", "R2", L=100, I=0.002, aire=20_000, cr=0.9),
        tr("T2", "R2", "R3", L=100, I=0.04, aire=0),
    ]
    res = {r.nom: r for r in calculer_reseau(ts, MATERIAUX, TABLE, PARAMS).troncons}
    assert res["T2"].dn_mm >= res["T1"].dn_mm
    assert any("diminuer" in a for a in res["T2"].avertissements)


def test_dn_impose_insuffisant_signale():
    res = calculer_reseau(
        [tr("T1", "R1", "R2", I=0.002, aire=200_000, cr=0.9, dn_impose_mm=300)], MATERIAUX, TABLE, PARAMS
    )
    assert any("insuffisante" in a or "Mise en charge" in a for a in res.troncons[0].avertissements)
    assert res.troncons[0].statut == "À vérifier"


def test_vitesse_trop_faible_signalee():
    res = calculer_reseau([tr("T1", "R1", "R2", I=0.0005, aire=1_000)], MATERIAUX, TABLE, PARAMS)
    assert any("autocurage" in a for a in res.troncons[0].avertissements)


def test_troncon_sans_surface_dn_minimum():
    res = calculer_reseau([tr("T1", "R1", "R2", aire=0)], MATERIAUX, TABLE, PARAMS)
    r = res.troncons[0]
    assert PARAMS.diametre_min_mm == 160.0
    assert r.qp_m3_s == 0 and r.dn_mm == 160.0


def test_materiau_inconnu():
    with pytest.raises(ErreurReseau):
        calculer_reseau([tr("T1", "R1", "R2", materiau="inconnu")], MATERIAUX, TABLE, PARAMS)


def test_reseau_vide():
    with pytest.raises(ErreurReseau):
        calculer_reseau([], MATERIAUX, TABLE, PARAMS)


def test_avertissement_bassin_ramasse():
    # 2 ha pour 50 m de cheminement : M = 50/141 < 1
    res = calculer_reseau([tr("T1", "R1", "R2", L=50, aire=20_000)], MATERIAUX, TABLE, PARAMS)
    assert any("très ramassé" in a for a in res.troncons[0].avertissements)
    # 2 ha pour 300 m : M > 2, pas d'avertissement de forme
    res = calculer_reseau([tr("T1", "R1", "R2", L=300, aire=20_000)], MATERIAUX, TABLE, PARAMS)
    assert not any("très ramassé" in a for a in res.troncons[0].avertissements)


# ---------------- Méthode rationnelle ----------------
from src.hydrologie import debit_rationnel_m3_s, intensite_mm_h
from src.reseau import calculer_reseau_rationnelle


def test_rationnelle_un_troncon_formule():
    ts = [tr("T1", "R1", "R2", aire=10_000, cr=0.8)]
    r = calculer_reseau_rationnelle(ts, MATERIAUX, TABLE, PARAMS, t_entree_min=6.0)[0]
    i = intensite_mm_h(A, B, 6.0)
    assert r.tc_min == pytest.approx(6.0)
    assert r.intensite_mm_h == pytest.approx(i)
    assert r.qp_m3_s == pytest.approx(debit_rationnel_m3_s(8_000, i))
    assert r.aire_cumulee_ha == pytest.approx(1.0)
    assert r.q_pleine_section_m3_s >= r.qp_m3_s


def test_rationnelle_temps_de_concentration_cumule():
    ts = [tr("T1", "R1", "R2", L=300, I=0.005), tr("T2", "R2", "R3", L=200, I=0.005, aire=5_000)]
    r = {x.nom: x for x in calculer_reseau_rationnelle(ts, MATERIAUX, TABLE, PARAMS, t_entree_min=5.0)}
    assert r["T1"].tc_min == pytest.approx(5.0)
    assert r["T2"].tc_min == pytest.approx(5.0 + r["T1"].temps_parcours_min)
    assert r["T2"].intensite_mm_h < r["T1"].intensite_mm_h
    assert r["T2"].aire_cumulee_ha == pytest.approx(1.5)


def test_rationnelle_confluence_prend_le_cheminement_le_plus_long():
    ts = [
        tr("T1", "R1", "R3", L=500, I=0.004),  # long et lent
        tr("T2", "R2", "R3", L=50, I=0.02),
        tr("T3", "R3", "R4", L=100, I=0.01, aire=0),
    ]
    r = {x.nom: x for x in calculer_reseau_rationnelle(ts, MATERIAUX, TABLE, PARAMS)}
    assert r["T3"].tc_min == pytest.approx(max(5.0 + r["T1"].temps_parcours_min, 5.0 + r["T2"].temps_parcours_min))
    assert r["T3"].tc_min == pytest.approx(5.0 + r["T1"].temps_parcours_min)
    assert r["T3"].surface_active_m2 == pytest.approx(2 * 8_000)


def test_rationnelle_debit_non_decroissant_et_dn_non_decroissant():
    ts = [
        tr("T1", "R1", "R2", L=100, I=0.002, aire=20_000, cr=0.9),
        tr("T2", "R2", "R3", L=100, I=0.04, aire=0),
    ]
    r = {x.nom: x for x in calculer_reseau_rationnelle(ts, MATERIAUX, TABLE, PARAMS)}
    assert r["T2"].qp_m3_s >= r["T1"].qp_m3_s - 1e-12
    assert r["T2"].dn_mm >= r["T1"].dn_mm


def test_rationnelle_meme_ordre_de_grandeur_que_caquot():
    ts = [tr("T1", "R1", "R3", L=200, aire=12_000, cr=0.85), tr("T2", "R2", "R3", L=180, aire=9_000),
          tr("T3", "R3", "R4", L=120, aire=4_000, cr=0.6)]
    caq = {x.nom: x.qp_m3_s for x in calculer_reseau(ts, MATERIAUX, TABLE, PARAMS).troncons}
    rat = {x.nom: x.qp_m3_s for x in calculer_reseau_rationnelle(ts, MATERIAUX, TABLE, PARAMS)}
    for nom in caq:
        assert 0.2 < rat[nom] / caq[nom] < 5


def test_rationnelle_erreurs():
    with pytest.raises(ErreurReseau):
        calculer_reseau_rationnelle([], MATERIAUX, TABLE, PARAMS)
    with pytest.raises(ErreurReseau):
        calculer_reseau_rationnelle([tr("T1", "R1", "R2")], MATERIAUX, TABLE, PARAMS, t_entree_min=0)
    with pytest.raises(ErreurReseau):
        calculer_reseau_rationnelle([tr("T1", "R1", "R2", materiau="x")], MATERIAUX, TABLE, PARAMS)
