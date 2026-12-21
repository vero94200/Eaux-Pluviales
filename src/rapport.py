"""Génération de la note de calcul (PDF) et du classeur Excel.

Aucune dépendance à Streamlit : tout part d'un objet DonneesRapport.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date
from xml.sax.saxutils import escape

from .hydrologie import CoeffMontana
from .modeles import Projet

AVERTISSEMENT_FICTIF = (
    "COEFFICIENTS DE MONTANA FICTIFS : document d'essai, sans valeur technique ni réglementaire."
)
MENTION_RESPONSABILITE = (
    "Cette note est produite par un outil d'aide au calcul. Les hypothèses, les formules et les résultats "
    "doivent être vérifiés et validés par une personne compétente, qui en conserve la responsabilité."
)


@dataclass
class DonneesRapport:
    projet: Projet
    coefficients_montana: list[CoeffMontana]
    montana_fictif: bool
    operation: str = ""
    maitre_ouvrage: str = ""
    redacteur: str = ""
    indice: str = "A"
    date_edition: str = field(default_factory=lambda: date.today().strftime("%d/%m/%Y"))
    bassin: dict | None = None
    reseau: dict | None = None
    tranchee: dict | None = None
    voirie: dict | None = None
    profils: dict | None = None
    comparaison: dict | None = None

    @property
    def debit_fuite_autorise_l_s(self) -> float:
        return self.projet.debit_fuite_autorise_l_s


CLES_CONTEXTE_BASE = ("poste", "periode_retour_ans")
CLES_CONTEXTE_BASSIN = CLES_CONTEXTE_BASE + ("surface_active_m2", "debit_fuite_l_s_ha")
CLES_CONTEXTE_RESEAU = CLES_CONTEXTE_BASE + ("signature_reseau",)
CLES_CONTEXTE_PROFILS = CLES_CONTEXTE_RESEAU + ("signature_cotes",)


def ecarts_contexte(contexte_calcul: dict, contexte_actuel: dict, cles: tuple[str, ...]) -> list[str]:
    """Clés dont la valeur a changé depuis le calcul : le résultat est alors périmé."""
    return [c for c in cles if contexte_calcul.get(c) != contexte_actuel.get(c)]


# --------------------------------------------------------------------------
# Utilitaires de mise en forme
# --------------------------------------------------------------------------
def fmt(x, nd: int = 1, unite: str = "") -> str:
    """Nombre au format français ; '—' si absent."""
    if x is None:
        return "—"
    s = f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")
    return f"{s} {unite}".strip()


_REMPLACEMENTS_PDF = {
    "Σ": "somme ", "√": "racine ", "≥": ">=", "≤": "<=", "−": "-", "≈": "env. ", "→": "->",
    "μ": "mu", "θ": "theta", "×": "x", "\u202f": " ", "\u00a0": " ", "—": "-", "·": "-",
}


def pdf_texte(s: str) -> str:
    """Remplace les caractères hors du jeu Latin-1 / WinAnsi (non rendus par les polices PDF de base)."""
    for a, b in _REMPLACEMENTS_PDF.items():
        s = s.replace(a, b)
    return s.encode("cp1252", errors="replace").decode("cp1252")


def _statut_conformite(ok: bool) -> str:
    return "Conforme" if ok else "Insuffisant"


# --------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------
def generer_pdf(d: DonneesRapport) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    normal = ParagraphStyle("n", parent=styles["BodyText"], fontSize=9, leading=12)
    petit = ParagraphStyle("p", parent=normal, fontSize=7.5, leading=9.5)
    cellule = ParagraphStyle("c", parent=normal, fontSize=7.5, leading=9)
    titre = ParagraphStyle("t", parent=styles["Title"], fontSize=18, spaceAfter=6)
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontSize=13, spaceBefore=12, spaceAfter=6,
                        textColor=colors.HexColor("#1F4E79"))
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=10.5, spaceBefore=8, spaceAfter=4)
    alerte = ParagraphStyle("a", parent=normal, textColor=colors.HexColor("#B00020"), fontName="Helvetica-Bold")

    def P(texte: str, style=normal) -> Paragraph:
        return Paragraph(escape(pdf_texte(str(texte))), style)

    def tableau(entetes, lignes, largeurs=None):
        data = [[P(e, cellule) for e in entetes]]
        for l in lignes:
            data.append([P(c, cellule) for c in l])
        t = Table(data, colWidths=largeurs, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE6F1")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#8A8A8A")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        return t

    def cle_valeur(paires, largeurs=(5.5 * cm, 11.5 * cm)):
        t = Table([[P(k, cellule), P(v, cellule)] for k, v in paires], colWidths=largeurs)
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#8A8A8A")),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F2F2F2")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    p = d.projet
    el: list = []

    # ---- couverture
    el.append(P("Note de calcul : gestion des eaux pluviales", titre))
    if d.montana_fictif:
        el.append(P(AVERTISSEMENT_FICTIF, alerte))
        el.append(Spacer(1, 6))
    el.append(cle_valeur([
        ("Opération", d.operation or p.nom),
        ("Chantier / projet", p.nom),
        ("Maître d'ouvrage", d.maitre_ouvrage or "—"),
        ("Rédacteur", d.redacteur or "—"),
        ("Date d'édition / indice", f"{d.date_edition} - indice {d.indice}"),
        ("Cadre", "Méthode réglementaire simplifiée - Pays de la Loire (SDAGE Loire-Bretagne)"),
    ]))
    el.append(Spacer(1, 6))
    el.append(P(MENTION_RESPONSABILITE, petit))

    # ---- 1. données générales
    el.append(P("1. Données générales et hypothèses", h1))
    el.append(P("1.1 Pluie de projet", h2))
    el.append(cle_valeur([
        ("Poste pluviométrique", p.poste_meteo),
        ("Période de retour", f"{p.periode_retour_ans} ans"),
        ("Loi de Montana", "h(t) = a x t^(1-b) [h en mm, t en min] ; intensité i(t) = 60 x a x t^(-b) [mm/h]"),
    ]))
    if d.coefficients_montana:
        el.append(Spacer(1, 4))
        el.append(tableau(
            ["Durée min (min)", "Durée max (min)", "a", "b", "Période de référence", "Source"],
            [[fmt(c.duree_min_min, 0), fmt(c.duree_max_min, 0), fmt(c.a, 3), fmt(c.b, 3),
              c.periode_reference or "—", c.source or "—"] for c in d.coefficients_montana],
            largeurs=[2.3 * cm, 2.3 * cm, 1.6 * cm, 1.6 * cm, 3 * cm, 6.2 * cm],
        ))

    el.append(P("1.2 Débit de fuite", h2))
    el.append(P(
        f"Débit de fuite spécifique retenu : {fmt(p.debit_fuite_l_s_ha, 2)} l/s/ha "
        f"(valeur par défaut du SDAGE Loire-Bretagne 2022-2027, disposition 3D-2, pour une pluie décennale ; "
        f"à confirmer au regard du SAGE, du PLU/PLUi et de la police de l'eau). "
        f"Débit de fuite autorisé pour le projet : {fmt(p.debit_fuite_autorise_l_s, 2)} l/s "
        f"sur {fmt(p.aire_totale_ha, 3)} ha."
    ))

    el.append(P("1.3 Surfaces", h2))
    if p.surfaces:
        lignes = [[s.nom, fmt(s.aire_m2, 0), fmt(s.cr, 2), fmt(s.surface_active_m2, 0)] for s in p.surfaces]
        lignes.append(["Total", fmt(p.aire_totale_m2, 0), fmt(p.cr_moyen, 2), fmt(p.surface_active_m2, 0)])
        el.append(tableau(["Surface", "Aire (m²)", "Cr", "Surface active (m²)"], lignes,
                          largeurs=[8 * cm, 3 * cm, 2.5 * cm, 3.5 * cm]))
    else:
        el.append(P("Aucune surface renseignée."))
    el.append(P("Surface active : Sa = somme (Cr x aire).", petit))

    n = 2
    # ---- bassin
    if d.bassin:
        b = d.bassin
        el.append(P(f"{n}. Bassin de rétention", h1)); n += 1
        el.append(P(
            "Méthode des pluies : V(t) = h(t) x Sa / 1000 - Q x t x 60 / 1000 ; le volume utile est le maximum de V(t). "
            "Débit de sortie constant."
        ))
        el.append(cle_valeur([
            ("Surface active", fmt(b["contexte"]["surface_active_m2"], 0, "m²")),
            ("Débit de fuite retenu", fmt(b["q_fuite_l_s"], 2, "l/s")),
            ("Débit d'infiltration", fmt(b["q_infiltration_l_s"], 2, "l/s")),
            ("Débit de sortie total", fmt(b["q_sortie_l_s"], 2, "l/s")),
            ("Volume utile", fmt(b["volume_utile_m3"], 1, "m³")),
            ("Durée critique", f"{fmt(b['duree_critique_min'], 0)} min"),
            ("Temps de vidange", fmt(b["vidange_h"], 1, "h")),
            ("Volume spécifique", fmt(b["volume_specifique_m3_ha"], 0, "m³/ha actif")),
        ]))
        g = b.get("geometrie")
        if g:
            el.append(P("Géométrie (bassin à ciel ouvert, tronc de pyramide)", h2))
            el.append(cle_valeur([
                ("Hauteur utile / talus / rapport L/l", f"{fmt(g['hauteur_m'], 2)} m / {fmt(g['talus_h_pour_1v'], 1)} H pour 1 V / {fmt(g['rapport_l_l'], 1)}"),
                ("Fond", f"{fmt(g['fond_m'][0], 1)} x {fmt(g['fond_m'][1], 1)} m"),
                ("Miroir (niveau plein)", f"{fmt(g['miroir_m'][0], 1)} x {fmt(g['miroir_m'][1], 1)} m"),
                ("Surface au miroir", fmt(g["surface_miroir_m2"], 0, "m²")),
            ]))
        o = b.get("orifice")
        if o:
            el.append(P("Ouvrage de régulation (orifice)", h2))
            el.append(P(
                f"Q = mu x S x racine(2 g H), mu = 0,6. Charge maximale {fmt(o['charge_m'], 2)} m "
                f"au-dessus de l'axe : diamètre calculé {fmt(o['diametre_mm'], 0)} mm."
            ))
        for a in b.get("avertissements", []):
            el.append(P(f"Point de vigilance : {a}", petit))

    # ---- réseau
    if d.reseau:
        r = d.reseau
        el.append(P(f"{n}. Réseau de canalisations", h1)); n += 1
        el.append(P(
            "Débits : méthode superficielle de Caquot (IT 77-284), assemblage des bassins élémentaires en série et en "
            "parallèle. Diamètres : capacité à pleine section par Manning-Strickler, Q = Ks x S x R^(2/3) x racine(I)."
        ))
        prm = r["parametres"]
        el.append(P(
            f"Paramètres : durée de référence Montana {fmt(prm['duree_reference_min'], 0)} min ; diamètre minimal "
            f"{fmt(prm['diametre_min_mm'], 0)} mm ; vitesse à pleine section entre {fmt(prm['vitesse_min_m_s'], 2)} et "
            f"{fmt(prm['vitesse_max_m_s'], 2)} m/s.", petit))
        el.append(P("Données d'entrée", h2))
        el.append(tableau(
            ["Tronçon", "Amont", "Aval", "L (m)", "Pente (%)", "Bassin versant propre (m²)", "Cr", "Matériau", "DN imposé"],
            [[e["nom"], e["regard_amont"], e["regard_aval"], fmt(e["longueur_m"], 1), fmt(e["pente_pct"], 2),
              fmt(e["aire_propre_m2"], 0), fmt(e["cr_propre"], 2), e["materiau"], fmt(e["dn_impose_mm"], 0)]
             for e in r["entrees"]],
            largeurs=[1.8 * cm, 1.7 * cm, 1.7 * cm, 1.5 * cm, 1.6 * cm, 2.4 * cm, 1.2 * cm, 3.4 * cm, 1.7 * cm],
        ))
        el.append(P("Résultats", h2))
        el.append(tableau(
            ["Tronçon", "Aire cumulée (ha)", "Cr éq.", "Qp (l/s)", "Ø calculé (mm)", "DN retenu (mm)", "Statut"],
            [[x["nom"], fmt(x["aire_cumulee_ha"], 3), fmt(x["cr_equivalent"], 2), fmt(x["qp_l_s"], 1),
              fmt(x["diametre_calcule_mm"], 0), fmt(x["dn_mm"], 0), x["statut"]] for x in r["resultats"]],
            largeurs=[2.2 * cm, 2.8 * cm, 1.8 * cm, 2.2 * cm, 2.6 * cm, 2.6 * cm, 2.8 * cm],
        ))
        el.append(Spacer(1, 4))
        el.append(tableau(
            ["Tronçon", "Q pleine section (l/s)", "Qp / Qps (%)", "V pleine section (m/s)", "V à Qp (m/s)"],
            [[x["nom"], fmt(x["q_pleine_section_l_s"], 1), fmt(x["taux_pct"], 0),
              fmt(x["vitesse_pleine_section_m_s"], 2), fmt(x["vitesse_qp_m_s"], 2)] for x in r["resultats"]],
            largeurs=[2.2 * cm, 3.6 * cm, 3 * cm, 3.8 * cm, 3.4 * cm],
        ))
        if r["avertissements"]:
            el.append(P("Points de vigilance", h2))
            for nom, a in r["avertissements"]:
                el.append(P(f"{nom} : {a}", petit))

    # ---- comparaison Caquot / rationnelle
    if d.comparaison:
        cp = d.comparaison
        el.append(P(f"{n}. Comparaison des méthodes (Caquot / rationnelle)", h1)); n += 1
        prm = cp["parametres"]
        el.append(P(
            "Méthode rationnelle : Q = Sa x i(tc), Sa = somme (Cr x aire) cumulée ; tc d'un tronçon = max(temps d'entrée, "
            "temps de sortie des tronçons amont) ; temps de parcours = L / vitesse à pleine section ; intensité lue sur la loi de Montana.", normal))
        el.append(P(
            f"Paramètres : temps d'entrée {fmt(prm['t_entree_min'], 1)} min ; durée de référence Caquot "
            f"{fmt(prm['duree_reference_min'], 0)} min ; seuil d'écart notable {fmt(prm['seuil_ecart_pct'], 0)} %.", petit))
        el.append(Spacer(1, 4))
        el.append(tableau(
            ["Tronçon", "Aire cumulée (ha)", "Qp Caquot (l/s)", "tc (min)", "i (mm/h)", "Qp rationnelle (l/s)",
             "Écart (%)", "DN Caquot", "DN rationnelle", "Q rat. / capacité DN Caquot (%)", "Statut"],
            [[x["nom"], fmt(x["aire_cumulee_ha"], 3), fmt(x["qp_caquot_l_s"], 1), fmt(x["tc_min"], 1),
              fmt(x["intensite_mm_h"], 1), fmt(x["qp_rationnelle_l_s"], 1), fmt(x["ecart_pct"], 0),
              fmt(x["dn_caquot_mm"], 0), fmt(x["dn_rationnelle_mm"], 0), fmt(x["taux_dn_caquot_pct"], 0), x["statut"]]
             for x in cp["lignes"]],
            largeurs=[1.3 * cm, 1.6 * cm, 1.6 * cm, 1.2 * cm, 1.3 * cm, 1.8 * cm, 1.2 * cm, 1.4 * cm, 1.6 * cm, 2.6 * cm, 1.4 * cm],
        ))
        el.append(Spacer(1, 3))
        el.append(P(
            "Un écart entre méthodes n'indique pas laquelle est juste : il invite à vérifier les données et à retenir, sous la "
            "responsabilité du concepteur, le débit le plus défavorable ou la méthode prescrite par le maître d'ouvrage.", petit))
        if cp["avertissements"]:
            el.append(P("Points de vigilance", h2))
            for nom, a in cp["avertissements"]:
                el.append(P(f"{nom} : {a}", petit))

    # ---- profils en long
    if d.profils:
        pr = d.profils
        el.append(P(f"{n}. Profils en long", h1)); n += 1
        prm = pr["parametres"]
        el.append(P(
            "Cotes en m NGF. Radier aval = radier amont - pente x longueur. Tête de réseau : radier amont calé sur la "
            "couverture minimale ; aval d'un regard : calage en clé sur le tronçon amont le plus bas, sauf radier imposé. "
            "Couverture mesurée à la clé intérieure (DN assimilé au diamètre intérieur).", normal))
        el.append(P(
            f"Paramètres : couverture minimale {fmt(prm['couverture_min_m'], 2)} m ; profondeur maximale "
            f"{fmt(prm['profondeur_max_m'], 2)} m ; chute maximale {fmt(prm['chute_max_m'], 2)} m ; milieu récepteur "
            + (fmt(prm['cote_exutoire_m'], 2, "m NGF") if prm.get("cote_exutoire_m") is not None else "non renseigné") + ".", petit))
        el.append(Spacer(1, 4))
        el.append(tableau(
            ["Tronçon", "DN (mm)", "TN amont", "TN aval", "Radier amont", "Radier aval", "Prof. amont", "Prof. aval",
             "Couv. amont", "Couv. aval", "Chute aval"],
            [[x["nom"], fmt(x["dn_mm"], 0), fmt(x["tn_amont_m"], 2), fmt(x["tn_aval_m"], 2),
              fmt(x["radier_amont_m"], 2) + (" (imposé)" if x["radier_impose"] else ""), fmt(x["radier_aval_m"], 2),
              fmt(x["profondeur_amont_m"], 2), fmt(x["profondeur_aval_m"], 2), fmt(x["couverture_amont_m"], 2),
              fmt(x["couverture_aval_m"], 2), fmt(x["chute_aval_m"], 2)] for x in pr["lignes"]],
            largeurs=[1.4 * cm, 1.1 * cm, 1.4 * cm, 1.4 * cm, 2.1 * cm, 1.5 * cm, 1.4 * cm, 1.4 * cm, 1.5 * cm, 1.5 * cm, 1.4 * cm],
        ))
        for titre_img, png in pr.get("images", []):
            el.append(Spacer(1, 6))
            el.append(P(titre_img, h2))
            el.append(Image(io.BytesIO(png), width=17 * cm, height=17 * cm * 4.6 / 10))
        if pr["avertissements"]:
            el.append(P("Points de vigilance", h2))
            for nom, a in pr["avertissements"]:
                el.append(P(f"{nom} : {a}", petit))

    # ---- infiltration
    for cle, titre_s in (("tranchee", "Tranchée drainante"), ("voirie", "Voirie à structure réservoir")):
        o = getattr(d, cle)
        if not o:
            continue
        el.append(P(f"{n}. {titre_s}", h1)); n += 1
        sol = o["sol"]
        el.append(P(
            "Méthode des pluies, débit de sortie constant = infiltration (K / coefficient de sécurité x surface du fond) "
            "+ débit de fuite aval. Infiltration par le fond uniquement."
        ))
        paires = [
            ("K mesuré / coefficient de sécurité",
             f"{fmt(sol['k_mm_h'], 1, 'mm/h')} / {fmt(sol['coeff_securite'], 1)} "
             f"(K de calcul {fmt(sol['k_mm_h'] / sol['coeff_securite'], 1, 'mm/h')})"),
            ("Débit de fuite aval", fmt(sol["q_fuite_l_s"], 2, "l/s")),
            ("Distance fond - nappe", fmt(sol["distance_nappe_m"], 2, "m") if sol.get("distance_nappe_m") else "non renseignée"),
        ]
        if cle == "tranchee":
            paires += [
                ("Surface active raccordée", fmt(o["surface_active_m2"], 0, "m²")),
                ("Largeur x hauteur, porosité", f"{fmt(o['largeur_m'], 2)} x {fmt(o['hauteur_m'], 2)} m, n = {fmt(o['porosite'], 2)}"),
                ("Longueur requise / retenue", f"{fmt(o['longueur_requise_m'], 1)} m / {fmt(o['longueur_retenue_m'], 1)} m"),
            ]
        else:
            paires += [
                ("Surface de voirie, apport extérieur", f"{fmt(o['surface_m2'], 0, 'm²')}, {fmt(o['apport_exterieur_m2'], 0, 'm² actifs')}"),
                ("Cr de la surface, porosité", f"{fmt(o['cr_surface'], 2)}, n = {fmt(o['porosite'], 2)}"),
                ("Épaisseur requise / retenue", f"{fmt(o['epaisseur_requise_cm'], 0)} cm / {fmt(o['epaisseur_retenue_cm'], 0)} cm"),
            ]
        paires += [
            ("Volume nécessaire / utile", f"{fmt(o['volume_necessaire_m3'], 1)} m³ / {fmt(o['volume_utile_m3'], 1)} m³"),
            ("Durée critique", f"{fmt(o['duree_critique_min'], 0)} min"),
            ("Débit d'infiltration", fmt(o["q_infiltration_l_s"], 2, "l/s")),
            ("Temps de vidange", fmt(o["vidange_h"], 1, "h")),
            ("Conclusion", _statut_conformite(o["conforme"])),
        ]
        el.append(cle_valeur(paires))
        for a in o.get("avertissements", []):
            el.append(P(f"Point de vigilance : {a}", petit))

    # ---- limites
    el.append(P(f"{n}. Limites et points à vérifier", h1))
    for ligne in [
        "Les coefficients de Montana doivent provenir des valeurs officielles Météo-France du poste retenu.",
        "Les coefficients de ruissellement, de Strickler, les porosités, les seuils de vitesse et les coefficients de sécurité sont des valeurs usuelles à confirmer selon les prescriptions du maître d'ouvrage.",
        "La méthode de Caquot (assemblages série et parallèle) doit être validée sur un dossier de référence avant usage.",
        "Non traités : remous, mise en charge calculée, profils en long et profondeurs, infiltration par les parois, qualité des eaux, surverses de sécurité.",
        "Les seuils de la loi sur l'eau (rubrique 2.1.5.0) et la doctrine locale (SAGE, PLU/PLUi, police de l'eau) restent à vérifier.",
    ]:
        el.append(P("- " + ligne, normal))

    # ---- pied de page
    def decor(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(2 * cm, 1.2 * cm, pdf_texte(f"{d.operation or p.nom} - Note de calcul EP - indice {d.indice} - {d.date_edition}"))
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
        if d.montana_fictif:
            canvas.setFillColor(colors.HexColor("#B00020"))
            canvas.setFont("Helvetica-Bold", 8)
            canvas.drawCentredString(A4[0] / 2, A4[1] - 1.1 * cm, pdf_texte("DOCUMENT D'ESSAI - COEFFICIENTS DE MONTANA FICTIFS"))
        canvas.restoreState()

    tampon = io.BytesIO()
    SimpleDocTemplate(
        tampon, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=2 * cm,
        title=pdf_texte(f"Note de calcul EP - {d.operation or p.nom}"), author=pdf_texte(d.redacteur or ""),
    ).build(el, onFirstPage=decor, onLaterPages=decor)
    return tampon.getvalue()


# --------------------------------------------------------------------------
# Excel
# --------------------------------------------------------------------------
def generer_excel(d: DonneesRapport) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    entete = PatternFill("solid", fgColor="DCE6F1")
    gras = Font(bold=True)
    rouge = Font(bold=True, color="B00020")

    wb = Workbook()

    def feuille(titre: str):
        ws = wb.create_sheet(titre)
        return ws

    def ecrire_entete(ws, ligne: int, colonnes: list[str]):
        for j, c in enumerate(colonnes, start=1):
            cell = ws.cell(row=ligne, column=j, value=c)
            cell.font, cell.fill = gras, entete
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    def largeurs(ws, valeurs: list[int]):
        for j, w in enumerate(valeurs, start=1):
            ws.column_dimensions[get_column_letter(j)].width = w

    p = d.projet

    # ---- Synthèse
    ws = wb.active
    ws.title = "Synthèse"
    ligne = 1
    ws.cell(row=ligne, column=1, value="Note de calcul : gestion des eaux pluviales").font = Font(bold=True, size=14)
    ligne += 1
    if d.montana_fictif:
        ws.cell(row=ligne, column=1, value=AVERTISSEMENT_FICTIF).font = rouge
        ligne += 1
    ligne += 1
    for k, v in [
        ("Opération", d.operation or p.nom), ("Chantier / projet", p.nom), ("Maître d'ouvrage", d.maitre_ouvrage),
        ("Rédacteur", d.redacteur), ("Date d'édition", d.date_edition), ("Indice", d.indice),
        ("Poste pluviométrique", p.poste_meteo), ("Période de retour (ans)", p.periode_retour_ans),
        ("Débit de fuite spécifique (l/s/ha)", p.debit_fuite_l_s_ha),
        ("Aire totale (m²)", p.aire_totale_m2), ("Surface active (m²)", p.surface_active_m2),
        ("Cr moyen", p.cr_moyen), ("Débit de fuite autorisé (l/s)", p.debit_fuite_autorise_l_s),
    ]:
        ws.cell(row=ligne, column=1, value=k).font = gras
        ws.cell(row=ligne, column=2, value=v)
        ligne += 1
    ligne += 1
    ws.cell(row=ligne, column=1, value=MENTION_RESPONSABILITE)
    largeurs(ws, [38, 40])

    # ---- Pluie
    ws = feuille("Pluie (Montana)")
    ecrire_entete(ws, 1, ["Durée min (min)", "Durée max (min)", "a", "b", "Période de référence", "Source"])
    for i, c in enumerate(d.coefficients_montana, start=2):
        for j, v in enumerate([c.duree_min_min, c.duree_max_min, c.a, c.b, c.periode_reference, c.source], start=1):
            ws.cell(row=i, column=j, value=v)
    ws.cell(row=len(d.coefficients_montana) + 3, column=1, value="h(t) = a * t^(1-b) [mm, t en min]")
    largeurs(ws, [16, 16, 10, 10, 22, 60])

    # ---- Surfaces (formules)
    ws = feuille("Surfaces")
    ecrire_entete(ws, 1, ["Surface", "Aire (m²)", "Cr", "Surface active (m²)"])
    for i, s in enumerate(p.surfaces, start=2):
        ws.cell(row=i, column=1, value=s.nom)
        ws.cell(row=i, column=2, value=s.aire_m2)
        ws.cell(row=i, column=3, value=s.cr)
        ws.cell(row=i, column=4, value=f"=B{i}*C{i}")
    if p.surfaces:
        fin, tot = len(p.surfaces) + 1, len(p.surfaces) + 2
        ws.cell(row=tot, column=1, value="Total").font = gras
        ws.cell(row=tot, column=2, value=f"=SUM(B2:B{fin})").font = gras
        ws.cell(row=tot, column=3, value=f"=D{tot}/B{tot}").font = gras
        ws.cell(row=tot, column=4, value=f"=SUM(D2:D{fin})").font = gras
    largeurs(ws, [34, 14, 8, 20])

    # ---- Bassin
    if d.bassin:
        b = d.bassin
        ws = feuille("Bassin")
        lignes = [
            ("Surface active (m²)", b["contexte"]["surface_active_m2"]),
            ("Débit de fuite retenu (l/s)", b["q_fuite_l_s"]),
            ("Débit d'infiltration (l/s)", b["q_infiltration_l_s"]),
            ("Débit de sortie total (l/s)", b["q_sortie_l_s"]),
            ("Volume utile (m³)", b["volume_utile_m3"]),
            ("Durée critique (min)", b["duree_critique_min"]),
            ("Temps de vidange (h)", b["vidange_h"]),
            ("Volume spécifique (m³/ha actif)", b["volume_specifique_m3_ha"]),
        ]
        g = b.get("geometrie")
        if g:
            lignes += [
                ("Hauteur utile (m)", g["hauteur_m"]), ("Talus (H pour 1 V)", g["talus_h_pour_1v"]),
                ("Fond : longueur (m)", g["fond_m"][0]), ("Fond : largeur (m)", g["fond_m"][1]),
                ("Miroir : longueur (m)", g["miroir_m"][0]), ("Miroir : largeur (m)", g["miroir_m"][1]),
                ("Surface au miroir (m²)", g["surface_miroir_m2"]),
            ]
        if b.get("orifice"):
            lignes += [("Orifice : charge (m)", b["orifice"]["charge_m"]), ("Orifice : diamètre (mm)", b["orifice"]["diametre_mm"])]
        for i, (k, v) in enumerate(lignes, start=1):
            ws.cell(row=i, column=1, value=k).font = gras
            ws.cell(row=i, column=2, value=v)
        largeurs(ws, [38, 18])

    # ---- Réseau
    if d.reseau:
        r = d.reseau
        ws = feuille("Réseau")
        cols = ["Tronçon", "Regard amont", "Regard aval", "Longueur (m)", "Pente (%)", "Bassin versant propre (m²)", "Cr propre",
                "Matériau", "DN imposé (mm)", "Aire cumulée (ha)", "Cr éq.", "Qp (l/s)", "Ø calculé (mm)",
                "DN retenu (mm)", "Q pleine section (l/s)", "Qp/Qps (%)", "V pleine section (m/s)", "V à Qp (m/s)", "Statut"]
        ecrire_entete(ws, 1, cols)
        for i, (e, x) in enumerate(zip(r["entrees"], r["resultats"]), start=2):
            valeurs = [
                e["nom"], e["regard_amont"], e["regard_aval"], e["longueur_m"], e["pente_pct"], e["aire_propre_m2"],
                e["cr_propre"], e["materiau"], e["dn_impose_mm"], x["aire_cumulee_ha"], x["cr_equivalent"], x["qp_l_s"],
                x["diametre_calcule_mm"], x["dn_mm"], x["q_pleine_section_l_s"], x["taux_pct"],
                x["vitesse_pleine_section_m_s"], x["vitesse_qp_m_s"], x["statut"],
            ]
            for j, v in enumerate(valeurs, start=1):
                ws.cell(row=i, column=j, value=v)
        if r["avertissements"]:
            base = len(r["entrees"]) + 4
            ws.cell(row=base - 1, column=1, value="Points de vigilance").font = gras
            for k, (nom, a) in enumerate(r["avertissements"]):
                ws.cell(row=base + k, column=1, value=nom)
                ws.cell(row=base + k, column=2, value=a)
        largeurs(ws, [10, 12, 12, 12, 10, 14, 10, 18, 12, 14, 8, 10, 12, 12, 16, 10, 16, 12, 12])

    # ---- Comparaison
    if d.comparaison:
        ws = feuille("Comparaison")
        cols = ["Tronçon", "Aire cumulée (ha)", "Qp Caquot (l/s)", "tc (min)", "i (mm/h)", "Qp rationnelle (l/s)", "Écart (%)",
                "DN Caquot (mm)", "DN rationnelle (mm)", "Q rationnel / capacité DN Caquot (%)", "Statut"]
        ecrire_entete(ws, 1, cols)
        for i, x in enumerate(d.comparaison["lignes"], start=2):
            for j, v in enumerate([
                x["nom"], x["aire_cumulee_ha"], x["qp_caquot_l_s"], x["tc_min"], x["intensite_mm_h"], x["qp_rationnelle_l_s"],
                x["ecart_pct"], x["dn_caquot_mm"], x["dn_rationnelle_mm"], x["taux_dn_caquot_pct"], x["statut"],
            ], start=1):
                ws.cell(row=i, column=j, value=v)
        base = len(d.comparaison["lignes"]) + 4
        if d.comparaison["avertissements"]:
            ws.cell(row=base - 1, column=1, value="Points de vigilance").font = gras
            for k, (nom, a) in enumerate(d.comparaison["avertissements"]):
                ws.cell(row=base + k, column=1, value=nom)
                ws.cell(row=base + k, column=2, value=a)
        largeurs(ws, [10, 16, 16, 10, 10, 20, 10, 14, 18, 34, 12])

    # ---- Profils
    if d.profils:
        ws = feuille("Profils")
        cols = ["Tronçon", "DN (mm)", "TN amont", "TN aval", "Radier amont", "Radier imposé", "Radier aval",
                "Profondeur amont", "Profondeur aval", "Couverture amont", "Couverture aval", "Chute au regard aval", "Statut"]
        ecrire_entete(ws, 1, cols)
        for i, x in enumerate(d.profils["lignes"], start=2):
            for j, v in enumerate([
                x["nom"], x["dn_mm"], x["tn_amont_m"], x["tn_aval_m"], x["radier_amont_m"],
                "oui" if x["radier_impose"] else "non", x["radier_aval_m"], x["profondeur_amont_m"],
                x["profondeur_aval_m"], x["couverture_amont_m"], x["couverture_aval_m"], x["chute_aval_m"], x["statut"],
            ], start=1):
                ws.cell(row=i, column=j, value=v)
        base = len(d.profils["lignes"]) + 4
        if d.profils["avertissements"]:
            ws.cell(row=base - 1, column=1, value="Points de vigilance").font = gras
            for k, (nom, a) in enumerate(d.profils["avertissements"]):
                ws.cell(row=base + k, column=1, value=nom)
                ws.cell(row=base + k, column=2, value=a)
        largeurs(ws, [10, 9, 10, 10, 13, 13, 12, 16, 15, 16, 15, 18, 12])

    # ---- Infiltration
    for cle, nom_f in (("tranchee", "Tranchée"), ("voirie", "Voirie réservoir")):
        o = getattr(d, cle)
        if not o:
            continue
        ws = feuille(nom_f)
        sol = o["sol"]
        lignes = [
            ("K mesuré (mm/h)", sol["k_mm_h"]), ("Coefficient de sécurité", sol["coeff_securite"]),
            ("Débit de fuite aval (l/s)", sol["q_fuite_l_s"]), ("Distance fond-nappe (m)", sol.get("distance_nappe_m")),
        ]
        if cle == "tranchee":
            lignes += [
                ("Surface active raccordée (m²)", o["surface_active_m2"]), ("Largeur (m)", o["largeur_m"]),
                ("Hauteur (m)", o["hauteur_m"]), ("Porosité", o["porosite"]),
                ("Longueur requise (m)", o["longueur_requise_m"]), ("Longueur retenue (m)", o["longueur_retenue_m"]),
            ]
        else:
            lignes += [
                ("Surface de voirie (m²)", o["surface_m2"]), ("Apport extérieur (m² actifs)", o["apport_exterieur_m2"]),
                ("Cr de la surface", o["cr_surface"]), ("Porosité", o["porosite"]),
                ("Épaisseur requise (cm)", o["epaisseur_requise_cm"]), ("Épaisseur retenue (cm)", o["epaisseur_retenue_cm"]),
            ]
        lignes += [
            ("Volume nécessaire (m³)", o["volume_necessaire_m3"]), ("Volume utile (m³)", o["volume_utile_m3"]),
            ("Durée critique (min)", o["duree_critique_min"]), ("Débit d'infiltration (l/s)", o["q_infiltration_l_s"]),
            ("Temps de vidange (h)", o["vidange_h"]), ("Conclusion", _statut_conformite(o["conforme"])),
        ]
        for i, (k, v) in enumerate(lignes, start=1):
            ws.cell(row=i, column=1, value=k).font = gras
            ws.cell(row=i, column=2, value=v)
        largeurs(ws, [38, 18])

    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()
