import math

import streamlit as st

from src.ouvrages import (
    avertissements_sol,
    epaisseur_structure_requise,
    longueur_tranchee_requise,
    verifier_ouvrage_infiltration,
)
from ui_commun import avertissement_montana, barre_laterale, contexte_projet, projet_courant, table_montana

st.set_page_config(page_title="Infiltration", page_icon="🌱", layout="wide")
barre_laterale()
projet = projet_courant()
table = table_montana()

st.title("🌱 Tranchées drainantes et voiries à structure réservoir")
avertissement_montana(projet.poste_meteo)
st.caption(
    f"Pluie de projet : poste {projet.poste_meteo or '—'} · période de retour {projet.periode_retour_ans} ans. "
    "Méthode des pluies avec un débit de sortie constant (infiltration + fuite éventuelle)."
)

# ---------------- Sol : paramètres communs ----------------
st.subheader("Sol et exutoire")
s1, s2, s3, s4 = st.columns(4)
k_mm_h = s1.number_input(
    "Perméabilité K mesurée (mm/h)", min_value=0.0, value=36.0, step=5.0,
    help="Essai de perméabilité in situ (Porchet, Matsuo…). 36 mm/h = 1e-5 m/s.",
)
cs = s2.number_input(
    "Coefficient de sécurité sur K", min_value=1.0, value=2.0, step=0.5,
    help="K de dimensionnement = K mesuré / coefficient (colmatage, hétérogénéité). "
    "Valeur à adapter selon la doctrine locale et la qualité des essais.",
)
q_fuite = s3.number_input(
    "Débit de fuite aval (l/s)", min_value=0.0, value=0.0, step=0.5,
    help="Débit évacué vers un exutoire (drain régulé). 0 si l'ouvrage n'évacue que par infiltration.",
)
nappe_saisie = s4.number_input(
    "Distance fond – nappe (m, 0 = non renseignée)", min_value=0.0, value=0.0, step=0.5,
    help="Distance entre le fond de l'ouvrage et le niveau des plus hautes eaux de la nappe.",
)
distance_nappe = nappe_saisie if nappe_saisie > 0 else None
st.caption(f"K de dimensionnement : {k_mm_h / cs:.1f} mm/h ({k_mm_h / cs / 3_600_000:.1e} m/s).")
for a in avertissements_sol(k_mm_h, distance_nappe):
    st.warning(a)

def sol_courant() -> dict:
    return {
        "k_mm_h": k_mm_h, "coeff_securite": cs, "q_fuite_l_s": q_fuite, "distance_nappe_m": distance_nappe,
    }


onglet_tranchee, onglet_voirie = st.tabs(["Tranchée drainante", "Voirie à structure réservoir"])


def afficher_resultat(res, libelle_utile: str) -> None:
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Volume nécessaire", f"{res.volume_necessaire_m3:,.1f} m³".replace(",", " "))
    m2.metric(libelle_utile, f"{res.volume_utile_m3:,.1f} m³".replace(",", " "))
    m3.metric("Durée critique", f"{res.duree_critique_min:.0f} min")
    m4.metric("Vidange", f"{res.vidange_h:.1f} h" if res.vidange_h is not None else "—")
    if res.conforme:
        st.success(f"Conforme : l'ouvrage est utilisé à {100 * res.taux_utilisation:.0f} % de sa capacité.")
    else:
        st.error(f"Insuffisant : il manque {res.volume_necessaire_m3 - res.volume_utile_m3:.1f} m³.")
    q1, q2 = st.columns(2)
    q1.metric("Débit d'infiltration retenu", f"{res.q_infiltration_l_s:.2f} l/s")
    q2.metric("Débit de fuite aval", f"{res.q_fuite_l_s:.2f} l/s")
    for a in res.avertissements:
        if "K =" in a or "nappe" in a or "perméable" in a:
            continue  # déjà affichés en haut de page
        st.warning(a)


