import pytest

from src.modeles import Projet, Surface, charger_types_surface


def test_surface_active():
    assert Surface("toiture", 1000, 0.9).surface_active_m2 == pytest.approx(900)


def test_surface_invalide():
    with pytest.raises(ValueError):
        Surface("x", -1, 0.5)
    with pytest.raises(ValueError):
        Surface("x", 100, 1.2)


def test_projet_agregats():
    p = Projet(
        nom="Test",
        poste_meteo="EXEMPLE_FICTIF",
        surfaces=[Surface("voirie", 6000, 0.9), Surface("vert", 4000, 0.2)],
    )
    assert p.aire_totale_m2 == pytest.approx(10_000)
    assert p.aire_totale_ha == pytest.approx(1.0)
    assert p.surface_active_m2 == pytest.approx(5400 + 800)
    assert p.cr_moyen == pytest.approx(0.62)


def test_debit_fuite_autorise():
    p = Projet("T", "X", surfaces=[Surface("s", 25_000, 0.8)])  # 2,5 ha
    assert p.debit_fuite_autorise_l_s == pytest.approx(7.5)  # 3 l/s/ha x 2,5 ha


def test_projet_vide():
    p = Projet("Vide", "X")
    assert p.cr_moyen == 0.0
    assert p.debit_fuite_autorise_l_s == 0.0


def test_chargement_types_surface():
    types = charger_types_surface()
    assert len(types) > 0
    assert all(0 <= t.cr <= 1 for t in types)
