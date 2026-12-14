from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.modeles import Projet, Surface, Troncon

RACINE = Path(__file__).resolve().parent.parent


def _page(nom, projet):
    at = AppTest.from_file(str(RACINE / "pages" / nom), default_timeout=60)
    at.session_state["projet"] = projet
    at.run()
    return at


def _projet(**kw):
    return Projet(
        "T", "EXEMPLE_FICTIF", 10, 3.0, surfaces=[Surface("S", 25_000, 0.8, "")],
        troncons=[
            Troncon("T1", "R1", "R3", 200, 0.010, 12_000, 0.85, "beton", **kw),
            Troncon("T2", "R2", "R3", 180, 0.008, 9_000, 0.80, "beton"),
            Troncon("T3", "R3", "R4", 120, 0.006, 4_000, 0.60, "beton"),
        ],
    )


def test_comparaison_signale_un_dn_impose_insuffisant():
    at = _page("8_Comparaison.py", _projet(dn_impose_mm=300))
    assert not at.exception
    notes = " ".join(w.value for w in at.warning)
    assert "insuffisant" in notes and "T1" in notes


def test_comparaison_enregistre_ses_resultats():
    at = _page("8_Comparaison.py", _projet())
    res = at.session_state["resultat_comparaison"]
    assert [l["nom"] for l in res["lignes"]] == ["T1", "T2", "T3"]
    assert all(l["qp_rationnelle_l_s"] > 0 and l["qp_caquot_l_s"] > 0 for l in res["lignes"])
    assert res["contexte"]["signature_reseau"]


def test_comparaison_sans_troncons():
    at = _page("8_Comparaison.py", Projet("T", "EXEMPLE_FICTIF"))
    assert not at.exception and at.info
