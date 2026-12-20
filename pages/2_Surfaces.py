import pandas as pd
import streamlit as st

from src.tableaux import COL_AIRE, COL_CR, COL_NOM, COL_TYPE, COLONNES
from src.tableaux import lignes_depuis_surfaces, surfaces_depuis_lignes
from ui_commun import barre_laterale, projet_courant, types_surface

st.set_page_config(page_title="Surfaces", page_icon="🧱", layout="wide")
barre_laterale()
projet = projet_courant()
types = types_surface()

st.title("🧱 Surfaces")
st.write(
    "Le tableau est prérempli avec les types usuels : saisissez simplement les **aires**. "
    "Le **Cr** du type est repris automatiquement ; saisissez un Cr seulement pour le modifier. "
    "Supprimez les lignes inutiles et ajoutez une ligne par surface homogène."
)

# Le tableau de départ reste constant pour que l'éditeur conserve ses modifications.
version = st.session_state.get("version_editeur", 0)
cle_init = f"df_init_{version}"
if cle_init not in st.session_state:
    if projet.surfaces:
        lignes_init = lignes_depuis_surfaces(projet.surfaces, types)
    else:
        # Préremplissage : une ligne par type usuel ; il reste à saisir les aires.
        lignes_init = [
            {COL_NOM: t.libelle, COL_TYPE: t.libelle, COL_AIRE: None, COL_CR: None}
            for t in types
        ]
    st.session_state[cle_init] = pd.DataFrame(lignes_init, columns=COLONNES)

edite = st.data_editor(
    st.session_state[cle_init],
    num_rows="dynamic",
    hide_index=True,
    key=f"editeur_surfaces_{version}",
    column_config={
        COL_NOM: st.column_config.TextColumn(COL_NOM),
        COL_TYPE: st.column_config.SelectboxColumn(COL_TYPE, options=[t.libelle for t in types]),
        COL_AIRE: st.column_config.NumberColumn(COL_AIRE, min_value=0.0, step=10.0, format="%.1f"),
        COL_CR: st.column_config.NumberColumn(COL_CR, min_value=0.0, max_value=1.0, step=0.05, format="%.2f"),
    },
)

surfaces, erreurs = surfaces_depuis_lignes(edite.to_dict("records"), types, ignorer_sans_aire=True)
for e in erreurs:
    st.error(e)
projet.surfaces = surfaces

st.subheader("Synthèse")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Aire totale", f"{projet.aire_totale_m2:,.0f} m²".replace(",", " "), f"{projet.aire_totale_ha:.3f} ha")
c2.metric("Surface active", f"{projet.surface_active_m2:,.0f} m²".replace(",", " "))
c3.metric("Cr moyen", f"{projet.cr_moyen:.2f}")
c4.metric("Débit de fuite autorisé", f"{projet.debit_fuite_autorise_l_s:.1f} l/s")

st.caption(
    "Surface active = Σ (Cr × aire). Pensez à inclure les bassins versants amont "
    "interceptés par le projet, qui comptent pour le débit et pour les seuils de la loi sur l'eau."
)

with st.expander("Coefficients de ruissellement par type (indicatifs)"):
    st.dataframe(
        pd.DataFrame([{"Type": t.libelle, "Cr": t.cr, "Source": t.source} for t in types]),
        hide_index=True,
    )
