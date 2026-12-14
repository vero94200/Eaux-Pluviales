import pandas as pd
import streamlit as st

from src.modeles import Troncon
from src.reseau import ErreurReseau, ParametresReseau, calculer_reseau
from src.tableaux import (
    COL_T_AIRE, COL_T_AMONT, COL_T_AVAL, COL_T_CR, COL_T_DN, COL_T_LONG, COL_T_MAT,
    COL_T_NOM, COL_T_PENTE, COLONNES_TRONCONS,
    lignes_depuis_troncons, reporter_cotes, troncons_depuis_lignes,
)
from ui_commun import avertissement_montana, barre_laterale, contexte_projet, materiaux, projet_courant, table_montana

st.set_page_config(page_title="Réseau", page_icon="🕳️", layout="wide")
barre_laterale()
projet = projet_courant()
table = table_montana()
mats = materiaux()

st.title("🕳️ Réseau de canalisations")
avertissement_montana(projet.poste_meteo)
st.write(
    "Réseau **ramifié** (arborescent) : un tronçon par ligne, relié aux autres par ses regards. "
    "Les surfaces se saisissent au **regard amont** du tronçon qui les reçoit."
)

# ---------------- Paramètres ----------------
with st.expander("Paramètres de calcul", expanded=False):
    p1, p2, p3, p4 = st.columns(4)
    duree_ref = p1.number_input(
        "Durée de référence Montana (min)", min_value=6.0, value=30.0, step=5.0,
        help="Sert à choisir la plage de coefficients (a, b) utilisée par la méthode de Caquot.",
    )
    dmin = p2.number_input("Diamètre minimal (mm)", min_value=200.0, value=300.0, step=50.0)
    vmin = p3.number_input("Vitesse mini à pleine section (m/s)", min_value=0.0, value=0.6, step=0.1,
                           help="Seuil usuel d'autocurage, à adapter à la doctrine du maître d'ouvrage.")
    vmax = p4.number_input("Vitesse maxi à pleine section (m/s)", min_value=1.0, value=4.0, step=0.5,
                           help="Seuil usuel d'érosion, à adapter à la doctrine du maître d'ouvrage.")

import csv
import io
import json

# ---------------- Saisie ----------------
version = st.session_state.get("version_editeur", 0)

col_ex, col_mod, _ = st.columns([1.2, 1, 2])
with col_ex:
    if st.button("Insérer un exemple (valeurs fictives)", use_container_width=True):
        projet.troncons = [
            Troncon("T1", "R1", "R3", 200, 0.010, 12_000, 0.85, "beton"),
            Troncon("T2", "R2", "R3", 180, 0.008, 9_000, 0.80, "beton"),
            Troncon("T3", "R3", "R4", 120, 0.006, 4_000, 0.60, "beton"),
        ]
        st.session_state["version_editeur"] = version + 1
        st.rerun()

with col_mod:
    modele_csv = (
        "nom,regard_amont,regard_aval,longueur_m,pente_m_m,aire_propre_m2,cr_propre,materiau,dn_impose_mm,cote_tn_amont_m,cote_tn_aval_m,cote_radier_amont_m\n"
        "T1,R1,R2,35.0,0.012,1200,0.85,beton,,45.50,45.10,44.10\n"
        "T2,R2,EXUTOIRE,42.0,0.008,850,0.80,pvc,300,45.10,44.75,\n"
    )
    st.download_button(
        label="📄 Télécharger un modèle CSV",
        data=modele_csv,
        file_name="modele_troncons_ep.csv",
        mime="text/csv",
        use_container_width=True,
    )

