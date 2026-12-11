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
