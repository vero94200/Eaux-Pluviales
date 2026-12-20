import streamlit as st

from ui_commun import (
    ETAPES,
    ICONE_ETAPE,
    avertissement_montana,
    barre_laterale,
    etape_etat,
    projet_courant,
)

st.set_page_config(page_title="Dimensionnement EP", page_icon="💧", layout="wide")
barre_laterale()
projet = projet_courant()

st.title("💧 Dimensionnement des eaux pluviales")
st.caption("Méthode réglementaire simplifiée · Pays de la Loire (SDAGE Loire-Bretagne)")

st.markdown(
    """
Suivez les étapes dans l'ordre. L'état de chaque page est mis à jour automatiquement :

- ⬜ à faire · ✅ calculé · ♻️ calculé, mais à recalculer après une modification.
"""
)

for chemin, libelle, aide in ETAPES:
    etat = etape_etat(chemin)
    st.page_link(chemin, label=f"{ICONE_ETAPE[etat]} {libelle}")
    if aide:
        st.caption(aide)

col1, col2, col3 = st.columns(3)
col1.metric("Chantier", projet.nom)
col2.metric("Poste pluviométrique", projet.poste_meteo or "—")
col3.metric("Période de retour", f"{projet.periode_retour_ans} ans")
avertissement_montana(projet.poste_meteo)

st.info(
    "Outil d'aide au calcul : les résultats doivent être vérifiés et restent sous la "
    "responsabilité de l'utilisateur (hypothèses et formules à justifier dans la note de calcul)."
)