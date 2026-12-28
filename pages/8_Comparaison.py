import pandas as pd
import streamlit as st

from src.reseau import ErreurReseau, ParametresReseau, calculer_reseau, calculer_reseau_rationnelle
from ui_commun import avertissement_montana, barre_laterale, contexte_projet, materiaux, projet_courant, table_montana

st.set_page_config(page_title="Comparaison Caquot / rationnelle", page_icon="⚖️", layout="wide")
barre_laterale()
projet = projet_courant()
table = table_montana()
mats = materiaux()

st.title("⚖️ Comparaison Caquot / méthode rationnelle")
avertissement_montana(projet.poste_meteo)
st.write(
    "Recalcule le réseau par la **méthode rationnelle** (Q = Sa × i(tc), avec cumul des temps de parcours) et "
    "le compare à la méthode de Caquot : débits, diamètres, et capacité des diamètres retenus par Caquot."
)

if not projet.troncons:
    st.info("Définissez d'abord les tronçons (page **Réseau**).")
    st.stop()

# ---------------- Paramètres (repris de la page Réseau si elle a été calculée) ----------------
prec = (st.session_state.get("resultat_reseau") or {}).get("parametres", {})
with st.expander("Paramètres", expanded=False):
    p1, p2, p3, p4, p5 = st.columns(5)
    t_entree = p1.number_input(
        "Temps d'entrée (min)", min_value=1.0, value=5.0, step=1.0,
        help="Durée d'écoulement de surface jusqu'au premier regard de chaque bassin élémentaire (hypothèse à justifier).",
    )
    duree_ref = p2.number_input("Durée de référence Caquot (min)", min_value=6.0, value=float(prec.get("duree_reference_min", 30.0)), step=5.0)
    dmin = p3.number_input(
        "Diamètre minimal (mm)", min_value=160.0,
        value=float(prec.get("diametre_min_mm", 160.0)), step=10.0
    )
    vmin = p4.number_input("Vitesse mini (m/s)", min_value=0.0, value=float(prec.get("vitesse_min_m_s", 0.6)), step=0.1)
    seuil_ecart = p5.number_input(
        "Écart jugé notable (%)", min_value=1.0, value=15.0, step=5.0,
        help="Au-delà, le tronçon est signalé « À vérifier ». Seuil de lecture, sans valeur réglementaire.",
    )
params = ParametresReseau(
    poste=projet.poste_meteo, periode_retour_ans=projet.periode_retour_ans,
    duree_reference_min=duree_ref, diametre_min_mm=dmin, vitesse_min_m_s=vmin,
    vitesse_max_m_s=float(prec.get("vitesse_max_m_s", 4.0)),
)

try:
    caquot = calculer_reseau(projet.troncons, mats, table, params)
    rationnelle = calculer_reseau_rationnelle(projet.troncons, mats, table, params, t_entree)
except (ErreurReseau, ValueError) as e:
    st.error(str(e))
    st.stop()

# ---------------- Comparaison ----------------
lignes, alertes = [], []
for c, r in zip(caquot.troncons, rationnelle):
    q_c, q_r = 1000 * c.qp_m3_s, 1000 * r.qp_m3_s
    ecart = 100 * (q_r / q_c - 1) if q_c > 0 else None
    taux_dn_caquot = (
        100 * r.qp_m3_s / c.q_pleine_section_m3_s if c.q_pleine_section_m3_s else None
    )  # débit rationnel rapporté à la capacité du DN retenu par Caquot
    notes = []
    if ecart is not None and abs(ecart) > seuil_ecart:
        notes.append(f"Écart de {ecart:+.0f} % entre les deux méthodes.")
    if taux_dn_caquot is not None and taux_dn_caquot > 100:
        notes.append(f"Le DN retenu avec Caquot ({c.dn_mm:.0f} mm) est insuffisant pour le débit rationnel ({taux_dn_caquot:.0f} % de sa capacité).")
    if r.dn_mm is not None and c.dn_mm is not None and r.dn_mm > c.dn_mm:
        notes.append(f"La méthode rationnelle conduirait à un DN supérieur ({r.dn_mm:.0f} mm contre {c.dn_mm:.0f} mm).")
    alertes += [(c.nom, n) for n in notes]
    alertes += [(c.nom, f"Rationnelle : {a}") for a in r.avertissements]
    lignes.append(
        {
            "nom": c.nom, "aire_cumulee_ha": c.aire_cumulee_ha, "qp_caquot_l_s": q_c, "tc_min": r.tc_min,
            "intensite_mm_h": r.intensite_mm_h, "qp_rationnelle_l_s": q_r, "ecart_pct": ecart,
            "dn_caquot_mm": c.dn_mm, "dn_rationnelle_mm": r.dn_mm, "taux_dn_caquot_pct": taux_dn_caquot,
            "statut": "À vérifier" if notes else "OK",
        }
    )

