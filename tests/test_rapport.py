import io
from pathlib import Path

import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from src.hydrologie import TableMontana
from src.modeles import Projet, Surface, Troncon
from src.rapport import DonneesRapport, fmt, generer_excel, generer_pdf, pdf_texte

RACINE = Path(__file__).resolve().parent.parent
TABLE = TableMontana.depuis_csv()


def projet_exemple() -> Projet:
    return Projet(
        "Lotissement Test & Co <A>", "Nantes-Bouguenais", 10, 3.0,
        surfaces=[Surface("Voirie", 6000, 0.9), Surface("Espaces verts", 4000, 0.2)],
        troncons=[
            Troncon("T1", "R1", "R3", 200, 0.010, 12_000, 0.85, "beton"),
            Troncon("T2", "R2", "R3", 180, 0.008, 9_000, 0.80, "beton"),
            Troncon("T3", "R3", "R4", 120, 0.006, 4_000, 0.60, "beton"),
        ],
    )


def resultats_pages(projet: Projet) -> dict:
    """Exécute les pages Bassin, Réseau et Infiltration et récupère ce qu'elles mémorisent."""
    sortie = {}
    for page, cles in [
        ("3_Bassin.py", ["resultat_bassin"]),
        ("4_Reseau.py", ["resultat_reseau"]),
        ("5_Infiltration.py", ["resultat_tranchee", "resultat_voirie_reservoir"]),
    ]:
        at = AppTest.from_file(str(RACINE / "pages" / page), default_timeout=60)
        at.session_state["projet"] = projet
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        for c in cles:
            sortie[c] = at.session_state[c]
    return sortie


def donnees(projet: Projet, avec_resultats: bool) -> DonneesRapport:
    d = DonneesRapport(
        projet=projet,
        coefficients_montana=TABLE.lignes(projet.poste_meteo, projet.periode_retour_ans),
        montana_fictif=TABLE.poste_fictif(projet.poste_meteo),
        operation="Opération test", maitre_ouvrage="Commune de Test", redacteur="V. Test",
    )
    if avec_resultats:
        r = resultats_pages(projet)
        d.bassin, d.reseau = r["resultat_bassin"], r["resultat_reseau"]
        d.tranchee, d.voirie = r["resultat_tranchee"], r["resultat_voirie_reservoir"]
    return d


def texte_pdf(octets: bytes) -> str:
    pypdf = pytest.importorskip("pypdf")
    lecteur = pypdf.PdfReader(io.BytesIO(octets))
    return "\n".join(page.extract_text() for page in lecteur.pages)


# ---------------- Utilitaires ----------------
def test_fmt():
    assert fmt(1234.567, 1) == "1 234,6"
    assert fmt(0.5, 2, "l/s") == "0,50 l/s"
    assert fmt(None) == "—"


def test_pdf_texte_sans_caracteres_hors_winansi():
    s = pdf_texte("Σ(L/√I) ≥ 0,6 × 2 − 1 — μ ≈ θ → ok · é è ç ²")
    assert s.encode("cp1252")  # ne lève pas d'exception
    assert "É" not in s and "é" in s and "²" in s


# ---------------- PDF / Excel ----------------
def test_pdf_projet_seul():
    pdf = generer_pdf(donnees(projet_exemple(), avec_resultats=False))
    assert pdf.startswith(b"%PDF")
    texte = texte_pdf(pdf)
    assert "Note de calcul" in texte
    assert "Voirie" in texte
    d = donnees(projet_exemple(), avec_resultats=False)
    d.montana_fictif = True  # poste fictif : le bandeau d'avertissement doit apparaître
    assert "FICTIFS" in texte_pdf(generer_pdf(d))


def test_pdf_complet_contient_toutes_les_sections():
    pdf = generer_pdf(donnees(projet_exemple(), avec_resultats=True))
    texte = texte_pdf(pdf)
    for attendu in ("Bassin de rétention", "Réseau de canalisations", "Tranchée drainante",
                    "Voirie à structure réservoir", "Limites et points à vérifier", "T3"):
        assert attendu in texte, attendu


