import streamlit as st

from src.rapport import (
    CLES_CONTEXTE_BASSIN, CLES_CONTEXTE_BASE, CLES_CONTEXTE_PROFILS, CLES_CONTEXTE_RESEAU,
    DonneesRapport, ecarts_contexte, generer_excel, generer_pdf,
)
from ui_commun import (
    avertissement_montana, barre_laterale, contexte_projet, nom_fichier_sur, projet_courant, table_montana,
)

st.set_page_config(page_title="Note de calcul", page_icon="📄", layout="wide")
barre_laterale()
projet = projet_courant()
table = table_montana()
ctx_actuel = contexte_projet()

st.title("📄 Note de calcul")
avertissement_montana(projet.poste_meteo)
st.write(
    "Génère la note de calcul (PDF) et le classeur Excel à partir des résultats calculés dans les pages "
    "**Bassin**, **Réseau**, **Comparaison**, **Profils en long** et **Infiltration** pendant cette session."
)

# ---------------- En-tête ----------------
c1, c2, c3, c4 = st.columns(4)
operation = c1.text_input("Opération", value=projet.nom)
maitre_ouvrage = c2.text_input("Maître d'ouvrage")
redacteur = c3.text_input("Rédacteur")
indice = c4.text_input("Indice", value="A")

# ---------------- Sections disponibles ----------------
SECTIONS = [
    ("bassin", "Bassin de rétention", "resultat_bassin", "Bassin", CLES_CONTEXTE_BASSIN),
    ("reseau", "Réseau de canalisations", "resultat_reseau", "Réseau", CLES_CONTEXTE_RESEAU),
    ("comparaison", "Comparaison Caquot / rationnelle", "resultat_comparaison", "Comparaison", CLES_CONTEXTE_RESEAU),
    ("profils", "Profils en long", "resultat_profils", "Profils en long", CLES_CONTEXTE_PROFILS),
    ("tranchee", "Tranchée drainante", "resultat_tranchee", "Infiltration", CLES_CONTEXTE_BASE),
    ("voirie", "Voirie à structure réservoir", "resultat_voirie_reservoir", "Infiltration", CLES_CONTEXTE_BASE),
]
NOMS_CHAMPS = {
    "poste": "poste pluviométrique", "periode_retour_ans": "période de retour",
    "surface_active_m2": "surface active", "debit_fuite_l_s_ha": "débit de fuite spécifique",
    "signature_reseau": "tronçons du réseau", "signature_cotes": "cotes des tronçons",
}

st.subheader("Contenu de la note")
inclus: dict[str, dict | None] = {}
for cle, libelle, cle_session, page, cles in SECTIONS:
    resultat = st.session_state.get(cle_session)
    if resultat is None:
        st.checkbox(f"{libelle} : aucun résultat", value=False, disabled=True, key=f"inc_{cle}")
        st.caption(f"Ouvrez la page **{page}** pour calculer cette section.")
        inclus[cle] = None
        continue
    ecarts = ecarts_contexte(resultat["contexte"], ctx_actuel, cles)
    if ecarts:
        noms = ", ".join(NOMS_CHAMPS.get(e, e) for e in ecarts)
        st.warning(
            f"**{libelle}** : le résultat date d'avant une modification ({noms}). "
            f"Rouvrez la page **{page}** pour le recalculer."
        )
    coche = st.checkbox(libelle, value=not ecarts, key=f"inc_{cle}")
    inclus[cle] = resultat if coche else None

if not projet.surfaces and not any(inclus.values()):
    st.info("Renseignez les surfaces et calculez au moins un ouvrage pour obtenir une note utile.")

# ---------------- Génération ----------------
donnees = DonneesRapport(
    projet=projet,
    coefficients_montana=table.lignes(projet.poste_meteo, projet.periode_retour_ans) if projet.poste_meteo else [],
    montana_fictif=bool(projet.poste_meteo) and table.poste_fictif(projet.poste_meteo),
    operation=operation,
    maitre_ouvrage=maitre_ouvrage,
    redacteur=redacteur,
    indice=indice,
    bassin=inclus["bassin"],
    reseau=inclus["reseau"],
    profils=inclus["profils"],
    comparaison=inclus["comparaison"],
    tranchee=inclus["tranchee"],
    voirie=inclus["voirie"],
)

st.subheader("Téléchargement")
base = nom_fichier_sur(operation or projet.nom)
try:
    pdf = generer_pdf(donnees)
    xlsx = generer_excel(donnees)
except Exception as e:  # noqa: BLE001 - on affiche l'erreur à l'utilisateur
    st.error(f"Échec de la génération : {e}")
    st.stop()

d1, d2 = st.columns(2)
d1.download_button("Télécharger la note de calcul (PDF)", data=pdf, file_name=f"{base}_note_EP.pdf", mime="application/pdf")
d2.download_button(
    "Télécharger le classeur (Excel)", data=xlsx, file_name=f"{base}_calculs_EP.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

if donnees.montana_fictif:
    st.error(
        "La note sera marquée « document d'essai » : les coefficients de Montana sont fictifs. "
        "Renseignez `data/montana.csv` avec les valeurs Météo-France avant tout usage."
    )
st.caption(
    "Les résultats de calcul ne sont pas enregistrés dans le fichier projet (.json) : après un chargement, "
    "rouvrez les pages Bassin, Réseau et Infiltration avant de générer la note."
)
