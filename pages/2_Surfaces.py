import pandas as pd
import streamlit as st

from src.tableaux import COL_AIRE, COL_CR, COL_NOM, COL_TYPE, COLONNES
from src.tableaux import lignes_depuis_surfaces, lignes_par_defaut, surfaces_depuis_lignes
from ui_commun import barre_laterale, projet_courant, types_surface


COL_ACTION = "Action"
LABEL_SUPPRIMER = ":material/delete:"


def remplacer_tableau(lignes: pd.DataFrame) -> None:
    """Remplace les lignes et recrée l'éditeur en conservant les saisies."""
    nouvelle_version = st.session_state.get("version_editeur", 0) + 1
    st.session_state["version_editeur"] = nouvelle_version
    st.session_state[f"df_init_{nouvelle_version}"] = lignes[COLONNES].reset_index(
        drop=True
    )
    st.rerun()


st.set_page_config(page_title="Surfaces", page_icon="🧱", layout="wide")
barre_laterale()
projet = projet_courant()
types = types_surface()

st.title("🧱 Surfaces")
st.write(
    "Ajoutez une ligne par surface homogène. Le **Cr** du type est repris automatiquement ; "
    "saisissez un Cr seulement pour le modifier. "
    "Utilisez la **corbeille** pour retirer une ligne."
)

# Le tableau de départ reste constant pour que l'éditeur conserve ses modifications.
version = st.session_state.get("version_editeur", 0)
cle_init = f"df_init_{version}"
if cle_init not in st.session_state:
    lignes = lignes_depuis_surfaces(projet.surfaces, types) if projet.surfaces else lignes_par_defaut(types)
    st.session_state[cle_init] = pd.DataFrame(lignes, columns=COLONNES)

df_edition = st.session_state[cle_init].copy()
df_edition[COL_ACTION] = LABEL_SUPPRIMER
cle_suppression = f"supprimer_surface_{version}"

edite = st.data_editor(
    df_edition,
    num_rows="dynamic",
    hide_index=True,
    key=f"editeur_surfaces_{version}",
    column_config={
        COL_NOM: st.column_config.TextColumn(COL_NOM),
        COL_TYPE: st.column_config.SelectboxColumn(COL_TYPE, options=[t.libelle for t in types]),
        COL_AIRE: st.column_config.NumberColumn(COL_AIRE, min_value=0.0, step=10.0, format="%.1f"),
        COL_CR: st.column_config.NumberColumn(COL_CR, min_value=0.0, max_value=1.0, step=0.05, format="%.2f"),
        COL_ACTION: st.column_config.ButtonColumn(
            COL_ACTION, type="tertiary", key=cle_suppression
        ),
    },
)

clic_suppression = st.session_state.get(cle_suppression)
if clic_suppression:
    position = clic_suppression["row"]
    if 0 <= position < len(df_edition):
        index_ligne = df_edition.index[position]
        remplacer_tableau(edite.drop(index=index_ligne, errors="ignore"))

# Les lignes ajoutées avec le bouton + n'ont pas encore de bouton d'action.
if edite[COL_ACTION].isna().any():
    remplacer_tableau(edite)

surfaces, erreurs = surfaces_depuis_lignes(
    edite[COLONNES].to_dict("records"), types
)
for e in erreurs:
    st.error(e)
projet.surfaces = surfaces

st.markdown(
    """
    <style>
    [data-testid="stMetricValue"] {
        font-size: 1.5rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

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
