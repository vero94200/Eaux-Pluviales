"""Ouvrages de gestion des eaux pluviales : bassin de rétention (méthode des pluies).

Méthode des pluies (courbe enveloppe), débit de sortie constant :
    V(t) = h(t) x Sa / 1000  -  Q_sortie x t x 60 / 1000        [m³]
avec h(t) = a t^(1-b) (Montana, mm), Sa surface active (m²), Q_sortie (l/s), t (min).
Le volume utile est le maximum de V(t) sur la plage de durées couverte par Montana.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .hydrologie import TableMontana, hauteur_pluie_mm

G = 9.81  # m/s²


@dataclass(frozen=True)
class PointCourbe:
    duree_min: float
    hauteur_pluie_mm: float
    volume_entrant_m3: float
    volume_sortant_m3: float

    @property
    def volume_a_stocker_m3(self) -> float:
        return self.volume_entrant_m3 - self.volume_sortant_m3


@dataclass
class ResultatPluies:
    volume_utile_m3: float
    duree_critique_min: float
    q_sortie_l_s: float
    vidange_h: float | None  # None si le débit de sortie est nul
    courbe: list[PointCourbe] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)


def volume_methode_des_pluies(
    surface_active_m2: float,
    q_sortie_l_s: float,
    table: TableMontana,
    poste: str,
    periode_retour_ans: int,
    pas_min: float = 1.0,
) -> ResultatPluies:
    """Volume utile d'un bassin de rétention par la méthode des pluies."""
    if surface_active_m2 <= 0:
        raise ValueError("La surface active doit être strictement positive.")
    if q_sortie_l_s < 0:
        raise ValueError("Le débit de sortie ne peut pas être négatif.")
    if pas_min <= 0:
        raise ValueError("Le pas de durée doit être strictement positif.")

    d_min, d_max = table.plage_durees(poste, periode_retour_ans)

    courbe: list[PointCourbe] = []
    t = d_min
    while t <= d_max + 1e-9:
        c = table.coefficients(poste, periode_retour_ans, t)
        h = hauteur_pluie_mm(c.a, c.b, t)
        courbe.append(
            PointCourbe(
                duree_min=t,
                hauteur_pluie_mm=h,
                volume_entrant_m3=h * surface_active_m2 / 1000.0,
                volume_sortant_m3=q_sortie_l_s * t * 60.0 / 1000.0,
            )
        )
        t += pas_min

    critique = max(courbe, key=lambda p: p.volume_a_stocker_m3)
    volume = max(critique.volume_a_stocker_m3, 0.0)

    avert: list[str] = []
    if volume == 0:
        avert.append("Le débit de sortie dépasse le débit entrant : aucun stockage nécessaire.")
    if q_sortie_l_s == 0:
        avert.append(
            "Débit de sortie nul : le volume est celui de la plus longue durée de Montana "
            "et ne se vide pas. Vérifier la vidange (infiltration ou régulation)."
        )
    elif critique.duree_min >= d_max - pas_min:
        avert.append(
            "La durée critique est en butée de la plage de Montana : le volume peut être "
            "sous-estimé (étendre la plage de coefficients)."
        )

    vidange = None if q_sortie_l_s == 0 else volume * 1000.0 / q_sortie_l_s / 3600.0
    return ResultatPluies(
        volume_utile_m3=volume,
        duree_critique_min=critique.duree_min,
        q_sortie_l_s=q_sortie_l_s,
        vidange_h=vidange,
        courbe=courbe,
        avertissements=avert,
    )


# --------------------------------------------------------------------------
# Ouvrage de régulation : orifice
# --------------------------------------------------------------------------
def diametre_orifice_m(q_l_s: float, charge_m: float, coefficient_debit: float = 0.6) -> float:
    """Diamètre d'un orifice circulaire : Q = mu x (pi d²/4) x sqrt(2 g H).

    charge_m : hauteur d'eau au-dessus de l'axe de l'orifice, bassin plein.
    Calé sur la charge maximale, le débit est limité à Q_fuite au plus haut niveau.
    """
    if q_l_s <= 0 or charge_m <= 0:
        raise ValueError("Le débit et la charge doivent être strictement positifs.")
    q = q_l_s / 1000.0
    surface = q / (coefficient_debit * math.sqrt(2 * G * charge_m))
    return math.sqrt(4 * surface / math.pi)