# ---------------- Tranchée ----------------
with onglet_tranchee:
    st.write("Tranchée remplie de matériau poreux, infiltrant **par le fond** (parois non comptées, car sujettes au colmatage).")
    t1, t2 = st.columns(2)
    sa_tr = t1.number_input(
        "Surface active raccordée (m²)", min_value=0.0, value=float(round(projet.surface_active_m2)), step=100.0,
        help="Par défaut la surface active du projet ; saisir la part réellement raccordée à la tranchée.",
    )
    porosite_tr = t2.number_input(
        "Porosité du matériau", min_value=0.05, max_value=1.0, value=0.30, step=0.05,
        help="Valeurs indicatives : grave concassée environ 0,30 ; structure alvéolaire 0,90 à 0,95.",
    )
    t3, t4 = st.columns(2)
    larg_tr = t3.number_input("Largeur (m)", min_value=0.3, value=1.0, step=0.1)
    haut_tr = t4.number_input("Hauteur de matériau poreux (m)", min_value=0.3, value=1.0, step=0.1)

    if sa_tr <= 0:
        st.info("Renseignez une surface active (page **Surfaces**, ou saisie ci-dessus).")
    else:
        try:
            l_req = longueur_tranchee_requise(
                sa_tr, larg_tr, haut_tr, porosite_tr, k_mm_h, cs, q_fuite, table,
                projet.poste_meteo, projet.periode_retour_ans,
            )
        except ValueError as e:
            st.error(str(e))
            st.stop()
        if l_req == 0:
            st.success("Aucune tranchée nécessaire : le débit de fuite suffit à évacuer la pluie de projet.")
        else:
            st.metric("Longueur minimale requise", f"{l_req:.1f} m")
            l_ret = st.number_input(
                "Longueur retenue (m)", min_value=0.5, value=float(math.ceil(l_req * 2) / 2), step=0.5,
                help="Par défaut : longueur requise arrondie au demi-mètre supérieur.",
            )
            res_tr = verifier_ouvrage_infiltration(
                sa_tr, porosite_tr * larg_tr * haut_tr * l_ret, larg_tr * l_ret, k_mm_h, cs, q_fuite,
                table, projet.poste_meteo, projet.periode_retour_ans, distance_nappe,
            )
            afficher_resultat(res_tr, "Volume utile de la tranchée")
            st.session_state["resultat_tranchee"] = {
                "contexte": contexte_projet(),
                "sol": sol_courant(),
                "surface_active_m2": sa_tr, "largeur_m": larg_tr, "hauteur_m": haut_tr, "porosite": porosite_tr,
                "longueur_requise_m": l_req, "longueur_retenue_m": l_ret,
                "volume_necessaire_m3": res_tr.volume_necessaire_m3, "volume_utile_m3": res_tr.volume_utile_m3,
                "duree_critique_min": res_tr.duree_critique_min, "q_infiltration_l_s": res_tr.q_infiltration_l_s,
                "vidange_h": res_tr.vidange_h, "conforme": res_tr.conforme,
                "avertissements": list(res_tr.avertissements),
            }
            st.caption("Prévoir regard de décantation en amont, géotextile, regard de visite et surverse de sécurité.")

