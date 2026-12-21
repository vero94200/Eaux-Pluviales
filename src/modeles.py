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


@dataclass(frozen=True)
class Materiau:
    """Matériau de canalisation avec son coefficient de Strickler Ks (m^(1/3)/s)."""

    code: str
    libelle: str
    ks: float
    source: str = ""


def charger_materiaux(chemin: Path | None = None) -> list[Materiau]:
    """Charge data/materiaux.csv."""
    chemin = chemin or DATA_DIR / "materiaux.csv"
    with open(chemin, newline="", encoding="utf-8") as f:
        return [
            Materiau(
                code=l["code"], libelle=l["libelle"], ks=float(l["ks"]), source=l.get("source", "")
            )
            for l in csv.DictReader(f)
        ]


@dataclass
class Troncon:
    """Tronçon de canalisation d'un réseau ramifié.

    La surface propre est celle qui se raccorde au regard amont du tronçon.
    """

    nom: str
    regard_amont: str
    regard_aval: str
    longueur_m: float
    pente_m_m: float
    aire_propre_m2: float = 0.0
    cr_propre: float = 0.0
    materiau: str = "beton"
    dn_impose_mm: float | None = None
    cote_tn_amont_m: float | None = None  # terrain naturel au regard amont (m NGF)
    cote_tn_aval_m: float | None = None  # terrain naturel au regard aval (m NGF)
    cote_radier_amont_m: float | None = None  # radier amont imposé (m NGF) ; sinon calage automatique

    def __post_init__(self) -> None:
        if self.longueur_m <= 0:
            raise ValueError(f"Tronçon '{self.nom}' : la longueur doit être positive.")
        if self.pente_m_m <= 0:
            raise ValueError(f"Tronçon '{self.nom}' : la pente doit être positive.")
        if self.aire_propre_m2 < 0:
            raise ValueError(f"Tronçon '{self.nom}' : le bassin versant propre ne peut pas être négatif.")
        if not 0 <= self.cr_propre <= 1:
            raise ValueError(f"Tronçon '{self.nom}' : Cr doit être compris entre 0 et 1.")
        if self.dn_impose_mm is not None and self.dn_impose_mm <= 0:
            raise ValueError(f"Tronçon '{self.nom}' : le DN imposé doit être positif.")

    def vers_dict(self) -> dict:
        return {
            "nom": self.nom,
            "regard_amont": self.regard_amont,
            "regard_aval": self.regard_aval,
            "longueur_m": self.longueur_m,
            "pente_m_m": self.pente_m_m,
            "aire_propre_m2": self.aire_propre_m2,
            "cr_propre": self.cr_propre,
            "materiau": self.materiau,
            "dn_impose_mm": self.dn_impose_mm,
            "cote_tn_amont_m": self.cote_tn_amont_m,
            "cote_tn_aval_m": self.cote_tn_aval_m,
            "cote_radier_amont_m": self.cote_radier_amont_m,
        }

    def signature_hydraulique(self) -> tuple:
        """Champs qui influencent débits et diamètres (hors cotes)."""
        return (
            self.nom, self.regard_amont, self.regard_aval, self.longueur_m, self.pente_m_m,
            self.aire_propre_m2, self.cr_propre, self.materiau, self.dn_impose_mm,
        )

    def signature_cotes(self) -> tuple:
        return (self.cote_tn_amont_m, self.cote_tn_aval_m, self.cote_radier_amont_m)

    @classmethod
    def depuis_dict(cls, d: dict) -> "Troncon":
        dn = d.get("dn_impose_mm")

        def _f(cle):
            v = d.get(cle)
            return None if v is None else float(v)

        return cls(
            nom=str(d["nom"]),
            regard_amont=str(d["regard_amont"]),
            regard_aval=str(d["regard_aval"]),
            longueur_m=float(d["longueur_m"]),
            pente_m_m=float(d["pente_m_m"]),
            aire_propre_m2=float(d.get("aire_propre_m2", 0.0)),
            cr_propre=float(d.get("cr_propre", 0.0)),
            materiau=str(d.get("materiau", "beton")),
            dn_impose_mm=None if dn is None else float(dn),
            cote_tn_amont_m=_f("cote_tn_amont_m"),
            cote_tn_aval_m=_f("cote_tn_aval_m"),
            cote_radier_amont_m=_f("cote_radier_amont_m"),
        )


@dataclass
class Projet:
    """Paramètres généraux d'un chantier."""

    nom: str
    poste_meteo: str
    periode_retour_ans: int = 10
    debit_fuite_l_s_ha: float = 3.0  # défaut SDAGE Loire-Bretagne 3D-2, modifiable
    surfaces: list[Surface] = field(default_factory=list)
    troncons: list[Troncon] = field(default_factory=list)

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
            "troncons": [t.vers_dict() for t in self.troncons],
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
            troncons=[Troncon.depuis_dict(x) for x in d.get("troncons", [])],
        )

    def signature_reseau(self) -> str:
        """Empreinte des données hydrauliques des tronçons (pour détecter un résultat périmé)."""
        return repr([t.signature_hydraulique() for t in self.troncons])

    def signature_cotes(self) -> str:
        return repr([(t.nom, t.signature_cotes()) for t in self.troncons])