def test_pdf_echappe_les_caracteres_speciaux():
    pdf = generer_pdf(donnees(projet_exemple(), avec_resultats=False))  # nom avec & et <A>
    assert "Test & Co <A>" in texte_pdf(pdf)


def test_excel_structure_et_formules():
    xlsx = generer_excel(donnees(projet_exemple(), avec_resultats=True))
    wb = load_workbook(io.BytesIO(xlsx))
    assert wb.sheetnames == ["Synthèse", "Pluie (Montana)", "Surfaces", "Bassin", "Réseau", "Tranchée", "Voirie réservoir"]
    ws = wb["Surfaces"]
    assert ws["D2"].value == "=B2*C2"
    assert ws["B4"].value == "=SUM(B2:B3)"
    assert "FICTIFS" not in (wb["Synthèse"]["A2"].value or "")  # coefficients réels de Nantes
    d = donnees(projet_exemple(), avec_resultats=False)
    d.montana_fictif = True
    wb_fictif = load_workbook(io.BytesIO(generer_excel(d)))
    assert "FICTIFS" in wb_fictif["Synthèse"]["A2"].value
    reseau = wb["Réseau"]
    assert reseau.max_row >= 4 and reseau["A2"].value == "T1"


def test_excel_projet_seul_n_a_pas_de_feuille_resultat():
    wb = load_workbook(io.BytesIO(generer_excel(donnees(projet_exemple(), avec_resultats=False))))
    assert wb.sheetnames == ["Synthèse", "Pluie (Montana)", "Surfaces"]


# ---------------- Résultats périmés ----------------
from src.rapport import CLES_CONTEXTE_BASE, CLES_CONTEXTE_BASSIN, ecarts_contexte


def test_ecarts_contexte():
    ctx = {"poste": "A", "periode_retour_ans": 10, "surface_active_m2": 100.0, "debit_fuite_l_s_ha": 3.0}
    assert ecarts_contexte(ctx, dict(ctx), CLES_CONTEXTE_BASSIN) == []
    modifie = dict(ctx, surface_active_m2=120.0)
    assert ecarts_contexte(ctx, modifie, CLES_CONTEXTE_BASSIN) == ["surface_active_m2"]
    assert ecarts_contexte(ctx, modifie, CLES_CONTEXTE_BASE) == []  # le réseau ne dépend pas de ce champ
    assert ecarts_contexte(ctx, dict(ctx, poste="B"), CLES_CONTEXTE_BASE) == ["poste"]


# ---------------- Page Rapport ----------------
def test_page_rapport_avec_resultats_et_perimes():
    projet = projet_exemple()
    res = resultats_pages(projet)
    at = AppTest.from_file(str(RACINE / "pages" / "6_Rapport.py"), default_timeout=60)
    at.session_state["projet"] = projet
    for k, v in res.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert all(cb.value for cb in at.checkbox)  # tout est inclus par défaut
    assert not any("date d'avant" in w.value for w in at.warning)

    # une modification de la surface active périme le bassin
    projet.surfaces.append(Surface("Nouveau parking", 1000, 0.9))
    at2 = AppTest.from_file(str(RACINE / "pages" / "6_Rapport.py"), default_timeout=60)
    at2.session_state["projet"] = projet
    for k, v in res.items():
        at2.session_state[k] = v
    at2.run()
    assert any("date d'avant" in w.value and "Bassin" in w.value for w in at2.warning)


def test_page_rapport_sans_resultats():
    at = AppTest.from_file(str(RACINE / "pages" / "6_Rapport.py"), default_timeout=60)
    at.session_state["projet"] = projet_exemple()
    at.run()
    assert not at.exception
    assert at.checkbox and not any(cb.value for cb in at.checkbox)
