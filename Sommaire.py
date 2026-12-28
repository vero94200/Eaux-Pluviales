import streamlit as st

from ui_commun import avertissement_montana, barre_laterale, projet_courant

st.set_page_config(page_title="Dimensionnement EP", page_icon="💧", layout="wide")
barre_laterale()
projet = projet_courant()

st.title("💧 Dimensionnement des eaux pluviales")
st.caption("Méthode réglementaire simplifiée · Pays de la Loire (SDAGE Loire-Bretagne)")

st.markdown(
    """
Utilisez le menu de gauche :

1. **Projet** : chantier, poste pluviométrique, période de retour, débit de fuite.
2. **Surfaces** : surfaces par type, coefficients de ruissellement, surface active.
3. **Bassin** : volume de rétention (méthode des pluies), géométrie, orifice de régulation.
4. **Réseau** : débits (Caquot), diamètres, vitesses et vérifications par tronçon.
5. **Infiltration** : tranchées drainantes et voiries à structure réservoir.
6. **Note de calcul** : export PDF et Excel des résultats.
7. **Profils en long** : cotes de radier, profondeurs, couvertures (à calculer avant la note).
8. **Comparaison** : réseau recalculé par la méthode rationnelle et confronté à Caquot.

Ordre conseillé : Projet, Surfaces, puis les pages de calcul, enfin la note.
"""
)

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

col1, col2, col3 = st.columns(3)
col1.metric("Chantier", projet.nom)
col2.metric("Poste pluviométrique", projet.poste_meteo or "—")
col3.metric("Période de retour", f"{projet.periode_retour_ans} ans")
avertissement_montana(projet.poste_meteo)

st.info(
    "Outil d'aide au calcul : les résultats doivent être vérifiés et restent sous la "
    "responsabilité de l'utilisateur (hypothèses et formules à justifier dans la note de calcul)."
)