with st.expander("📥 Importer des tronçons / regards (CSV ou JSON)", expanded=False):
    st.caption(
        "Colonnes obligatoires : `nom`, `regard_amont`, `regard_aval`, `longueur_m`, `pente_m_m`. "
        "Colonnes optionnelles : `aire_propre_m2`, `cr_propre`, `materiau`, `dn_impose_mm`, "
        "`cote_tn_amont_m`, `cote_tn_aval_m`, `cote_radier_amont_m`."
    )

    fichier_reseau = st.file_uploader(
        "Sélectionner un fichier réseau (.csv ou .json)",
        type=["csv", "json"],
        key="upload_reseau_ep",
        label_visibility="collapsed",
    )

    if fichier_reseau is not None:
        try:
            troncons_importes: list[Troncon] = []

            if fichier_reseau.name.lower().endswith(".csv"):
                contenu = fichier_reseau.getvalue().decode("utf-8-sig")
                dialecte = csv.Sniffer().sniff(contenu[:2048], delimiters=",;")
                lecteur = csv.DictReader(io.StringIO(contenu), dialect=dialecte)

                for ligne in lecteur:
                    if not (ligne.get("nom") or "").strip():
                        continue
                    d_propre = {}
                    for k, v in ligne.items():
                        if k is None:
                            continue
                        val = (v or "").strip()
                        if val == "":
                            d_propre[k.strip()] = None
                        elif k.strip() not in {"nom", "regard_amont", "regard_aval", "materiau"}:
                            d_propre[k.strip()] = val.replace(",", ".")
                        else:
                            d_propre[k.strip()] = val

                    if d_propre.get("aire_propre_m2") is None:
                        d_propre["aire_propre_m2"] = 0.0
                    if d_propre.get("cr_propre") is None:
                        d_propre["cr_propre"] = 0.0
                    if not d_propre.get("materiau"):
                        d_propre["materiau"] = "beton"

                    troncons_importes.append(Troncon.depuis_dict(d_propre))

            else:
                donnees = json.load(fichier_reseau)
                if isinstance(donnees, dict) and "troncons" in donnees:
                    liste_brute = donnees["troncons"]
                elif isinstance(donnees, list):
                    liste_brute = donnees
                else:
                    raise ValueError("Le JSON doit contenir une liste de tronçons ou une clé 'troncons'.")

                troncons_importes = [Troncon.depuis_dict(item) for item in liste_brute]

            if not troncons_importes:
                st.warning("Aucun tronçon valide trouvé dans le fichier.")
            else:
                st.success(f"**{len(troncons_importes)} tronçon(s)** prêt(s) à être importé(s).")
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("🔄 Remplacer le réseau actuel", use_container_width=True):
                        projet.troncons = troncons_importes
                        st.session_state["version_editeur"] = version + 1
                        st.rerun()
                with col2:
                    if st.button("➕ Ajouter à la suite du réseau", use_container_width=True):
                        projet.troncons.extend(troncons_importes)
                        st.session_state["version_editeur"] = version + 1
                        st.rerun()

        except Exception as e:
            st.error(f"Erreur lors de la lecture du réseau : {e}")

