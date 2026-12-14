import streamlit as st

pages = [
    st.Page("Sommaire.py", title="Sommaire", default=True),
    st.Page("pages/Projet.py", title="Projet"),
    st.Page("pages/Surfaces.py", title="Surfaces"),
    st.Page("pages/Bassin.py", title="Bassin"),
    st.Page("pages/Reseau.py", title="Reseau"),
    st.Page("pages/Infiltration.py", title="Infiltration"),
    st.Page("pages/Rapport.py", title="Rapport"),
    st.Page("pages/Profils.py", title="Profils"),
    st.Page("pages/Comparaison.py", title="Comparaison"),
]

pg = st.navigation(pages)
pg.run()
