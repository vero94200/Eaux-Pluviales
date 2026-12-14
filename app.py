import streamlit as st

pages = [
    st.Page("Sommaire.py", title="Sommaire", default=True),
    st.Page("pages/1_Projet.py", title="Projet"),
    st.Page("pages/2_Surfaces.py", title="Surfaces"),
    st.Page("pages/3_Bassin.py", title="Bassin"),
    st.Page("pages/4_Reseau.py", title="Reseau"),
    st.Page("pages/5_Infiltration.py", title="Infiltration"),
    st.Page("pages/6_Rapport.py", title="Rapport"),
    st.Page("pages/7_Profils.py", title="Profils"),
    st.Page("pages/8_Comparaison.py", title="Comparaison"),
]

pg = st.navigation(pages)
pg.run()