def debit_orifice_l_s(diametre_m: float, charge_m: float, coefficient_debit: float = 0.6) -> float:
    surface = math.pi * diametre_m**2 / 4
    return 1000.0 * coefficient_debit * surface * math.sqrt(2 * G * charge_m)


# --------------------------------------------------------------------------
# Géométrie : bassin à ciel ouvert en tronc de pyramide rectangulaire
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class GeometrieBassin:
    longueur_fond_m: float
    largeur_fond_m: float
    longueur_miroir_m: float
    largeur_miroir_m: float

    @property
    def surface_fond_m2(self) -> float:
        return self.longueur_fond_m * self.largeur_fond_m

    @property
    def surface_miroir_m2(self) -> float:
        return self.longueur_miroir_m * self.largeur_miroir_m


def volume_tronc_pyramide(s_fond_m2: float, s_miroir_m2: float, hauteur_m: float) -> float:
    return hauteur_m / 3.0 * (s_fond_m2 + s_miroir_m2 + math.sqrt(s_fond_m2 * s_miroir_m2))


def geometrie_bassin(
    volume_m3: float, hauteur_m: float, talus_h_pour_1v: float, rapport_longueur_largeur: float = 1.0
) -> GeometrieBassin:
    """Dimensions d'un bassin rectangulaire à talus pour contenir `volume_m3` sur `hauteur_m`.

    talus_h_pour_1v : pente des talus (ex. 3 pour 3H/1V) ; rapport L/l du fond >= 1.
    """
    if volume_m3 <= 0 or hauteur_m <= 0:
        raise ValueError("Le volume et la hauteur doivent être strictement positifs.")
    if talus_h_pour_1v < 0 or rapport_longueur_largeur < 1:
        raise ValueError("Talus >= 0 et rapport L/l >= 1.")

    debord = 2 * talus_h_pour_1v * hauteur_m

    def volume_pour(largeur_fond: float) -> float:
        lf = rapport_longueur_largeur * largeur_fond
        return volume_tronc_pyramide(lf * largeur_fond, (lf + debord) * (largeur_fond + debord), hauteur_m)

    if volume_pour(0.0) > volume_m3:
        raise ValueError(
            "Hauteur utile trop grande pour ce volume avec ces talus : "
            "réduire la hauteur ou adoucir les talus."
        )
    bas, haut = 0.0, 1.0
    while volume_pour(haut) < volume_m3:
        haut *= 2
    for _ in range(80):
        milieu = (bas + haut) / 2
        if volume_pour(milieu) < volume_m3:
            bas = milieu
        else:
            haut = milieu
    lf_largeur = (bas + haut) / 2
    lf_longueur = rapport_longueur_largeur * lf_largeur
    return GeometrieBassin(
        longueur_fond_m=lf_longueur,
        largeur_fond_m=lf_largeur,
        longueur_miroir_m=lf_longueur + debord,
        largeur_miroir_m=lf_largeur + debord,
    )


# --------------------------------------------------------------------------
# Ouvrages d'infiltration : tranchées drainantes, structures réservoir
# --------------------------------------------------------------------------
K_MIN_UTILE_MM_H = 3.6  # = 1e-6 m/s : en deçà, l'infiltration est peu efficace
K_MAX_USUEL_MM_H = 36_000.0  # = 1e-2 m/s : au-delà, sol très filtrant (vulnérabilité de la nappe)
DISTANCE_NAPPE_MIN_M = 1.0  # seuil usuel entre le fond de l'ouvrage et la nappe


