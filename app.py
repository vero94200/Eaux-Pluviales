import streamlit as st

pages = {
    "": [
        st.Page("Sommaire.py", title="Sommaire", icon="🏠", default=True),
    ],
    "Paramétrage": [
        st.Page("pages/1_Projet.py", title="Projet", icon="📋"),
        st.Page("pages/2_Surfaces.py", title="Surfaces", icon="🗺️"),
    ],
    "Calculs hydrauliques": [
        st.Page("pages/3_Bassin.py", title="Bassin", icon="💧"),
        st.Page("pages/4_Reseau.py", title="Réseau", icon="🌊"),
        st.Page("pages/5_Infiltration.py", title="Infiltration", icon="🌱"),
    ],
    "Éditions & Analyse": [
        st.Page("pages/7_Profils.py", title="Profils", icon="📊"),
        st.Page("pages/8_Comparaison.py", title="Comparaison", icon="⚖️"),
        st.Page("pages/6_Rapport.py", title="Rapport", icon="📄"),
    ],
}

pg = st.navigation(pages)
pg.run()