# ---------------- Voirie réservoir ----------------
with onglet_voirie:
    st.write(
        "Chaussée ou parking dont la structure en matériau poreux stocke l'eau avant infiltration "
        "sur **toute la surface** de la plateforme."
    )
    v1, v2, v3 = st.columns(3)
    surf_v = v1.number_input("Surface de la voirie (m²)", min_value=0.0, value=500.0, step=50.0)
    apport_v = v2.number_input(
        "Apport extérieur raccordé (m² actifs)", min_value=0.0, value=0.0, step=50.0,
        help="Surface active d'autres surfaces (toitures, voiries classiques) qui se déversent dans la structure.",
    )
    cr_v = v3.number_input(
        "Cr de la surface drainante", min_value=0.0, max_value=1.0, value=1.0, step=0.1,
        help="1,0 = toute la pluie entre dans la structure (hypothèse prudente pour enrobé drainant ou pavés à joints larges).",
    )
    porosite_v = st.number_input(
        "Porosité de la structure", min_value=0.05, max_value=1.0, value=0.30, step=0.05,
        help="Grave concassée environ 0,30 ; structure alvéolaire 0,90 à 0,95 (valeurs indicatives).",
        key="porosite_voirie",
    )

    if surf_v <= 0:
        st.info("Saisissez la surface de la voirie.")
    else:
        try:
            e_req = epaisseur_structure_requise(
                surf_v, apport_v, cr_v, porosite_v, k_mm_h, cs, q_fuite, table,
                projet.poste_meteo, projet.periode_retour_ans,
            )
        except ValueError as e:
            st.error(str(e))
            st.stop()
        st.metric("Épaisseur de structure requise", f"{100 * e_req:.0f} cm")
        e_ret_cm = st.number_input(
            "Épaisseur retenue (cm)", min_value=5.0,
            value=float(max(5, math.ceil(100 * e_req / 5) * 5)), step=5.0,
            help="Par défaut : épaisseur requise arrondie aux 5 cm supérieurs. Vérifier aussi le dimensionnement mécanique de la chaussée.",
        )
        sa_v = cr_v * surf_v + apport_v
        res_v = verifier_ouvrage_infiltration(
            sa_v, surf_v * (e_ret_cm / 100) * porosite_v, surf_v, k_mm_h, cs, q_fuite,
            table, projet.poste_meteo, projet.periode_retour_ans, distance_nappe,
        )
        afficher_resultat(res_v, "Volume utile de la structure")
        st.session_state["resultat_voirie_reservoir"] = {
            "contexte": contexte_projet(),
            "sol": sol_courant(),
            "surface_m2": surf_v, "apport_exterieur_m2": apport_v, "cr_surface": cr_v, "porosite": porosite_v,
            "epaisseur_requise_cm": 100 * e_req, "epaisseur_retenue_cm": e_ret_cm,
            "volume_necessaire_m3": res_v.volume_necessaire_m3, "volume_utile_m3": res_v.volume_utile_m3,
            "duree_critique_min": res_v.duree_critique_min, "q_infiltration_l_s": res_v.q_infiltration_l_s,
            "vidange_h": res_v.vidange_h, "conforme": res_v.conforme,
            "avertissements": list(res_v.avertissements),
        }
        st.caption(
            "L'épaisseur de structure réservoir est celle de la couche poreuse de stockage ; elle ne remplace pas "
            "le dimensionnement mécanique de la chaussée (trafic, portance du sol saturé, gel)."
        )

with st.expander("Méthode et hypothèses"):
    st.markdown(
        """
- **Méthode des pluies** : V(t) = h(t) × Sa / 1000 − Q_sortie × t × 60 / 1000 ; volume nécessaire = maximum de V(t).
- **Débit de sortie** = infiltration (K / coefficient de sécurité × surface du fond) + débit de fuite aval, supposé constant
  (le gradient hydraulique est pris égal à 1 ; hypothèse simplificatrice).
- **Tranchée** : longueur déduite de l'égalité entre volume utile (porosité × largeur × hauteur × longueur) et volume nécessaire.
- **Voirie réservoir** : la surface d'infiltration est celle de la plateforme ; l'épaisseur se déduit directement du volume nécessaire.
- **Non traité** : infiltration par les parois, remontée de nappe, qualité des eaux infiltrées, risques liés aux sols
  (karst, argiles gonflantes), périmètres de protection de captage : à examiner au cas par cas.
- Seuils d'alerte (K, distance à la nappe, vidange) : valeurs usuelles à adapter à la doctrine locale.
"""
    )
