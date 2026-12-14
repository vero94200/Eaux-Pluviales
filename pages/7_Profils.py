import pandas as pd
import streamlit as st

from src.profils import (
    ErreurProfil, ParametresProfil, calculer_profils, chemin_le_plus_long, chemins_vers_exutoire,
    profil_en_long_png, troncons_sans_cotes,
)
from ui_commun import barre_laterale, contexte_projet, projet_courant

st.set_page_config(page_title="Profils en long", page_icon="📈", layout="wide")
barre_laterale()
projet = projet_courant()

st.title("📈 Profils en long")
st.write(
    "Cotes de terrain naturel (TN) à chaque extrémité de tronçon ; les cotes de radier sont **calées automatiquement** "
    "(tête : couverture minimale ; aval d'un regard : calage en clé), sauf si vous imposez un radier amont."
)

if not projet.troncons:
    st.info("Définissez d'abord les tronçons (page **Réseau**).")
    st.stop()

# ---------------- Diamètres issus du calcul du réseau ----------------
reseau = st.session_state.get("resultat_reseau")
noms = [t.nom for t in projet.troncons]
if reseau is None:
    st.info("Calculez d'abord le réseau (page **Réseau**) : les profils utilisent les diamètres retenus.")
    st.stop()
if reseau["contexte"].get("signature_reseau") != projet.signature_reseau():
    st.warning("Les tronçons ont changé depuis le dernier calcul : rouvrez la page **Réseau** pour recalculer les diamètres.")
    st.stop()
dn_mm = {r["nom"]: (r["dn_mm"] or r["diametre_calcule_mm"]) for r in reseau["resultats"]}

# ---------------- Paramètres ----------------
with st.expander("Paramètres", expanded=False):
    a, b, c = st.columns(3)
    couv = a.number_input("Couverture minimale (m)", min_value=0.0, value=0.80, step=0.05,
                          help="Mesurée entre le terrain et la clé intérieure. Valeur usuelle à adapter (sous chaussée, sous espace vert, charge).")
    pmax = b.number_input("Profondeur maximale du radier (m)", min_value=0.5, value=4.0, step=0.5)
    chute = c.number_input("Chute maximale sans dispositif (m)", min_value=0.0, value=0.50, step=0.05,
                           help="Au-delà, un regard de chute ou un calage différent est à prévoir.")
    avec_exutoire = st.checkbox("Renseigner le niveau du milieu récepteur (exutoire)")
    cote_exutoire = st.number_input("Cote du milieu récepteur (m NGF)", value=0.0, step=0.1) if avec_exutoire else None
params = ParametresProfil(couverture_min_m=couv, profondeur_max_m=pmax, chute_max_m=chute, cote_exutoire_m=cote_exutoire)

# ---------------- Saisie des cotes ----------------
COL_TN_AM, COL_TN_AV, COL_RAD = "TN amont (m NGF)", "TN aval (m NGF)", "Radier amont imposé (m NGF, optionnel)"
version = st.session_state.get("version_editeur", 0)

col_btn_ex, col_btn_mod, _ = st.columns([1.3, 1.3, 2])
with col_btn_ex:
    if st.button("🪄 Générer des cotes TN d'exemple", use_container_width=True):
        tn_courant = 50.00
        for t in projet.troncons:
            t.cote_tn_amont_m = round(tn_courant, 2)
            tn_courant -= t.pente_m_m * t.longueur_m
            t.cote_tn_aval_m = round(tn_courant, 2)
            t.cote_radier_amont_m = None
        st.session_state["version_editeur"] = version + 1
        st.rerun()

with col_btn_mod:
    regards_uniques = list(dict.fromkeys([t.regard_amont for t in projet.troncons] + [t.regard_aval for t in projet.troncons]))
    lignes_modele = ["regard;cote_tn"] + [f"{r};" for r in regards_uniques]
    st.download_button(
        label="📄 Modèle CSV des regards",
        data="\n".join(lignes_modele).encode("utf-8-sig"),
        file_name="modele_cotes_tn_regards.csv",
        mime="text/csv",
        use_container_width=True,
    )

