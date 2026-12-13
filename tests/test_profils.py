import pytest

from src.modeles import Troncon
from src.profils import (
    ErreurProfil,
    ParametresProfil,
    calculer_profils,
    chemin_le_plus_long,
    chemins_vers_exutoire,
    profil_en_long_png,
    troncons_sans_cotes,
)

PARAMS = ParametresProfil()


def tr(nom, am, av, L=100.0, I=0.01, tn_a=50.0, tn_v=49.0, radier=None, **kw):
    return Troncon(nom, am, av, L, I, 1000.0, 0.8, cote_tn_amont_m=tn_a, cote_tn_aval_m=tn_v,
                   cote_radier_amont_m=radier, **kw)


def par_nom(res):
    return {r.nom: r for r in res}


def test_troncon_de_tete_calage_sur_couverture_minimale():
    r = calculer_profils([tr("T1", "R1", "R2")], {"T1": 500}, PARAMS)[0]
    assert r.radier_amont_m == pytest.approx(50.0 - 0.80 - 0.5)  # 48,70
    assert r.radier_aval_m == pytest.approx(47.70)
    assert r.couverture_amont_m == pytest.approx(0.80)
    assert r.couverture_aval_m == pytest.approx(0.80)  # terrain à 1 % comme la pente
    assert r.profondeur_amont_m == pytest.approx(1.30)
    assert r.statut == "OK"


def test_calage_en_cle_en_serie():
    ts = [tr("T1", "R1", "R2"), tr("T2", "R2", "R3", tn_a=49.0, tn_v=48.0)]
    r = par_nom(calculer_profils(ts, {"T1": 500, "T2": 600}, PARAMS))
    assert r["T2"].radier_amont_m == pytest.approx(47.70 + 0.5 - 0.6)  # clé amont T1 - DN T2
    assert r["T1"].chute_aval_m == pytest.approx(0.1)  # = écart de diamètres
    assert r["T2"].avertissements == []


def test_confluence_cale_sur_la_cle_la_plus_basse():
    ts = [
        tr("T1", "R1", "R3", tn_a=50.0, tn_v=49.0),
        tr("T2", "R2", "R3", tn_a=52.0, tn_v=51.0),  # plus haut : clé aval plus haute
        tr("T3", "R3", "R4", tn_a=49.0, tn_v=48.0),
    ]
    r = par_nom(calculer_profils(ts, {"T1": 400, "T2": 400, "T3": 500}, PARAMS))
    cle_min = min(r["T1"].cle_aval_m, r["T2"].cle_aval_m)
    assert r["T3"].radier_amont_m == pytest.approx(cle_min - 0.5)
    assert r["T2"].chute_aval_m > r["T1"].chute_aval_m
    assert r["T2"].chute_aval_m > PARAMS.chute_max_m
    assert any("Chute" in a for a in r["T2"].avertissements)


def test_radier_impose_trop_haut_signale_cle_et_conseille():
    ts = [tr("T1", "R1", "R2"), tr("T2", "R2", "R3", tn_a=49.0, tn_v=48.0, radier=47.7)]
    r = par_nom(calculer_profils(ts, {"T1": 500, "T2": 600}, PARAMS))
    assert r["T2"].radier_amont_impose
    assert any("Clé" in a for a in r["T2"].avertissements)
    assert r["T2"].radier_amont_conseille_m == pytest.approx(47.70 + 0.5 - 0.6)


def test_couverture_aval_insuffisante():
    # le terrain descend plus vite (3 %) que la canalisation (1 %) : la couverture diminue vers l'aval
    r = calculer_profils([tr("T1", "R1", "R2", tn_a=50.0, tn_v=47.0)], {"T1": 500}, PARAMS)[0]
    assert r.couverture_aval_m < PARAMS.couverture_min_m
    assert any("Couverture aval" in a for a in r.avertissements)


def test_profondeur_maximale():
    p = ParametresProfil(profondeur_max_m=1.2)
    r = calculer_profils([tr("T1", "R1", "R2")], {"T1": 500}, p)[0]
    assert any("Profondeur" in a for a in r.avertissements)


def test_exutoire_sous_le_milieu_recepteur():
    p = ParametresProfil(cote_exutoire_m=48.0)
    r = calculer_profils([tr("T1", "R1", "R2")], {"T1": 500}, p)[0]  # radier aval 47,70
    assert any("milieu récepteur" in a for a in r.avertissements)
    ok = calculer_profils([tr("T1", "R1", "R2")], {"T1": 500}, ParametresProfil(cote_exutoire_m=47.0))[0]
    assert not any("milieu récepteur" in a for a in ok.avertissements)


def test_cotes_manquantes_et_dn_inconnu():
    t = Troncon("T1", "R1", "R2", 100, 0.01, 1000, 0.8)
    assert troncons_sans_cotes([t]) == ["T1"]
    with pytest.raises(ErreurProfil, match="manquantes"):
        calculer_profils([t], {"T1": 500}, PARAMS)
    with pytest.raises(ErreurProfil, match="Diamètre inconnu"):
        calculer_profils([tr("T1", "R1", "R2")], {}, PARAMS)


def test_chemins():
    ts = [tr("T1", "R1", "R3"), tr("T2", "R2", "R3", L=300), tr("T3", "R3", "R4")]
    assert chemins_vers_exutoire(ts) == {"T1": ["T1", "T3"], "T2": ["T2", "T3"]}
    assert chemin_le_plus_long(ts) == "T2"


def test_png():
    ts = [tr("T1", "R1", "R2"), tr("T2", "R2", "R3", tn_a=49.0, tn_v=48.0)]
    res = calculer_profils(ts, {"T1": 500, "T2": 600}, PARAMS)
    png = profil_en_long_png(ts, res, "T1", "Test")
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 5_000
    with pytest.raises(ErreurProfil):
        profil_en_long_png(ts, res, "inconnu")
