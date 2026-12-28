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


def projet_courant() -> Projet:
    """Projet en cours, conservé en mémoire de session."""
    if "projet" not in st.session_state:
        postes = table_montana().postes()
        poste_defaut = "NANTES-BOUGUENAIS"
        if poste_defaut not in postes:
            poste_defaut = postes[0] if postes else ""
        st.session_state["projet"] = Projet(
            nom="Nouveau chantier", poste_meteo=poste_defaut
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


def barre_laterale() -> None:
    """Enregistrement / chargement du projet (fichier JSON sur votre appareil)."""
    # Réduire la taille des titres sur toutes les pages
    st.markdown(
        """
        <style>
        [data-testid="stTitle"] { font-size: 1.5rem; }
        [data-testid="stHeader"] { font-size: 1.25rem; }
        [data-testid="stSubheader"] { font-size: 1.1rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )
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


def avertissement_montana(poste: str) -> None:
    if poste and table_montana().poste_fictif(poste):
        st.warning(
            "Les coefficients de Montana de ce poste sont **fictifs** (jeu d'essai). "
            "Remplacez `data/montana.csv` par les valeurs officielles Météo-France "
            "avant tout usage réel."
        )


def nom_fichier_sur(nom: str) -> str:
    propre = "".join(c if c.isalnum() or c in "-_" else "_" for c in nom.strip())
    return propre or "projet"
