"""Éléments d'interface partagés entre les pages Streamlit."""
from __future__ import annotations

import json

import streamlit as st

from src.hydrologie import TableMontana
from src.modeles import Materiau, Projet, TypeSurface, charger_materiaux, charger_types_surface


@st.cache_resource
def table_montana() -> TableMontana:
    return TableMontana.depuis_csv()


@st.cache_resource
def types_surface() -> list[TypeSurface]:
    return charger_types_surface()


@st.cache_resource
def materiaux() -> list[Materiau]:
    return charger_materiaux()


# Étapes du workflow, dans l'ordre conseillé. Le troisième élément est la clé de session
# qui prouve que l'étape a été calculée (None = toujours considérée comme faite).
ETAPES: list[tuple[str, str, str | None]] = [
    ("pages/1_Projet.py", "Projet : chantier, poste pluviométrique, débit de fuite", None),
    ("pages/2_Surfaces.py", "Surfaces : aires et coefficients de ruissellement", "surfaces"),
    ("pages/3_Bassin.py", "Bassin : volume de rétention, géométrie, orifice", "resultat_bassin"),
    ("pages/4_Reseau.py", "Réseau : débits Caquot, diamètres, vitesses", "resultat_reseau"),
    ("pages/5_Infiltration.py", "Infiltration : tranchées et voiries réservoir", "resultat_tranchee"),
    ("pages/7_Profils.py", "Profils en long : cotes, profondeurs, couvertures", "resultat_profils"),
    ("pages/8_Comparaison.py", "Comparaison : Caquot / rationnelle", "resultat_comparaison"),
    ("pages/6_Rapport.py", "Note de calcul : export PDF et Excel", None),
]


def projet_courant() -> Projet:
    """Projet en cours, conservé en mémoire de session."""
    if "projet" not in st.session_state:
        postes = table_montana().postes()
        st.session_state["projet"] = Projet(
            nom="Nouveau chantier", poste_meteo=postes[0] if postes else ""
        )
    return st.session_state["projet"]


def contexte_projet() -> dict:
    """Photographie des données du projet au moment d'un calcul (détection de résultats périmés)."""
    p = projet_courant()
    return {
        "poste": p.poste_meteo,
        "periode_retour_ans": p.periode_retour_ans,
        "surface_active_m2": round(p.surface_active_m2, 3),
        "aire_totale_m2": round(p.aire_totale_m2, 3),
        "debit_fuite_l_s_ha": p.debit_fuite_l_s_ha,
        "signature_reseau": p.signature_reseau(),
        "signature_cotes": p.signature_cotes(),
    }


def resultat_perime(cle: str) -> bool:
    """True si le résultat de session date d'avant une modification du projet."""
    res = st.session_state.get(cle)
    if not isinstance(res, dict) or "contexte" not in res:
        return False
    ctx = res["contexte"]
    actuel = contexte_projet()
    for k in ("poste", "periode_retour_ans", "surface_active_m2", "signature_reseau"):
        if k in ctx and ctx[k] != actuel[k]:
            return True
    return False


def etape_etat(chemin: str) -> str:
    """État d'une étape : "fait", "perime" ou "afaire"."""
    cle = next((c for c_chemin, _, c in ETAPES if c_chemin == chemin), None)
    if cle == "surfaces":
        return "fait" if projet_courant().aire_totale_m2 > 0 else "afaire"
    if cle is None:
        return "fait"
    if cle == "resultat_tranchee":
        fait = any(
            st.session_state.get(k) is not None
            for k in ("resultat_tranchee", "resultat_voirie_reservoir")
        )
    else:
        fait = st.session_state.get(cle) is not None
    if fait and cle.startswith("resultat_") and resultat_perime(cle):
        return "perime"
    return "fait" if fait else "afaire"


ICONE_ETAPE = {"fait": "✅", "perime": "♻️", "afaire": "⬜"}


def reinitialiser_projet() -> None:
    """Repart d'un projet vierge : projet neuf, résultats de session effacés."""
    postes = table_montana().postes()
    st.session_state["projet"] = Projet(
        nom="Nouveau chantier", poste_meteo=postes[0] if postes else ""
    )
    for k in list(st.session_state):
        if k.startswith("resultat_"):
            del st.session_state[k]
    st.session_state["version_editeur"] = st.session_state.get("version_editeur", 0) + 1
    st.rerun()


def barre_laterale() -> None:
    """Enregistrement / chargement du projet, avancement (barre latérale de chaque page)."""
    projet = projet_courant()
    with st.sidebar:
        st.subheader("Projet")
        st.caption(f"En cours : **{projet.nom}**")
        st.download_button(
            "Enregistrer le projet (.json)",
            data=json.dumps(projet.vers_dict(), ensure_ascii=False, indent=2),
            file_name=f"{nom_fichier_sur(projet.nom)}.projet.json",
            mime="application/json",
            use_container_width=True,
        )
        fichier = st.file_uploader("Charger un projet", type="json")
        if fichier is not None and st.button("Charger ce projet", use_container_width=True):
            try:
                st.session_state["projet"] = Projet.depuis_dict(json.load(fichier))
                st.session_state["version_editeur"] = st.session_state.get("version_editeur", 0) + 1
                st.rerun()
            except (ValueError, KeyError, json.JSONDecodeError) as e:
                st.error(f"Fichier de projet invalide : {e}")

        if st.button(
            "🆕 Nouveau projet",
            use_container_width=True,
            help="Repart d'un projet vierge : les résultats de session sont effacés.",
        ):
            reinitialiser_projet()

        st.divider()
        with st.expander("🧭 Avancement", expanded=False):
            for chemin, libelle, _ in ETAPES:
                st.page_link(chemin, label=f"{ICONE_ETAPE[etape_etat(chemin)]} {libelle}")
            st.caption("♻️ : résultat calculé avant une modification, à recalculer.")


def avertissement_montana(poste: str) -> None:
    if poste and table_montana().poste_fictif(poste):
        st.warning(
            "Les coefficients de Montana de ce poste sont **fictifs** (jeu d'essai). "
            "Remplacez le fichier data/montana.csv par les valeurs officielles Météo-France "
            "avant tout usage réel."
        )


def nom_fichier_sur(nom: str) -> str:
    propre = "".join(c if c.isalnum() or c in "-_" else "_" for c in nom.strip())
    return propre or "projet"