st.subheader("Résultats")
nb_verif = sum(1 for l in lignes if l["statut"] != "OK")
ecarts = [abs(l["ecart_pct"]) for l in lignes if l["ecart_pct"] is not None]
nb_insuf = sum(1 for l in lignes if l["taux_dn_caquot_pct"] is not None and l["taux_dn_caquot_pct"] > 100)
m1, m2, m3 = st.columns(3)
m1.metric("Tronçons à vérifier", f"{nb_verif} / {len(lignes)}")
m2.metric("Écart maximal entre méthodes", f"{max(ecarts):.0f} %" if ecarts else "—")
m3.metric("DN Caquot insuffisants (débit rationnel)", nb_insuf)

tableau = pd.DataFrame(
    [
        {
            "Tronçon": l["nom"], "Aire cumulée (ha)": round(l["aire_cumulee_ha"], 3),
            "Qp Caquot (l/s)": round(l["qp_caquot_l_s"], 1), "tc (min)": round(l["tc_min"], 1),
            "i (mm/h)": round(l["intensite_mm_h"], 1), "Qp rationnelle (l/s)": round(l["qp_rationnelle_l_s"], 1),
            "Écart (%)": None if l["ecart_pct"] is None else round(l["ecart_pct"]),
            "DN Caquot": l["dn_caquot_mm"], "DN rationnelle": l["dn_rationnelle_mm"],
            "Q rationnel / capacité DN Caquot (%)": None if l["taux_dn_caquot_pct"] is None else round(l["taux_dn_caquot_pct"]),
            "Statut": l["statut"],
        }
        for l in lignes
    ]
)
st.dataframe(tableau, hide_index=True)
st.bar_chart(
    pd.DataFrame(
        {"Caquot": [l["qp_caquot_l_s"] for l in lignes], "Rationnelle": [l["qp_rationnelle_l_s"] for l in lignes]},
        index=[l["nom"] for l in lignes],
    ),
    y_label="Débit de pointe (l/s)",
)
if alertes:
    with st.expander(f"Points à vérifier ({len(alertes)})", expanded=True):
        for nom, a in alertes:
            st.warning(f"**{nom}** : {a}")
else:
    st.success("Les deux méthodes concordent sur tous les tronçons (écarts sous le seuil, diamètres suffisants).")

st.caption(
    "Les deux méthodes reposent sur des hypothèses différentes : un écart n'indique pas laquelle est « juste ». "
    "Il invite à vérifier les données (longueurs, pentes, temps d'entrée) et à retenir, sous la responsabilité du concepteur, "
    "le débit le plus défavorable ou la méthode prescrite par le maître d'ouvrage."
)

st.session_state["resultat_comparaison"] = {
    "contexte": contexte_projet(),
    "parametres": {"t_entree_min": t_entree, "duree_reference_min": duree_ref, "diametre_min_mm": dmin, "seuil_ecart_pct": seuil_ecart},
    "lignes": lignes,
    "avertissements": alertes,
}

with st.expander("Méthode et hypothèses"):
    st.markdown(
        """
- **Rationnelle** : Q = Sa × i(tc) / 3,6·10⁶ (Sa en m², i en mm/h), avec Sa = Σ Cr × aire des bassins amont et propre.
  Le temps de concentration d'un tronçon est le plus grand des temps de sortie des tronçons amont et du temps d'entrée ;
  le temps de parcours est L / vitesse à pleine section du diamètre retenu. L'intensité est lue sur la loi de Montana
  (plage de coefficients correspondant à la durée).
- **Caquot** : voir la page Réseau (assemblages série/parallèle, correction d'allongement).
- **Diamètres** : mêmes règles pour les deux méthodes (minimum, gamme normalisée, non-décroissance vers l'aval, Manning-Strickler à pleine section).
- **Capacité croisée** : débit rationnel rapporté à la capacité à pleine section du DN retenu avec Caquot.
- **Limites** : la méthode rationnelle suppose une pluie uniforme sur tout le bassin et ne tient pas compte de la forme du bassin ;
  elle est usuelle pour de petits bassins. Aucune des deux méthodes ne remplace une modélisation dynamique pour les cas complexes.
"""
    )