cle_init = f"df_init_troncons_{version}"
if cle_init not in st.session_state:
    st.session_state[cle_init] = pd.DataFrame(
        lignes_depuis_troncons(projet.troncons, mats), columns=COLONNES_TRONCONS
    )

    
    # 1. Téléchargement d'un modèle CSV conforme à Troncon.vers_dict()
    modele_csv = (
        "nom,regard_amont,regard_aval,longueur_m,pente_m_m,aire_propre_m2,cr_propre,materiau,dn_impose_mm,cote_tn_amont_m,cote_tn_aval_m,cote_radier_amont_m\n"
        "T1,R1,R2,35.0,0.012,1200,0.85,beton,,45.50,45.10,44.10\n"
        "T2,R2,EXUTOIRE,42.0,0.008,850,0.80,pvc,300,45.10,44.75,\n"
    )
    st.download_button(
        label="📄 Télécharger un modèle CSV",
        data=modele_csv,
        file_name="modele_troncons_ep.csv",
        mime="text/csv",
    )

    # 2. Sélecteur de fichier
    fichier_reseau = st.file_uploader(
        "Sélectionner un fichier réseau (.csv ou .json)",
        type=["csv", "json"],
        key="upload_reseau_ep",
    )

    if fichier_reseau is not None:
        try:
            troncons_importes: list[Troncon] = []

            if fichier_reseau.name.lower().endswith(".csv"):
                contenu = fichier_reseau.getvalue().decode("utf-8-sig")
                # Détection automatique du séparateur (, ou ;)
                dialecte = csv.Sniffer().sniff(contenu[:2048], delimiters=",;")
                lecteur = csv.DictReader(io.StringIO(contenu), dialect=dialecte)

                for ligne in lecteur:
                    # Ignore les lignes vides
                    if not (ligne.get("nom") or "").strip():
                        continue
                    # Nettoyage : chaînes vides -> None et virgules décimales -> points
                    d_propre = {}
                    for k, v in ligne.items():
                        if k is None:
                            continue
                        val = (v or "").strip()
                        if val == "":
                            d_propre[k.strip()] = None
                        elif k.strip() not in {"nom", "regard_amont", "regard_aval", "materiau"}:
                            d_propre[k.strip()] = val.replace(",", ".")
                        else:
                            d_propre[k.strip()] = val

                    # Valeurs par défaut si colonnes optionnelles absentes
                    if d_propre.get("aire_propre_m2") is None:
                        d_propre["aire_propre_m2"] = 0.0
                    if d_propre.get("cr_propre") is None:
                        d_propre["cr_propre"] = 0.0
                    if not d_propre.get("materiau"):
                        d_propre["materiau"] = "beton"

                    troncons_importes.append(Troncon.depuis_dict(d_propre))

            else:
                donnees = json.load(fichier_reseau)
                # Accepte soit un export complet de projet (.projet.json), soit une liste de tronçons
                if isinstance(donnees, dict) and "troncons" in donnees:
                    liste_brute = donnees["troncons"]
                elif isinstance(donnees, list):
                    liste_brute = donnees
                else:
                    raise ValueError("Le JSON doit contenir une liste de tronçons ou une clé 'troncons'.")

                troncons_importes = [Troncon.depuis_dict(item) for item in liste_brute]

            if not troncons_importes:
                st.warning("Aucun tronçon valide trouvé dans le fichier.")
            else:
                st.success(f"**{len(troncons_importes)} tronçon(s)** prêt(s) à être importé(s).")
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("🔄 Remplacer le réseau actuel", use_container_width=True):
                        projet.troncons = troncons_importes
                        st.session_state["version_editeur"] = st.session_state.get("version_editeur", 0) + 1
                        st.rerun()
                with col2:
                    if st.button("➕ Ajouter à la suite du réseau", use_container_width=True):
                        projet.troncons.extend(troncons_importes)
                        st.session_state["version_editeur"] = st.session_state.get("version_editeur", 0) + 1
                        st.rerun()

        except Exception as e:
            st.error(f"Erreur lors de la lecture du réseau : {e}")


edite = st.data_editor(
    st.session_state[cle_init],
    num_rows="dynamic",
    hide_index=True,
    key=f"editeur_troncons_{version}",
    column_config={
        COL_T_NOM: st.column_config.TextColumn(COL_T_NOM),
        COL_T_AMONT: st.column_config.TextColumn(COL_T_AMONT),
        COL_T_AVAL: st.column_config.TextColumn(COL_T_AVAL),
        COL_T_LONG: st.column_config.NumberColumn(COL_T_LONG, min_value=0.0, step=5.0, format="%.1f"),
        COL_T_PENTE: st.column_config.NumberColumn(COL_T_PENTE, min_value=0.0, step=0.1, format="%.2f"),
        COL_T_AIRE: st.column_config.NumberColumn(COL_T_AIRE, min_value=0.0, step=100.0, format="%.0f"),
        COL_T_CR: st.column_config.NumberColumn(COL_T_CR, min_value=0.0, max_value=1.0, step=0.05, format="%.2f"),
        COL_T_MAT: st.column_config.SelectboxColumn(COL_T_MAT, options=[m.libelle for m in mats]),
        COL_T_DN: st.column_config.NumberColumn(COL_T_DN, min_value=0.0, step=50.0, format="%.0f"),
    },
)

troncons, erreurs = troncons_depuis_lignes(edite.to_dict("records"), mats, cr_defaut=projet.cr_moyen)
for e in erreurs:
    st.error(e)