@dataclass
class ResultatInfiltration:
    volume_necessaire_m3: float
    volume_utile_m3: float
    duree_critique_min: float
    q_infiltration_l_s: float
    q_fuite_l_s: float
    vidange_h: float | None
    avertissements: list[str] = field(default_factory=list)

    @property
    def conforme(self) -> bool:
        return self.volume_utile_m3 + 1e-9 >= self.volume_necessaire_m3

    @property
    def taux_utilisation(self) -> float:
        return self.volume_necessaire_m3 / self.volume_utile_m3 if self.volume_utile_m3 > 0 else math.inf


def debit_infiltration_l_s(k_mm_h: float, surface_m2: float, coeff_securite: float = 1.0) -> float:
    """Q = (K / coefficient de sécurité) x S, avec K en mm/h, S en m² -> Q en l/s.

    1 mm/h = 1/3 600 000 m/s ; 1 m³/s = 1000 l/s.
    """
    if k_mm_h < 0 or surface_m2 < 0:
        raise ValueError("K et la surface d'infiltration doivent être positifs.")
    if coeff_securite < 1:
        raise ValueError("Le coefficient de sécurité doit être supérieur ou égal à 1.")
    return (k_mm_h / coeff_securite) / 3_600_000.0 * surface_m2 * 1000.0


def avertissements_sol(k_mm_h: float, distance_nappe_m: float | None = None) -> list[str]:
    avert: list[str] = []
    if k_mm_h < K_MIN_UTILE_MM_H:
        avert.append(
            f"K = {k_mm_h:.1f} mm/h (< {K_MIN_UTILE_MM_H} mm/h, soit 1e-6 m/s) : sol peu perméable, "
            "infiltration peu efficace ; prévoir un exutoire de fuite régulé."
        )
    if k_mm_h > K_MAX_USUEL_MM_H:
        avert.append(
            "Sol très perméable (> 1e-2 m/s) : vérifier la vulnérabilité de la nappe et le traitement "
            "des eaux avant infiltration."
        )
    if distance_nappe_m is not None and distance_nappe_m < DISTANCE_NAPPE_MIN_M:
        avert.append(
            f"Distance fond-nappe {distance_nappe_m:.2f} m < {DISTANCE_NAPPE_MIN_M:.1f} m (seuil usuel) : "
            "risque de remontée de nappe et de pollution."
        )
    return avert


def _validation_infiltration(sa: float, porosite: float) -> None:
    if sa <= 0:
        raise ValueError("La surface active raccordée doit être strictement positive.")
    if not 0 < porosite <= 1:
        raise ValueError("La porosité doit être comprise entre 0 (exclu) et 1.")


def verifier_ouvrage_infiltration(
    surface_active_m2: float,
    volume_utile_m3: float,
    surface_infiltration_m2: float,
    k_mm_h: float,
    coeff_securite: float,
    q_fuite_l_s: float,
    table: TableMontana,
    poste: str,
    periode_retour_ans: int,
    distance_nappe_m: float | None = None,
) -> ResultatInfiltration:
    """Vérifie qu'un ouvrage de volume utile donné stocke la pluie de projet.

    Débit de sortie = infiltration (K/cs x S_fond) + débit de fuite aval, supposé constant.
    """
    q_inf = debit_infiltration_l_s(k_mm_h, surface_infiltration_m2, coeff_securite)
    if q_fuite_l_s < 0:
        raise ValueError("Le débit de fuite ne peut pas être négatif.")
    r = volume_methode_des_pluies(
        surface_active_m2, q_inf + q_fuite_l_s, table, poste, periode_retour_ans
    )
    avert = avertissements_sol(k_mm_h, distance_nappe_m)
    avert.extend(r.avertissements)
    if r.vidange_h is not None and r.vidange_h > 48:
        avert.append("Vidange supérieure à 48 h : vérifier la durée maximale admise par la doctrine locale.")
    if r.vidange_h is None:
        avert.append("Aucun débit de sortie : l'ouvrage ne se vide pas.")
    return ResultatInfiltration(
        volume_necessaire_m3=r.volume_utile_m3,
        volume_utile_m3=volume_utile_m3,
        duree_critique_min=r.duree_critique_min,
        q_infiltration_l_s=q_inf,
        q_fuite_l_s=q_fuite_l_s,
        vidange_h=r.vidange_h,
        avertissements=avert,
    )


