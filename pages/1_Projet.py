import streamlit as st

from ui_commun import avertissement_montana, barre_laterale, projet_courant, table_montana

st.set_page_config(page_title="Projet", page_icon="📋", layout="wide")
barre_laterale()
projet = projet_courant()
table = table_montana()

st.title("📋 Projet")

projet.nom = st.text_input("Nom du chantier", projet.nom)

postes = table.postes()
if not postes:
    st.error("Aucun poste dans data/montana.csv.")
    st.stop()

col1, col2 = st.columns(2)
with col1:
    idx_poste = postes.index(projet.poste_meteo) if projet.poste_meteo in postes else 0
    projet.poste_meteo = st.selectbox("Poste pluviométrique (Météo-France)", postes, index=idx_poste)
with col2:
    periodes = table.periodes(projet.poste_meteo)
    idx_t = periodes.index(projet.periode_retour_ans) if projet.periode_retour_ans in periodes else 0
    projet.periode_retour_ans = st.selectbox("Période de retour (ans)", periodes, index=idx_t)

avertissement_montana(projet.poste_meteo)

projet.debit_fuite_l_s_ha = st.number_input(
    "Débit de fuite autorisé (l/s/ha)",
    min_value=0.0,
    value=float(projet.debit_fuite_l_s_ha),
    step=0.5,
    help="Valeur par défaut : 3 l/s/ha pour une pluie décennale (SDAGE Loire-Bretagne, "
    "disposition 3D-2). À adapter si un SAGE, le PLU/PLUi ou la police de l'eau fixe une valeur plus stricte.",
)
st.caption(
    "Vérifiez la valeur applicable à votre site : SAGE, zonage pluvial de la collectivité, "
    "prescriptions de la police de l'eau."
)
