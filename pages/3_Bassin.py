import pandas as pd
import streamlit as st

from src.ouvrages import diametre_orifice_m, geometrie_bassin, volume_methode_des_pluies
from ui_commun import avertissement_montana, barre_laterale, contexte_projet, projet_courant, table_montana

st.set_page_config(page_title="Bassin de rétention", page_icon="🪣", layout="wide")
barre_laterale()
projet = projet_courant()
table = table_montana()

st.markdown(
    """
    <style>
    [data-testid="stMetricValue"] { font-size: 1.5rem; }
    [data-testid="stMetricValue"] > div {
        white-space: normal;
        overflow: visible;
        text-overflow: clip;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🪣 Bassin de rétention")
avertissement_montana(projet.poste_meteo)

if projet.surface_active_m2 <= 0:
    st.info("Renseignez d'abord les surfaces (page **Surfaces**).")
    st.stop()

# ---------------- Données d'entrée ----------------
st.subheader("Données")
c1, c2, c3 = st.columns(3)
c1.metric("Surface active", f"{projet.surface_active_m2:,.0f} m²".replace(",", " "))
c2.metric("Poste · période de retour", f"{projet.poste_meteo} · {projet.periode_retour_ans} ans")
c3.metric("Débit de fuite autorisé", f"{projet.debit_fuite_autorise_l_s:.1f} l/s")

col_a, col_b = st.columns(2)
with col_a:
    q_fuite = st.number_input(
        "Débit de fuite retenu (l/s)",
        min_value=0.0,
        value=float(projet.debit_fuite_autorise_l_s),
        step=0.5,
        help="Par défaut : débit de fuite autorisé du projet (q l/s/ha × aire totale).",
    )
with col_b:
    q_infiltration = st.number_input(
        "Débit d'infiltration moyen (l/s)",
        min_value=0.0,
        value=0.0,
        step=0.5,
        help="À renseigner seulement si le fond est infiltrant et que la perméabilité a été mesurée. "
        "Il s'ajoute au débit de fuite.",
    )

q_sortie = q_fuite + q_infiltration
if q_fuite > projet.debit_fuite_autorise_l_s + 1e-9:
    st.warning("Le débit de fuite retenu dépasse le débit autorisé du projet.")

# ---------------- Calcul ----------------
try:
    res = volume_methode_des_pluies(
        projet.surface_active_m2, q_sortie, table, projet.poste_meteo, projet.periode_retour_ans
    )
except ValueError as e:
    st.error(str(e))
    st.stop()

st.subheader("Volume à stocker (méthode des pluies)")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Volume utile", f"{res.volume_utile_m3:,.0f} m³".replace(",", " "))
m2.metric("Durée critique", f"{res.duree_critique_min:.0f} min", f"{res.duree_critique_min / 60:.1f} h", delta_color="off")
m3.metric("Temps de vidange", f"{res.vidange_h:.1f} h" if res.vidange_h is not None else "—")
ha_actif = projet.surface_active_m2 / 10_000
m4.metric("Volume spécifique", f"{res.volume_utile_m3 / ha_actif:,.0f} m³/ha actif".replace(",", " "))

for a in res.avertissements:
    st.warning(a)
if res.vidange_h is not None and res.vidange_h > 48:
    st.warning("Vidange supérieure à 48 h : vérifier la durée maximale admise par la doctrine locale.")

courbe = pd.DataFrame(
    {
        "Durée (min)": [p.duree_min for p in res.courbe],
        "Volume à stocker (m³)": [p.volume_a_stocker_m3 for p in res.courbe],
    }
).set_index("Durée (min)")
st.line_chart(courbe)
st.caption("Le volume utile est le maximum de la courbe : différence entre le volume de pluie reçu et le volume évacué.")

# ---------------- Géométrie ----------------
st.subheader("Géométrie du bassin à ciel ouvert")
g1, g2, g3 = st.columns(3)
hauteur = g1.number_input("Hauteur utile (m)", min_value=0.2, value=1.0, step=0.1)
talus = g2.number_input("Talus (H pour 1V)", min_value=0.0, value=3.0, step=0.5)
rapport = g3.number_input("Rapport longueur / largeur (fond)", min_value=1.0, value=2.0, step=0.5)

geometrie = None
if res.volume_utile_m3 > 0:
    try:
        geometrie = geometrie_bassin(res.volume_utile_m3, hauteur, talus, rapport)
    except ValueError as e:
        st.error(str(e))
if geometrie:
    d1, d2, d3 = st.columns(3)
    d1.metric("Fond", f"{geometrie.longueur_fond_m:.1f} × {geometrie.largeur_fond_m:.1f} m")
    d2.metric("Miroir (niveau plein)", f"{geometrie.longueur_miroir_m:.1f} × {geometrie.largeur_miroir_m:.1f} m")
    d3.metric("Surface au miroir", f"{geometrie.surface_miroir_m2:,.0f} m²".replace(",", " "))
    st.caption("Hauteur utile hors revanche. Prévoir revanche, risberme/accès d'entretien et surverse de sécurité.")

# ---------------- Orifice ----------------
st.subheader("Ouvrage de régulation (orifice)")
orifice = None
if q_fuite > 0:
    charge = st.number_input(
        "Charge maximale au-dessus de l'axe de l'orifice (m)",
        min_value=0.1,
        value=float(hauteur),
        step=0.1,
        help="Hauteur d'eau au-dessus de l'axe de l'orifice, bassin plein.",
    )
    diametre_mm = 1000 * diametre_orifice_m(q_fuite, charge)
    orifice = {"charge_m": charge, "diametre_mm": diametre_mm}
    st.metric("Diamètre de l'orifice (μ = 0,6)", f"{diametre_mm:.0f} mm")
    if diametre_mm < 50:
        st.warning(
            "Diamètre inférieur à 50 mm : risque de colmatage. Prévoir un régulateur à vortex "
            "ou un limiteur de débit adapté, avec grille de protection."
        )
    st.caption(
        "Orifice calé sur la charge maximale : le débit réel est plus faible aux niveaux inférieurs, "
        "ce qui est favorable au respect du débit de fuite mais augmente le temps de vidange."
    )
else:
    st.info("Débit de fuite nul : pas d'orifice à dimensionner.")

# Mémorisation pour la note de calcul
st.session_state["resultat_bassin"] = {
    "contexte": contexte_projet(),
    "q_fuite_l_s": q_fuite,
    "q_infiltration_l_s": q_infiltration,
    "q_sortie_l_s": q_sortie,
    "volume_utile_m3": res.volume_utile_m3,
    "duree_critique_min": res.duree_critique_min,
    "vidange_h": res.vidange_h,
    "volume_specifique_m3_ha": res.volume_utile_m3 / ha_actif,
    "geometrie": None
    if geometrie is None
    else {
        "hauteur_m": hauteur, "talus_h_pour_1v": talus, "rapport_l_l": rapport,
        "fond_m": [geometrie.longueur_fond_m, geometrie.largeur_fond_m],
        "miroir_m": [geometrie.longueur_miroir_m, geometrie.largeur_miroir_m],
        "surface_miroir_m2": geometrie.surface_miroir_m2,
    },
    "orifice": orifice,
    "avertissements": list(res.avertissements),
}

with st.expander("Méthode et hypothèses"):
    st.markdown(
        """
- **Méthode des pluies** : V(t) = h(t) × Sa / 1000 − Q × t × 60 / 1000, avec h(t) = a·t^(1−b) (Montana).
  Le volume utile est le maximum de V(t) sur la plage de durées des coefficients.
- **Débit de sortie constant** (hypothèse classique, sécuritaire par rapport à un débit qui diminue avec la charge).
- **Surface active** = Σ Cr × S, constante pendant la pluie ; pas de pluie antérieure ni de stockage initial.
- Les bassins versants amont interceptés doivent être ajoutés aux surfaces.
- Le volume obtenu est un volume **utile** : ajouter revanche et marges selon la doctrine locale.
"""
    )