def _courbe_entrante(
    surface_active_m2: float, table: TableMontana, poste: str, periode_retour_ans: int, pas_min: float = 1.0
) -> list[tuple[float, float]]:
    """Couples (durée en min, volume de pluie reçu en m³) sur la plage de Montana."""
    d_min, d_max = table.plage_durees(poste, periode_retour_ans)
    courbe, t = [], d_min
    while t <= d_max + 1e-9:
        c = table.coefficients(poste, periode_retour_ans, t)
        courbe.append((t, hauteur_pluie_mm(c.a, c.b, t) * surface_active_m2 / 1000.0))
        t += pas_min
    return courbe


def _volume_max(courbe: list[tuple[float, float]], q_l_s: float) -> float:
    return max(0.0, max(e - q_l_s * t * 60.0 / 1000.0 for t, e in courbe))


def longueur_tranchee_requise(
    surface_active_m2: float,
    largeur_m: float,
    hauteur_m: float,
    porosite: float,
    k_mm_h: float,
    coeff_securite: float,
    q_fuite_l_s: float,
    table: TableMontana,
    poste: str,
    periode_retour_ans: int,
) -> float:
    """Longueur minimale d'une tranchée (infiltration par le fond) stockant la pluie de projet.

    V_utile(L) = n l h L croît avec L ; V_nécessaire(L) décroît (l'infiltration croît avec L).
    La longueur requise est la racine de leur différence (bissection).
    """
    _validation_infiltration(surface_active_m2, porosite)
    if largeur_m <= 0 or hauteur_m <= 0:
        raise ValueError("La largeur et la hauteur doivent être strictement positives.")
    courbe = _courbe_entrante(surface_active_m2, table, poste, periode_retour_ans)
    q_par_metre = debit_infiltration_l_s(k_mm_h, largeur_m, coeff_securite)

    def manque(longueur: float) -> float:
        return porosite * largeur_m * hauteur_m * longueur - _volume_max(
            courbe, q_fuite_l_s + q_par_metre * longueur
        )

    if _volume_max(courbe, q_fuite_l_s) <= 0:
        return 0.0
    bas, haut = 0.0, 1.0
    while manque(haut) < 0:
        haut *= 2
        if haut > 1e6:
            raise ValueError("Aucune longueur raisonnable ne convient : revoir les hypothèses.")
    for _ in range(100):
        milieu = (bas + haut) / 2
        if manque(milieu) < 0:
            bas = milieu
        else:
            haut = milieu
    return haut


def epaisseur_structure_requise(
    surface_voirie_m2: float,
    apport_exterieur_m2: float,
    cr_surface: float,
    porosite: float,
    k_mm_h: float,
    coeff_securite: float,
    q_fuite_l_s: float,
    table: TableMontana,
    poste: str,
    periode_retour_ans: int,
) -> float:
    """Épaisseur de structure réservoir (m) sous une voirie de surface S.

    L'infiltration se fait sur toute la surface S (indépendante de l'épaisseur) : le volume
    nécessaire se calcule directement, puis e = V / (S x n).
    Surface active = cr_surface x S + apport extérieur (m² actifs).
    """
    if surface_voirie_m2 <= 0:
        raise ValueError("La surface de voirie doit être strictement positive.")
    if apport_exterieur_m2 < 0 or not 0 <= cr_surface <= 1:
        raise ValueError("Apport extérieur >= 0 et Cr de la surface entre 0 et 1.")
    sa = cr_surface * surface_voirie_m2 + apport_exterieur_m2
    _validation_infiltration(sa, porosite)
    q_inf = debit_infiltration_l_s(k_mm_h, surface_voirie_m2, coeff_securite)
    courbe = _courbe_entrante(sa, table, poste, periode_retour_ans)
    volume = _volume_max(courbe, q_fuite_l_s + q_inf)
    return volume / (surface_voirie_m2 * porosite)