with st.expander("📥 Importer les cotes TN par regard (CSV)", expanded=False):
    st.caption("Format attendu : deux colonnes `regard` et `cote_tn` (ex: `R1;50.25`).")
    fichier_tn = st.file_uploader("Fichier CSV des cotes TN", type="csv", key="upload_tn_regards", label_visibility="collapsed")
    if fichier_tn is not None:
        try:
            df_tn = pd.read_csv(fichier_tn, sep=None, engine="python")
            cotes_par_regard = {
                str(row["regard"]).strip(): float(str(row["cote_tn"]).replace(",", "."))
                for _, row in df_tn.iterrows()
                if pd.notna(row.get("regard")) and pd.notna(row.get("cote_tn")) and str(row.get("cote_tn")).strip() != ""
            }
            for t in projet.troncons:
                if t.regard_amont in cotes_par_regard:
                    t.cote_tn_amont_m = cotes_par_regard[t.regard_amont]
                if t.regard_aval in cotes_par_regard:
                    t.cote_tn_aval_m = cotes_par_regard[t.regard_aval]
            st.success(f"Cotes TN prêtes à partir de {len(cotes_par_regard)} regard(s).")
            if st.button("✅ Appliquer ces cotes"):
                st.session_state["version_editeur"] = version + 1
                st.rerun()
        except Exception as e:
            st.error(f"Erreur de lecture du fichier : {e}")

cle_init = f"df_init_cotes_{version}_{'|'.join(noms)}"
if cle_init not in st.session_state:
    st.session_state[cle_init] = pd.DataFrame(
        {
            "Tronçon": noms,
            "Regard amont": [t.regard_amont for t in projet.troncons],
            "Regard aval": [t.regard_aval for t in projet.troncons],
            COL_TN_AM: [t.cote_tn_amont_m for t in projet.troncons],
            COL_TN_AV: [t.cote_tn_aval_m for t in projet.troncons],
            COL_RAD: [t.cote_radier_amont_m for t in projet.troncons],
        }
    )
fmt_cote = st.column_config.NumberColumn(format="%.2f", step=0.05)

edite = st.data_editor(
    st.session_state[cle_init],
    hide_index=True,
    num_rows="fixed",
    disabled=["Tronçon", "Regard amont", "Regard aval"],
    key=f"editeur_cotes_{version}_{'|'.join(noms)}",
    column_config={COL_TN_AM: fmt_cote, COL_TN_AV: fmt_cote, COL_RAD: fmt_cote},
)
for t, (_, ligne) in zip(projet.troncons, edite.iterrows()):
    t.cote_tn_amont_m = None if pd.isna(ligne[COL_TN_AM]) else float(ligne[COL_TN_AM])
    t.cote_tn_aval_m = None if pd.isna(ligne[COL_TN_AV]) else float(ligne[COL_TN_AV])
    t.cote_radier_amont_m = None if pd.isna(ligne[COL_RAD]) else float(ligne[COL_RAD])

manquants = troncons_sans_cotes(projet.troncons)
if manquants:
    st.info("Renseignez les cotes de terrain amont et aval de : " + ", ".join(manquants) + ".")
    st.stop()

# ---------------- Calcul ----------------
try:
    resultats = calculer_profils(projet.troncons, dn_mm, params)
except ErreurProfil as e:
    st.error(str(e))
    st.stop()

st.subheader("Résultats")
nb_alertes = sum(1 for r in resultats if r.avertissements)
m1, m2, m3 = st.columns(3)
m1.metric("À vérifier", f"{nb_alertes} / {len(resultats)} tronçon(s)")
m2.metric("Profondeur maximale du radier", f"{max(max(r.profondeur_amont_m, r.profondeur_aval_m) for r in resultats):.2f} m")
m3.metric("Couverture minimale", f"{min(min(r.couverture_amont_m, r.couverture_aval_m) for r in resultats):.2f} m")

tableau = pd.DataFrame(
    [
        {
            "Tronçon": r.nom,
            "TN amont": round(r.tn_amont_m, 2), "TN aval": round(r.tn_aval_m, 2),
            "Radier amont": round(r.radier_amont_m, 2), "Radier aval": round(r.radier_aval_m, 2),
            "Prof. amont": round(r.profondeur_amont_m, 2), "Prof. aval": round(r.profondeur_aval_m, 2),
            "Couv. amont": round(r.couverture_amont_m, 2), "Couv. aval": round(r.couverture_aval_m, 2),
            "Chute au regard aval": None if r.chute_aval_m is None else round(r.chute_aval_m, 2),
            "Statut": r.statut,
        }
        for r in resultats
    ]
).loc[:, lambda d: ~d.columns.duplicated()]