projet.troncons = reporter_cotes(troncons, projet.troncons)

if erreurs or not troncons:
    if not troncons and not erreurs:
        st.info("Ajoutez des tronçons dans le tableau, ou insérez l'exemple pour voir le fonctionnement.")
    st.stop()

# Cohérence avec les surfaces du projet
aire_reseau = sum(t.aire_propre_m2 for t in troncons)
if projet.aire_totale_m2 > 0 and abs(aire_reseau - projet.aire_totale_m2) > 0.01 * projet.aire_totale_m2:
    st.info(
        f"Aires raccordées au réseau : {aire_reseau:,.0f} m² · aire totale du projet : "
        f"{projet.aire_totale_m2:,.0f} m². Vérifiez que l'écart est voulu "
        "(surfaces vers bassin, infiltration ou hors réseau).".replace(",", " ")
    )

# ---------------- Calcul ----------------
params = ParametresReseau(
    poste=projet.poste_meteo,
    periode_retour_ans=projet.periode_retour_ans,
    duree_reference_min=duree_ref,
    diametre_min_mm=dmin,
    vitesse_min_m_s=vmin,
    vitesse_max_m_s=vmax,
)
try:
    resultat = calculer_reseau(troncons, mats, table, params)
except (ErreurReseau, ValueError) as e:
    st.error(str(e))
    st.stop()

st.subheader("Résultats")
rt = resultat.troncons
nb_alertes = sum(1 for r in rt if r.avertissements)
m1, m2, m3, m4 = st.columns(4)
m1.metric("Tronçons", len(rt))
m2.metric("Linéaire", f"{sum(t.longueur_m for t in troncons):,.0f} m".replace(",", " "))
m3.metric("À vérifier", nb_alertes)
exutoires = [r for r in rt if r.nom in resultat.exutoires]
m4.metric("Débit à l'exutoire", " · ".join(f"{r.nom} : {1000 * r.qp_m3_s:.0f} l/s" for r in exutoires))

tableau = pd.DataFrame(
    [
        {
            "Tronçon": r.nom,
            "Aire cumulée (ha)": round(r.aire_cumulee_ha, 3),
            "Cr éq.": round(r.cr_equivalent, 2),
            "Qp (l/s)": round(1000 * r.qp_m3_s, 1),
            "Ø calculé (mm)": round(r.diametre_calcule_mm),
            "DN retenu (mm)": r.dn_mm,
            "Q pleine section (l/s)": None if r.q_pleine_section_m3_s is None else round(1000 * r.q_pleine_section_m3_s, 1),
            "Qp / Qps (%)": None if r.taux_remplissage is None else round(100 * r.taux_remplissage),
            "V pleine section (m/s)": None if r.vitesse_pleine_section_m_s is None else round(r.vitesse_pleine_section_m_s, 2),
            "V à Qp (m/s)": None if r.vitesse_qp_m_s is None else round(r.vitesse_qp_m_s, 2),
            "Statut": r.statut,
        }
        for r in rt
    ]
)
st.dataframe(tableau, hide_index=True)
st.download_button(
    "Télécharger les résultats (CSV)",
    data=tableau.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
    file_name="resultats_reseau.csv",
    mime="text/csv",
)

if nb_alertes:
    with st.expander(f"Points à vérifier ({nb_alertes} tronçon(s))", expanded=True):
        for r in rt:
            for a in r.avertissements:
                st.warning(f"**{r.nom}** : {a}")

