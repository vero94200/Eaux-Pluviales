"""Hydrologie : pluie de Montana, temps de concentration, débits de pointe.

Conventions (Météo-France) :
    hauteur de pluie  h(t) = a * t**(1 - b)   [h en mm, t en minutes]
    intensité moyenne i(t) = h / t = a * t**(-b)   [mm/min]

Les coefficients (a, b) dépendent du poste, de la période de retour et de la
plage de durées : ils sont lus dans data/montana.csv (à renseigner avec les
valeurs officielles Météo-France).
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

from .modeles import DATA_DIR


# --------------------------------------------------------------------------
# Pluie de Montana
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class CoeffMontana:
    poste: str
    periode_retour_ans: int
    duree_min_min: float
    duree_max_min: float
    a: float
    b: float
    periode_reference: str = ""
    source: str = ""


CONVENTION_DEFAUT = "hauteur_mm_min"
CONVENTIONS_MONTANA = {
    "hauteur_mm_min": "h(mm) = a t^(1-b), t en minutes (fiche Météo-France « formule des hauteurs »)",
    "intensite_mm_h_min": "i(mm/h) = a t^(-b), t en minutes",
    "intensite_mm_min_min": "i(mm/min) = a t^(-b), t en minutes",
    "hauteur_mm_h": "h(mm) = a t^(1-b), t en heures",
}
A_MAX_PLAUSIBLE_HAUTEUR = 100.0  # au-delà, a est presque sûrement exprimé en mm/h (convention intensité)


def convertir_a_montana(a: float, b: float, convention: str) -> float:
    """Ramène `a` à la convention interne : h(mm) = a t^(1-b), t en minutes."""
    if convention == "hauteur_mm_min" or convention == "intensite_mm_min_min":
        return a
    if convention == "intensite_mm_h_min":
        return a / 60.0
    if convention == "hauteur_mm_h":
        return a * 60.0 ** (b - 1.0)
    raise ValueError(
        f"Convention de Montana inconnue : '{convention}'. Valeurs possibles : {', '.join(CONVENTIONS_MONTANA)}."
    )


class TableMontana:
    """Table des coefficients de Montana, interrogeable par poste, T et durée."""

    def __init__(self, coeffs: list[CoeffMontana]):
        self._coeffs = list(coeffs)

    @classmethod
    def depuis_csv(cls, chemin: Path | None = None) -> "TableMontana":
        """Lit data/montana.csv.

        Colonnes : poste, periode_retour_ans, duree_min_min, duree_max_min, a, b, [convention],
        periode_reference, source. Les lignes dont a ou b est vide sont ignorées (modèle à remplir
        progressivement). La colonne `convention` (facultative) permet de saisir (a, b) tels que
        publiés : ils sont convertis vers h(mm) = a t^(1-b), t en minutes.
        """
        chemin = chemin or DATA_DIR / "montana.csv"
        coeffs: list[CoeffMontana] = []
        with open(chemin, newline="", encoding="utf-8") as f:
            for numero, l in enumerate(csv.DictReader(f), start=2):
                if not (l.get("a") or "").strip() or not (l.get("b") or "").strip():
                    continue
                convention = (l.get("convention") or "").strip() or CONVENTION_DEFAUT
                a_saisi, b = float(l["a"].replace(",", ".")), float(l["b"].replace(",", "."))
                ref = f"{chemin.name}, ligne {numero} (poste {l['poste']})"
                if not 0 < b < 1:
                    raise ValueError(f"{ref} : b doit être compris entre 0 et 1 (reçu : {b}).")
                if a_saisi <= 0:
                    raise ValueError(f"{ref} : a doit être strictement positif.")
                if convention == "hauteur_mm_min" and a_saisi > A_MAX_PLAUSIBLE_HAUTEUR:
                    raise ValueError(
                        f"{ref} : a = {a_saisi} est trop grand pour la formule des hauteurs (h = a t^(1-b), t en min). "
                        "S'il s'agit d'une intensité en mm/h (i = a t^-b), renseignez la colonne convention "
                        "avec « intensite_mm_h_min »."
                    )
                coeffs.append(
                    CoeffMontana(
                        poste=l["poste"].strip(),
                        periode_retour_ans=int(l["periode_retour_ans"]),
                        duree_min_min=float(l["duree_min_min"]),
                        duree_max_min=float(l["duree_max_min"]),
                        a=convertir_a_montana(a_saisi, b, convention),
                        b=b,
                        periode_reference=(l.get("periode_reference") or "").strip(),
                        source=(l.get("source") or "").strip(),
                    )
                )
        return cls(coeffs)

    def postes(self) -> list[str]:
        return sorted({c.poste for c in self._coeffs})

    def periodes(self, poste: str) -> list[int]:
        return sorted({c.periode_retour_ans for c in self._coeffs if c.poste == poste})

    def plage_durees(self, poste: str, periode_retour_ans: int) -> tuple[float, float]:
        """Durées minimale et maximale couvertes par les coefficients du poste."""
        c = [
            x
            for x in self._coeffs
            if x.poste == poste and x.periode_retour_ans == periode_retour_ans
        ]
        if not c:
            raise ValueError(
                f"Aucun coefficient de Montana pour le poste '{poste}' et T = {periode_retour_ans} ans."
            )
        return min(x.duree_min_min for x in c), max(x.duree_max_min for x in c)

    def lignes(self, poste: str, periode_retour_ans: int) -> list[CoeffMontana]:
        """Coefficients d'un poste et d'une période de retour, triés par durée."""
        return sorted(
            (c for c in self._coeffs if c.poste == poste and c.periode_retour_ans == periode_retour_ans),
            key=lambda c: c.duree_min_min,
        )

    def poste_fictif(self, poste: str) -> bool:
        """Vrai si les coefficients du poste sont marqués fictifs (jeu d'essai)."""
        return any(
            "FICTIF" in (c.poste + " " + c.source).upper() for c in self._coeffs if c.poste == poste
        )

    def coefficients(self, poste: str, periode_retour_ans: int, duree_min: float) -> CoeffMontana:
        """Coefficients applicables à une durée donnée.

        Si la durée est hors de toutes les plages renseignées, on retient la plage
        la plus proche (usage courant : durée plancher de 6 min).
        """
        candidats = [
            c
            for c in self._coeffs
            if c.poste == poste and c.periode_retour_ans == periode_retour_ans
        ]
        if not candidats:
            raise ValueError(
                f"Aucun coefficient de Montana pour le poste '{poste}' et T = {periode_retour_ans} ans."
            )
        for c in candidats:
            if c.duree_min_min <= duree_min <= c.duree_max_min:
                return c
        return min(
            candidats,
            key=lambda c: min(abs(duree_min - c.duree_min_min), abs(duree_min - c.duree_max_min)),
        )


def hauteur_pluie_mm(a: float, b: float, duree_min: float) -> float:
    """Hauteur de pluie cumulée h = a * t^(1-b) (mm)."""
    _verifier_positif(duree_min, "durée")
    return a * duree_min ** (1 - b)


def intensite_mm_h(a: float, b: float, duree_min: float) -> float:
    """Intensité moyenne i = 60 * a * t^(-b) (mm/h)."""
    _verifier_positif(duree_min, "durée")
    return 60.0 * a * duree_min ** (-b)


# --------------------------------------------------------------------------
# Temps de concentration (formules empiriques : à justifier dans la note)
# --------------------------------------------------------------------------
def tc_kirpich_min(longueur_m: float, pente_m_m: float) -> float:
    """Kirpich : Tc(min) = 0,0195 L^0,77 S^-0,385  (L en m, S en m/m)."""
    _verifier_positif(longueur_m, "longueur")
    _verifier_positif(pente_m_m, "pente")
    return 0.0195 * longueur_m**0.77 * pente_m_m**-0.385


def tc_passini_min(aire_ha: float, longueur_m: float, pente_m_m: float) -> float:
    """Passini : Tc(h) = 0,108 (A.L)^(1/3) / sqrt(p)  (A en km², L en km)."""
    _verifier_positif(aire_ha, "aire")
    _verifier_positif(longueur_m, "longueur")
    _verifier_positif(pente_m_m, "pente")
    a_km2 = aire_ha / 100.0
    l_km = longueur_m / 1000.0
    return 60.0 * 0.108 * (a_km2 * l_km) ** (1 / 3) / math.sqrt(pente_m_m)


def tc_ventura_min(aire_ha: float, pente_m_m: float) -> float:
    """Ventura : Tc(h) = 0,127 sqrt(A / p)  (A en km²)."""
    _verifier_positif(aire_ha, "aire")
    _verifier_positif(pente_m_m, "pente")
    a_km2 = aire_ha / 100.0
    return 60.0 * 0.127 * math.sqrt(a_km2 / pente_m_m)


def temps_parcours_min(longueur_m: float, vitesse_m_s: float) -> float:
    """Temps de parcours dans un collecteur : L / V (min)."""
    _verifier_positif(vitesse_m_s, "vitesse")
    return longueur_m / vitesse_m_s / 60.0


# --------------------------------------------------------------------------
# Débit de pointe : méthode rationnelle
# --------------------------------------------------------------------------
def debit_rationnel_m3_s(surface_active_m2: float, intensite_mm_h: float) -> float:
    """Q = Sa x i  (Sa en m², i en mm/h  ->  Q en m³/s)."""
    return surface_active_m2 * intensite_mm_h / 3.6e6


def debit_rationnel_l_s(surface_active_m2: float, intensite_mm_h: float) -> float:
    return 1000.0 * debit_rationnel_m3_s(surface_active_m2, intensite_mm_h)


# --------------------------------------------------------------------------
# Débit de pointe : méthode superficielle de Caquot (IT 77-284)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class CoeffCaquot:
    k: float
    u: float
    v: float
    w: float


@dataclass
class ResultatCaquot:
    q_m3_s: float
    q_non_corrige_m3_s: float
    coefficient_allongement: float
    coeffs: CoeffCaquot
    avertissements: list[str] = field(default_factory=list)


def coefficients_caquot(a: float, b_montana: float) -> CoeffCaquot:
    """Coefficients de Caquot déduits de Montana.

    Caquot écrit i = a * t^b_c avec b_c < 0 : b_c = -b (convention Météo-France).
        k = 0,5^b_c * a / 6,6      u = 1 + 0,287 b_c
        v = -0,41 b_c              w = 0,95 + 0,507 b_c
    """
    b_c = -b_montana
    return CoeffCaquot(
        k=(0.5**b_c) * a / 6.6,
        u=1.0 + 0.287 * b_c,
        v=-0.41 * b_c,
        w=0.95 + 0.507 * b_c,
    )


def coefficient_allongement(longueur_m: float, aire_ha: float, b_montana: float) -> float:
    """Correction d'allongement m = (M/2)^(0,84 b_c / (1 + 0,287 b_c)), M = L / sqrt(A).

    L en m, A en m² (M est adimensionnel, identique à L[hm] / sqrt(A[ha])).
    """
    _verifier_positif(longueur_m, "longueur")
    _verifier_positif(aire_ha, "aire")
    b_c = -b_montana
    m_allongement = longueur_m / math.sqrt(aire_ha * 10_000.0)
    return (m_allongement / 2.0) ** (0.84 * b_c / (1.0 + 0.287 * b_c))


def debit_caquot(
    a: float,
    b_montana: float,
    pente_m_m: float,
    cr: float,
    aire_ha: float,
    longueur_m: float | None = None,
) -> ResultatCaquot:
    """Débit de pointe d'un bassin versant homogène : Q = k^(1/u) I^(v/u) C^(1/u) A^(w/u).

    Q en m³/s ; pente I en m/m ; aire A en ha ; Cr = C coefficient de ruissellement.
    Si la longueur du plus long cheminement est fournie, applique la correction m.
    """
    _verifier_positif(pente_m_m, "pente")
    _verifier_positif(aire_ha, "aire")
    if not 0 < cr <= 1:
        raise ValueError("Cr doit être compris entre 0 (exclu) et 1.")

    avert: list[str] = []
    if aire_ha > 200:
        avert.append("Aire > 200 ha : hors domaine de validité de la méthode de Caquot.")
    if not 0.002 <= pente_m_m <= 0.05:
        avert.append("Pente hors de 0,2 % à 5 % : hors domaine de validité usuel de Caquot.")
    if cr < 0.2:
        avert.append("Cr < 0,2 : hors domaine de validité usuel de Caquot.")

    c = coefficients_caquot(a, b_montana)
    q0 = (c.k ** (1 / c.u)) * (pente_m_m ** (c.v / c.u)) * (cr ** (1 / c.u)) * (aire_ha ** (c.w / c.u))
    m = 1.0
    if longueur_m is not None:
        m = coefficient_allongement(longueur_m, aire_ha, b_montana)
    return ResultatCaquot(
        q_m3_s=q0 * m,
        q_non_corrige_m3_s=q0,
        coefficient_allongement=m,
        coeffs=c,
        avertissements=avert,
    )


# --------------------------------------------------------------------------
def _verifier_positif(valeur: float, nom: str) -> None:
    if valeur <= 0:
        raise ValueError(f"La valeur '{nom}' doit être strictement positive (reçu : {valeur}).")