st.dataframe(tableau, hide_index=True)
st.download_button(
    "📊 Télécharger le tableau des cotes (CSV)",
    data=tableau.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
    file_name="profil_en_long_cotes.csv",
    mime="text/csv",
)
st.caption("Cotes en m NGF ; profondeur = TN − radier ; couverture = TN − clé (radier + DN) ; DN assimilé au diamètre intérieur.")

if nb_alertes:
    with st.expander(f"Points à vérifier ({nb_alertes} tronçon(s))", expanded=True):
        for r in resultats:
            for a in r.avertissements:
                st.warning(f"**{r.nom}** : {a}")

# ---------------- Profil en long ----------------
st.subheader("Profil en long")
chemins = chemins_vers_exutoire(projet.troncons)
plus_long = chemin_le_plus_long(projet.troncons)
tetes = list(chemins)
tete = st.selectbox(
    "Cheminement (tronçon de tête)", tetes, index=tetes.index(plus_long) if plus_long in tetes else 0,
    format_func=lambda n: f"{n}  →  " + " → ".join(chemins[n][1:]) if len(chemins[n]) > 1 else n,
)
titre = f"{projet.nom} : profil en long depuis {tete}"
png = profil_en_long_png(projet.troncons, resultats, tete, titre)
st.image(png)
st.download_button("Télécharger le profil (PNG)", data=png, file_name=f"profil_{tete}.png", mime="image/png")

images = [(f"Cheminement le plus long (depuis {plus_long})",
           png if tete == plus_long else profil_en_long_png(projet.troncons, resultats, plus_long,
                                                          f"{projet.nom} : profil en long depuis {plus_long}"))]
if tete != plus_long:
    images.append((f"Cheminement depuis {tete}", png))

st.session_state["resultat_profils"] = {
    "contexte": contexte_projet(),
    "parametres": {
        "couverture_min_m": couv, "profondeur_max_m": pmax, "chute_max_m": chute, "cote_exutoire_m": cote_exutoire,
    },
    "lignes": [
        {
            "nom": r.nom, "tn_amont_m": r.tn_amont_m, "tn_aval_m": r.tn_aval_m,
            "radier_amont_m": r.radier_amont_m, "radier_aval_m": r.radier_aval_m,
            "radier_impose": r.radier_amont_impose, "dn_mm": 1000 * r.dn_m,
            "profondeur_amont_m": r.profondeur_amont_m, "profondeur_aval_m": r.profondeur_aval_m,
            "couverture_amont_m": r.couverture_amont_m, "couverture_aval_m": r.couverture_aval_m,
            "chute_aval_m": r.chute_aval_m, "statut": r.statut,
        }
        for r in resultats
    ],
    "avertissements": [(r.nom, a) for r in resultats for a in r.avertissements],
    "images": images,
}

with st.expander("Méthode et hypothèses"):
    st.markdown(
        "- **Radier aval** = radier amont − pente × longueur (la pente est celle saisie dans la page Réseau).\n"
        "- **Tronçon de tête** : radier amont calé pour respecter la couverture minimale sous le terrain à l'amont.\n"
        "- **Aval d'un regard** : radier amont calé pour que la **clé** du tronçon aval soit au niveau de la clé la plus basse des tronçons amont (calage en clé ; la chute est alors égale à la différence de diamètres pour le tronçon le plus bas).\n"
        "- **Radier imposé** : si vous en saisissez un, il est conservé et la clé est contrôlée ; un radier amont conseillé est proposé en cas de clé trop haute.\n"
        "- **Contrôles** : couverture minimale, profondeur maximale, chute au regard, niveau du milieu récepteur.\n"
        "- **Limites** : DN assimilé au diamètre intérieur (épaisseur de paroi et lit de pose non comptés) ; pas de calcul de remous ; pas de croisement avec d'autres réseaux ni de pente de terrain intermédiaire entre regards."
    )