libelle_mat = {m.code: m.libelle for m in mats}
st.session_state["resultat_reseau"] = {
    "contexte": contexte_projet(),
    "parametres": {
        "duree_reference_min": duree_ref, "diametre_min_mm": dmin,
        "vitesse_min_m_s": vmin, "vitesse_max_m_s": vmax,
    },
    "entrees": [
        {
            "nom": t.nom, "regard_amont": t.regard_amont, "regard_aval": t.regard_aval,
            "longueur_m": t.longueur_m, "pente_pct": 100 * t.pente_m_m, "aire_propre_m2": t.aire_propre_m2,
            "cr_propre": t.cr_propre, "materiau": libelle_mat.get(t.materiau, t.materiau),
            "dn_impose_mm": t.dn_impose_mm,
        }
        for t in troncons
    ],
    "resultats": [
        {
            "nom": r.nom, "aire_cumulee_ha": r.aire_cumulee_ha, "cr_equivalent": r.cr_equivalent,
            "qp_l_s": 1000 * r.qp_m3_s, "diametre_calcule_mm": r.diametre_calcule_mm, "dn_mm": r.dn_mm,
            "q_pleine_section_l_s": None if r.q_pleine_section_m3_s is None else 1000 * r.q_pleine_section_m3_s,
            "taux_pct": None if r.taux_remplissage is None else 100 * r.taux_remplissage,
            "vitesse_pleine_section_m_s": r.vitesse_pleine_section_m_s,
            "vitesse_qp_m_s": r.vitesse_qp_m_s, "statut": r.statut,
        }
        for r in rt
    ],
    "avertissements": [(r.nom, a) for r in rt for a in r.avertissements],
    "exutoires": list(resultat.exutoires),
}

with st.expander("Méthode et hypothèses"):
    st.markdown(
        """
if projet.troncons:
    st.divider()
    st.subheader("📤 Exporter le réseau")

    # Préparation du CSV (avec point-virgule ';' et encodage UTF-8 BOM pour ouverture directe dans Excel)
    buf = io.StringIO()
    colonnes = [
        "nom", "regard_amont", "regard_aval", "longueur_m", "pente_m_m",
        "aire_propre_m2", "cr_propre", "materiau", "dn_impose_mm",
        "cote_tn_amont_m", "cote_tn_aval_m", "cote_radier_amont_m",
    ]
    writer = csv.DictWriter(buf, fieldnames=colonnes, delimiter=";")
    writer.writeheader()
    for t in projet.troncons:
        # Remplace les valeurs None par des cellules vides
        ligne = {k: ("" if v is None else v) for k, v in t.vers_dict().items()}
        writer.writerow(ligne)

    csv_export = buf.getvalue().encode("utf-8-sig")
    json_export = json.dumps([t.vers_dict() for t in projet.troncons], ensure_ascii=False, indent=2)

    col_csv, col_json, _ = st.columns([1, 1, 2])
    with col_csv:
        st.download_button(
            label="📊 Exporter en CSV (Excel)",
            data=csv_export,
            file_name="reseau_ep.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with col_json:
        st.download_button(
            label="🗂️ Exporter en JSON",
            data=json_export,
            file_name="reseau_ep.json",
            mime="application/json",
            use_container_width=True,
        )

- **Débits** : méthode superficielle de Caquot (IT 77-284). Chaque tronçon forme un bassin élémentaire
  (aire propre, pente et longueur du tronçon). Les bassins amont sont assemblés **en parallèle**
  (A = ΣA ; C pondéré par les aires ; I pondérée par les débits ; L du cheminement le plus long),
  puis **en série** avec le bassin propre du tronçon (I = [ΣL / Σ(L/√I)]² ; L = ΣL).
- **Longueur** : à saisir comme celle du plus long cheminement hydraulique du bassin (ruissellement de surface compris) ;
  une longueur trop courte donne un bassin « ramassé » et majore le débit (coefficient d'allongement m).
- **Prudence** : le débit d'un tronçon n'est jamais inférieur à celui de ses tronçons amont.
- **Diamètre** : plus petit diamètre normalisé dont la capacité **à pleine section** (Manning-Strickler)
  atteint Qp, avec un diamètre minimal ; il ne diminue pas vers l'aval.
- **Vitesses** : seuils d'autocurage et d'érosion paramétrables, appliqués à pleine section.
- **Limites** : réseau ramifié uniquement (pas de maille ni de divergence) ; pas de remous ni de
  mise en charge calculée ; le DN est assimilé au diamètre intérieur (vérifier les diamètres
  intérieurs réels des tuyaux PVC, PEHD, fonte) ; cotes et profondeurs non encore traitées.
- Les formules d'assemblage et les seuils sont à **valider** sur un dossier de référence avant usage réel.
"""
    )
