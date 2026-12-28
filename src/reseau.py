"""Dimensionnement d'un réseau d'eaux pluviales ramifié.

Débits : méthode superficielle de Caquot (IT 77-284) avec assemblage des bassins
élémentaires en série et en parallèle.
Canalisations : capacité à pleine section par Manning-Strickler,
    Q = Ks x S x R^(2/3) x sqrt(I),   Q_ps = 0,3117 x Ks x D^(8/3) x sqrt(I)  (cercle plein).

Règle de prudence : le débit d'un tronçon n'est jamais inférieur à celui de ses tronçons amont.

Convention : la surface propre d'un tronçon se raccorde à son regard amont ; le bassin
équivalent d'un tronçon = (parallèle des bassins amont) en série avec son bassin propre.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from .hydrologie import TableMontana, debit_caquot, debit_rationnel_m3_s, intensite_mm_h
from .modeles import Materiau, Troncon

DIAMETRES_NOMINAUX_MM = (
    160, 200, 250, 300, 400, 500, 600, 800, 1000, 1200, 1500, 1800, 2000
)
COEFF_CERCLE = math.pi / 4 * 4 ** (-2 / 3)  # = 0,3117
THETA_QMAX = 2 * math.acos(1 - 2 * 0.938)  # remplissage ~93,8 % : débit maximal en section partielle


class ErreurReseau(ValueError):
    """Erreur de topologie ou de données du réseau."""


# --------------------------------------------------------------------------
# Assemblage de bassins élémentaires (IT 77-284)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class BassinEq:
    aire_m2: float
    cr: float
    pente_m_m: float
    longueur_m: float
    qp_m3_s: float = 0.0


def _cr_pondere(bassins: list[BassinEq]) -> float:
    a = sum(b.aire_m2 for b in bassins)
    return sum(b.cr * b.aire_m2 for b in bassins) / a if a > 0 else 0.0


def assemblage_serie(bassins: list[BassinEq]) -> BassinEq:
    """Série : A = ΣA ; C = ΣCA/ΣA ; I = [ΣL / Σ(L/√I)]² ; L = ΣL."""
    longueur = sum(b.longueur_m for b in bassins)
    somme = sum(b.longueur_m / math.sqrt(b.pente_m_m) for b in bassins)
    return BassinEq(
        aire_m2=sum(b.aire_m2 for b in bassins),
        cr=_cr_pondere(bassins),
        pente_m_m=(longueur / somme) ** 2,
        longueur_m=longueur,
    )


def assemblage_parallele(bassins: list[BassinEq]) -> BassinEq:
    """Parallèle : A = ΣA ; C = ΣCA/ΣA ; I = ΣI·Qp/ΣQp ; L = L du bassin de temps le plus long.

    Le bassin « le plus long » est celui qui maximise L/√I (indicateur du temps de parcours).
    M = L/√A est ensuite calculé avec l'aire totale.
    """
    somme_q = sum(b.qp_m3_s for b in bassins)
    if somme_q > 0:
        pente = sum(b.pente_m_m * b.qp_m3_s for b in bassins) / somme_q
    else:
        pente = sum(b.pente_m_m for b in bassins) / len(bassins)
    plus_long = max(bassins, key=lambda b: b.longueur_m / math.sqrt(b.pente_m_m))
    return BassinEq(
        aire_m2=sum(b.aire_m2 for b in bassins),
        cr=_cr_pondere(bassins),
        pente_m_m=pente,
        longueur_m=plus_long.longueur_m,
    )


# --------------------------------------------------------------------------
# Hydraulique des canalisations circulaires
# --------------------------------------------------------------------------
def capacite_pleine_section_m3_s(diametre_m: float, ks: float, pente_m_m: float) -> float:
    return COEFF_CERCLE * ks * diametre_m ** (8 / 3) * math.sqrt(pente_m_m)


def diametre_theorique_m(q_m3_s: float, ks: float, pente_m_m: float) -> float:
    """Plus petit diamètre dont la capacité à pleine section vaut Q."""
    if q_m3_s <= 0:
        return 0.0
    return (q_m3_s / (COEFF_CERCLE * ks * math.sqrt(pente_m_m))) ** (3 / 8)


def vitesse_pleine_section_m_s(diametre_m: float, ks: float, pente_m_m: float) -> float:
    return capacite_pleine_section_m3_s(diametre_m, ks, pente_m_m) / (math.pi * diametre_m**2 / 4)


def ecoulement_partiel(
    q_m3_s: float, diametre_m: float, ks: float, pente_m_m: float
) -> tuple[float, float] | None:
    """(hauteur relative y/D, vitesse m/s) pour un débit donné, ou None si Q dépasse le débit max.

    Section circulaire partiellement remplie, angle au centre θ :
        A = D²/8 (θ - sin θ),  P = D θ / 2,  Q = Ks A R^(2/3) √I.
    """

    def geom(theta: float) -> tuple[float, float]:
        aire = diametre_m**2 / 8 * (theta - math.sin(theta))
        rayon = aire / (diametre_m * theta / 2)
        return aire, ks * aire * rayon ** (2 / 3) * math.sqrt(pente_m_m)

    if q_m3_s <= 0:
        return 0.0, 0.0
    if q_m3_s > geom(THETA_QMAX)[1]:
        return None
    bas, haut = 1e-9, THETA_QMAX
    for _ in range(100):
        milieu = (bas + haut) / 2
        if geom(milieu)[1] < q_m3_s:
            bas = milieu
        else:
            haut = milieu
    theta = (bas + haut) / 2
    aire, _ = geom(theta)
    return (1 - math.cos(theta / 2)) / 2, q_m3_s / aire


# --------------------------------------------------------------------------
# Topologie
# --------------------------------------------------------------------------
def analyser_topologie(troncons: list[Troncon]) -> tuple[list[int], dict[int, list[int]]]:
    """Ordre de calcul (amont -> aval) et tronçons amont immédiats de chaque tronçon."""
    noms = [t.nom.strip() for t in troncons]
    if any(n == "" for n in noms):
        raise ErreurReseau("Chaque tronçon doit avoir un nom.")
    doublons = {n for n in noms if noms.count(n) > 1}
    if doublons:
        raise ErreurReseau(f"Noms de tronçons en double : {', '.join(sorted(doublons))}.")

    amonts: dict[str, int] = {}
    for i, t in enumerate(troncons):
        if t.regard_amont.strip() == "" or t.regard_aval.strip() == "":
            raise ErreurReseau(f"Tronçon '{t.nom}' : regards amont et aval à renseigner.")
        if t.regard_amont == t.regard_aval:
            raise ErreurReseau(f"Tronçon '{t.nom}' : regard amont et aval identiques.")
        if t.regard_amont in amonts:
            autre = troncons[amonts[t.regard_amont]].nom
            raise ErreurReseau(
                f"Les tronçons '{autre}' et '{t.nom}' partent du même regard '{t.regard_amont}' : "
                "les réseaux divergents ne sont pas pris en charge (réseau ramifié uniquement)."
            )
        amonts[t.regard_amont] = i

    ups: dict[int, list[int]] = {
        j: [i for i, u in enumerate(troncons) if u.regard_aval == t.regard_amont]
        for j, t in enumerate(troncons)
    }
    restants = {j: len(v) for j, v in ups.items()}
    file = [j for j, n in restants.items() if n == 0]
    ordre: list[int] = []
    while file:
        j = file.pop(0)
        ordre.append(j)
        for k, v in ups.items():
            if j in v:
                restants[k] -= 1
                if restants[k] == 0:
                    file.append(k)
    if len(ordre) != len(troncons):
        raise ErreurReseau("Le réseau contient une boucle (cycle) : vérifier les regards amont/aval.")
    return ordre, ups


# --------------------------------------------------------------------------
# Calcul du réseau
# --------------------------------------------------------------------------
@dataclass
class ParametresReseau:
    poste: str
    periode_retour_ans: int
    duree_reference_min: float = 30.0  # sélection de la plage de Montana pour Caquot
    diametre_min_mm: float = 160.0
    vitesse_min_m_s: float = 0.6  # à pleine section (autocurage) - seuil usuel, à adapter
    vitesse_max_m_s: float = 4.0  # à pleine section - seuil usuel, à adapter
    diametres_mm: tuple[float, ...] = DIAMETRES_NOMINAUX_MM


@dataclass
class ResultatTroncon:
    nom: str
    aire_cumulee_ha: float
    cr_equivalent: float
    pente_equivalente_m_m: float
    longueur_equivalente_m: float
    coefficient_allongement: float
    qp_m3_s: float
    diametre_calcule_mm: float
    dn_mm: float | None
    q_pleine_section_m3_s: float | None
    taux_remplissage: float | None  # Qp / Q_ps
    vitesse_pleine_section_m_s: float | None
    vitesse_qp_m_s: float | None
    hauteur_relative: float | None
    avertissements: list[str] = field(default_factory=list)

    @property
    def statut(self) -> str:
        return "OK" if not self.avertissements else "À vérifier"


@dataclass
class ResultatReseau:
    troncons: list[ResultatTroncon]  # dans l'ordre de saisie
    exutoires: list[str]


def _selectionner_dn(
    t: Troncon, ks: float, qp_m3_s: float, params: "ParametresReseau", amont_dn: list[float], avert: list[str]
) -> tuple[float, float | None]:
    """(diamètre théorique en mm, DN retenu en mm ou None si hors gamme)."""
    d_calc = diametre_theorique_m(qp_m3_s, ks, t.pente_m_m) * 1000.0
    if t.dn_impose_mm is not None:
        dn: float | None = float(t.dn_impose_mm)
        if amont_dn and dn < max(amont_dn):
            avert.append("Diamètre imposé inférieur à celui d'un tronçon amont.")
        return d_calc, dn
    cible = max(d_calc, params.diametre_min_mm)
    dn = next((d for d in sorted(params.diametres_mm) if d >= cible), None)
    if dn is None:
        avert.append(
            f"Diamètre calculé ({d_calc:.0f} mm) au-delà de la gamme : ouvrage spécial (cadre, dalot) à étudier."
        )
    elif amont_dn and dn < max(amont_dn):
        dn = max(amont_dn)
        avert.append("Diamètre relevé pour ne pas diminuer vers l'aval.")
    return d_calc, dn


def calculer_reseau(
    troncons: list[Troncon],
    materiaux: list[Materiau],
    table: TableMontana,
    params: ParametresReseau,
) -> ResultatReseau:
    if not troncons:
        raise ErreurReseau("Aucun tronçon à calculer.")
    ks_par_code = {m.code: m.ks for m in materiaux}
    for t in troncons:
        if t.materiau not in ks_par_code:
            raise ErreurReseau(f"Tronçon '{t.nom}' : matériau inconnu '{t.materiau}'.")

    ordre, ups = analyser_topologie(troncons)
    coeff = table.coefficients(params.poste, params.periode_retour_ans, params.duree_reference_min)

    eq: dict[int, BassinEq] = {}
    res: dict[int, ResultatTroncon] = {}
    dn_calcule: dict[int, float | None] = {}

    for j in ordre:
        t = troncons[j]
        ks = ks_par_code[t.materiau]
        element = BassinEq(t.aire_propre_m2, t.cr_propre, t.pente_m_m, t.longueur_m)
        branches = [eq[i] for i in ups[j]]
        if branches:
            amont = branches[0] if len(branches) == 1 else assemblage_parallele(branches)
            base = assemblage_serie([amont, element])
        else:
            base = element

        avert: list[str] = []
        qp, m_allong = 0.0, 1.0
        if base.aire_m2 > 0 and base.cr > 0:
            r = debit_caquot(
                coeff.a,
                coeff.b,
                base.pente_m_m,
                base.cr,
                base.aire_m2 / 10_000.0,
                longueur_m=base.longueur_m,
            )
            qp, m_allong = r.q_m3_s, r.coefficient_allongement
            avert.extend(f"Caquot : {a}" for a in r.avertissements)
            m_forme = base.longueur_m / math.sqrt(base.aire_m2)
            if m_forme < 1.0:
                avert.append(
                    f"Bassin très ramassé (M = L/√A = {m_forme:.2f}) : correction d'allongement m = {m_allong:.2f}. "
                    "Vérifier que la longueur saisie est celle du plus long cheminement hydraulique "
                    "(ruissellement de surface compris), pas seulement celle de la canalisation."
                )
        # Plancher : un tronçon aval ne peut pas transporter moins que ses tronçons amont
        # (Caquot peut donner une valeur plus faible quand on allonge le cheminement).
        q_amont_max = max((res[i].qp_m3_s for i in ups[j]), default=0.0)
        if qp < q_amont_max - 1e-12:
            qp = q_amont_max
            avert.append("Débit relevé au débit du tronçon amont (la méthode de Caquot donnait une valeur inférieure).")
        eq[j] = replace(base, qp_m3_s=qp)

        # --- choix du diamètre
        amont_dn = [dn_calcule[i] for i in ups[j] if dn_calcule.get(i)]
        d_calc, dn = _selectionner_dn(t, ks, qp, params, amont_dn, avert)
        dn_calcule[j] = dn

        # --- vérifications hydrauliques
        q_ps = v_ps = taux = v_qp = h_rel = None
        if dn is not None:
            d_m = dn / 1000.0
            q_ps = capacite_pleine_section_m3_s(d_m, ks, t.pente_m_m)
            v_ps = vitesse_pleine_section_m_s(d_m, ks, t.pente_m_m)
            taux = qp / q_ps if q_ps > 0 else None
            if qp > q_ps + 1e-12:
                avert.append("Capacité à pleine section insuffisante pour le débit de pointe.")
            part = ecoulement_partiel(qp, d_m, ks, t.pente_m_m)
            if part is None:
                avert.append("Mise en charge : débit supérieur au débit maximal en section partielle.")
            else:
                h_rel, v_qp = part
            if v_ps < params.vitesse_min_m_s:
                avert.append(
                    f"Vitesse à pleine section {v_ps:.2f} m/s < {params.vitesse_min_m_s:.2f} m/s (autocurage)."
                )
            if v_ps > params.vitesse_max_m_s:
                avert.append(
                    f"Vitesse à pleine section {v_ps:.2f} m/s > {params.vitesse_max_m_s:.2f} m/s (érosion, chute à prévoir)."
                )

        res[j] = ResultatTroncon(
            nom=t.nom,
            aire_cumulee_ha=base.aire_m2 / 10_000.0,
            cr_equivalent=base.cr,
            pente_equivalente_m_m=base.pente_m_m,
            longueur_equivalente_m=base.longueur_m,
            coefficient_allongement=m_allong,
            qp_m3_s=qp,
            diametre_calcule_mm=d_calc,
            dn_mm=dn,
            q_pleine_section_m3_s=q_ps,
            taux_remplissage=taux,
            vitesse_pleine_section_m_s=v_ps,
            vitesse_qp_m_s=v_qp,
            hauteur_relative=h_rel,
            avertissements=avert,
        )

    aval_utilises = {t.regard_amont for t in troncons}
    exutoires = [t.nom for t in troncons if t.regard_aval not in aval_utilises]
    return ResultatReseau(troncons=[res[j] for j in range(len(troncons))], exutoires=exutoires)


# --------------------------------------------------------------------------
# Méthode rationnelle (vérification / comparaison)
# --------------------------------------------------------------------------
@dataclass
class ResultatTronconRationnelle:
    nom: str
    aire_cumulee_ha: float
    surface_active_m2: float
    tc_min: float  # durée de pluie retenue (temps de concentration à l'entrée du tronçon)
    intensite_mm_h: float
    qp_m3_s: float
    diametre_calcule_mm: float
    dn_mm: float | None
    q_pleine_section_m3_s: float | None
    vitesse_pleine_section_m_s: float | None
    temps_parcours_min: float
    avertissements: list[str] = field(default_factory=list)


def calculer_reseau_rationnelle(
    troncons: list[Troncon],
    materiaux: list[Materiau],
    table: TableMontana,
    params: ParametresReseau,
    t_entree_min: float = 5.0,
) -> list[ResultatTronconRationnelle]:
    """Dimensionnement par la méthode rationnelle : Q = Sa x i(tc), tc cumulé le long du cheminement le plus long.

    - Sa : surface active cumulée (somme Cr x aire) des bassins amont et propre ;
    - tc d'entrée d'un tronçon = max(temps d'entrée du bassin, temps de sortie des tronçons amont) ;
    - temps de parcours d'un tronçon = L / vitesse à pleine section du DN retenu ;
    - débit jamais inférieur à celui des tronçons amont (prudence).
    Résultats dans l'ordre de saisie.
    """
    if not troncons:
        raise ErreurReseau("Aucun tronçon à calculer.")
    if t_entree_min <= 0:
        raise ErreurReseau("Le temps d'entrée doit être strictement positif.")
    ks_par_code = {m.code: m.ks for m in materiaux}
    for t in troncons:
        if t.materiau not in ks_par_code:
            raise ErreurReseau(f"Tronçon '{t.nom}' : matériau inconnu '{t.materiau}'.")

    ordre, ups = analyser_topologie(troncons)
    d_min, d_max = table.plage_durees(params.poste, params.periode_retour_ans)

    res: dict[int, ResultatTronconRationnelle] = {}
    tc_sortie: dict[int, float] = {}
    dn_retenu: dict[int, float | None] = {}

    for j in ordre:
        t = troncons[j]
        ks = ks_par_code[t.materiau]
        avert: list[str] = []
        sa = t.aire_propre_m2 * t.cr_propre + sum(res[i].surface_active_m2 for i in ups[j])
        aire_ha = (t.aire_propre_m2 + sum(res[i].aire_cumulee_ha * 10_000.0 for i in ups[j])) / 10_000.0
        tc_in = max([t_entree_min] + [tc_sortie[i] for i in ups[j]])
        if tc_in > d_max:
            avert.append(f"Durée {tc_in:.0f} min au-delà de la plage de Montana ({d_max:.0f} min) : valeur plafonnée.")
        duree = min(max(tc_in, d_min), d_max)
        c = table.coefficients(params.poste, params.periode_retour_ans, duree)
        intensite = intensite_mm_h(c.a, c.b, duree)
        qp = debit_rationnel_m3_s(sa, intensite)
        q_amont_max = max((res[i].qp_m3_s for i in ups[j]), default=0.0)
        if qp < q_amont_max - 1e-12:
            qp = q_amont_max
            avert.append("Débit relevé au débit du tronçon amont.")

        amont_dn = [dn_retenu[i] for i in ups[j] if dn_retenu.get(i)]
        d_calc, dn = _selectionner_dn(t, ks, qp, params, amont_dn, avert)
        dn_retenu[j] = dn
        d_m = (dn if dn is not None else max(d_calc, params.diametre_min_mm)) / 1000.0
        q_ps = capacite_pleine_section_m3_s(d_m, ks, t.pente_m_m) if dn is not None else None
        v_ps = vitesse_pleine_section_m_s(d_m, ks, t.pente_m_m)
        if q_ps is not None and qp > q_ps + 1e-12:
            avert.append("Capacité à pleine section insuffisante pour le débit de pointe.")
        parcours = t.longueur_m / v_ps / 60.0
        tc_sortie[j] = tc_in + parcours
        res[j] = ResultatTronconRationnelle(
            nom=t.nom, aire_cumulee_ha=aire_ha, surface_active_m2=sa, tc_min=tc_in, intensite_mm_h=intensite,
            qp_m3_s=qp, diametre_calcule_mm=d_calc, dn_mm=dn, q_pleine_section_m3_s=q_ps,
            vitesse_pleine_section_m_s=v_ps, temps_parcours_min=parcours, avertissements=avert,
        )
    return [res[j] for j in range(len(troncons))]
