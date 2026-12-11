"""Modèles de données du projet (aucune dépendance à Streamlit)."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class TypeSurface:
    """Type de surface avec son coefficient de ruissellement indicatif."""

    code: str
    libelle: str
    cr: float
    source: str = ""


def charger_types_surface(chemin: Path | None = None) -> list[TypeSurface]:
    """Charge data/ruissellement.csv."""
    chemin = chemin or DATA_DIR / "ruissellement.csv"
    with open(chemin, newline="", encoding="utf-8") as f:
        return [
            TypeSurface(
                code=ligne["code"],
                libelle=ligne["libelle"],
                cr=float(ligne["cr"]),
                source=ligne.get("source", ""),
            )
            for ligne in csv.DictReader(f)
        ]


@dataclass
class Surface:
    """Une surface homogène du bassin versant."""

    nom: str
    aire_m2: float
    cr: float
    type_code: str = ""

    def __post_init__(self) -> None:
        if self.aire_m2 < 0:
            raise ValueError(f"Surface '{self.nom}' : l'aire ne peut pas être négative.")
        if not 0 <= self.cr <= 1:
            raise ValueError(f"Surface '{self.nom}' : Cr doit être compris entre 0 et 1.")

    @property
    def surface_active_m2(self) -> float:
        """Sa = Cr x S."""
        return self.cr * self.aire_m2

    def vers_dict(self) -> dict:
        return {"nom": self.nom, "type_code": self.type_code, "aire_m2": self.aire_m2, "cr": self.cr}

    @classmethod
    def depuis_dict(cls, d: dict) -> "Surface":
        return cls(
            nom=str(d.get("nom", "")),
            aire_m2=float(d["aire_m2"]),
            cr=float(d["cr"]),
            type_code=str(d.get("type_code", "")),
        )


@dataclass
class Projet:
    """Paramètres généraux d'un chantier."""

    nom: str
    poste_meteo: str
    periode_retour_ans: int = 10
    debit_fuite_l_s_ha: float = 3.0  # défaut SDAGE Loire-Bretagne 3D-2, modifiable
    surfaces: list[Surface] = field(default_factory=list)

    @property
    def aire_totale_m2(self) -> float:
        return sum(s.aire_m2 for s in self.surfaces)

    @property
    def aire_totale_ha(self) -> float:
        return self.aire_totale_m2 / 10_000

    @property
    def surface_active_m2(self) -> float:
        return sum(s.surface_active_m2 for s in self.surfaces)

    @property
    def cr_moyen(self) -> float:
        """Coefficient de ruissellement pondéré par les aires."""
        if self.aire_totale_m2 == 0:
            return 0.0
        return self.surface_active_m2 / self.aire_totale_m2

    @property
    def debit_fuite_autorise_l_s(self) -> float:
        """Débit de fuite admissible = q_s (l/s/ha) x surface totale du projet (ha)."""
        return self.debit_fuite_l_s_ha * self.aire_totale_ha

    def vers_dict(self) -> dict:
        """Représentation sérialisable (JSON) du projet."""
        return {
            "version_format": 1,
            "nom": self.nom,
            "poste_meteo": self.poste_meteo,
            "periode_retour_ans": self.periode_retour_ans,
            "debit_fuite_l_s_ha": self.debit_fuite_l_s_ha,
            "surfaces": [s.vers_dict() for s in self.surfaces],
        }

    @classmethod
    def depuis_dict(cls, d: dict) -> "Projet":
        """Reconstruit un projet depuis un dictionnaire (fichier JSON chargé)."""
        return cls(
            nom=str(d.get("nom", "Chantier")),
            poste_meteo=str(d.get("poste_meteo", "")),
            periode_retour_ans=int(d.get("periode_retour_ans", 10)),
            debit_fuite_l_s_ha=float(d.get("debit_fuite_l_s_ha", 3.0)),
            surfaces=[Surface.depuis_dict(x) for x in d.get("surfaces", [])],
        )
