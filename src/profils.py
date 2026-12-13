"""Profils en long : cotes de radier, profondeurs, couvertures et vérifications.

Conventions :
- cotes en m NGF ; DN assimilé au diamètre intérieur ;
- couverture = TN - (radier + DN), c'est-à-dire mesurée à la clé intérieure ;
- radier amont : imposé par l'utilisateur, sinon calage automatique :
    * tronçon de tête : couverture minimale sous le terrain à l'amont ;
    * tronçon aval d'un regard : calage en clé sur le tronçon amont dont la clé est la plus basse.
- radier aval = radier amont - pente x longueur.
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass, field

from .modeles import Troncon
from .reseau import ErreurReseau, analyser_topologie


class ErreurProfil(ValueError):
    """Données insuffisantes ou incohérentes pour calculer les profils."""


@dataclass
class ParametresProfil:
    couverture_min_m: float = 0.80
    profondeur_max_m: float = 4.00
    chute_max_m: float = 0.50
    cote_exutoire_m: float | None = None  # niveau du milieu récepteur (m NGF)
    tolerance_m: float = 0.005


@dataclass
class ResultatProfilTroncon:
    nom: str
    longueur_m: float
    pente_m_m: float
    dn_m: float
    tn_amont_m: float
    tn_aval_m: float
    radier_amont_m: float
    radier_aval_m: float
    radier_amont_impose: bool
    chute_aval_m: float | None = None  # chute au regard aval (None à l'exutoire)
    radier_amont_conseille_m: float | None = None
    avertissements: list[str] = field(default_factory=list)

    @property
    def profondeur_amont_m(self) -> float:
        return self.tn_amont_m - self.radier_amont_m

    @property
    def profondeur_aval_m(self) -> float:
        return self.tn_aval_m - self.radier_aval_m

    @property
    def couverture_amont_m(self) -> float:
        return self.tn_amont_m - self.radier_amont_m - self.dn_m

    @property
    def couverture_aval_m(self) -> float:
        return self.tn_aval_m - self.radier_aval_m - self.dn_m

    @property
    def cle_aval_m(self) -> float:
        return self.radier_aval_m + self.dn_m

    @property
    def cle_amont_m(self) -> float:
        return self.radier_amont_m + self.dn_m

    @property
    def statut(self) -> str:
        return "OK" if not self.avertissements else "À vérifier"


def troncons_sans_cotes(troncons: list[Troncon]) -> list[str]:
    return [
        t.nom for t in troncons if t.cote_tn_amont_m is None or t.cote_tn_aval_m is None
    ]


def calculer_profils(
    troncons: list[Troncon], dn_mm: dict[str, float], params: ParametresProfil
) -> list[ResultatProfilTroncon]:
    """Calcule les cotes de chaque tronçon ; résultats dans l'ordre de saisie."""
    manquants = troncons_sans_cotes(troncons)
    if manquants:
        raise ErreurProfil(
            "Cotes de terrain naturel (amont et aval) manquantes pour : " + ", ".join(manquants) + "."
        )
    for t in troncons:
        if t.nom not in dn_mm or not dn_mm[t.nom]:
            raise ErreurProfil(f"Diamètre inconnu pour le tronçon '{t.nom}' : calculez d'abord le réseau.")
    try:
        ordre, ups = analyser_topologie(troncons)
    except ErreurReseau as e:
        raise ErreurProfil(str(e)) from e

    tol = params.tolerance_m
    res: dict[int, ResultatProfilTroncon] = {}

    for j in ordre:
        t = troncons[j]
        d = dn_mm[t.nom] / 1000.0
        if t.cote_radier_amont_m is not None:
            radier_amont, impose = t.cote_radier_amont_m, True
        elif ups[j]:
            radier_amont, impose = min(res[i].cle_aval_m for i in ups[j]) - d, False
        else:
            radier_amont, impose = t.cote_tn_amont_m - params.couverture_min_m - d, False
        res[j] = ResultatProfilTroncon(
            nom=t.nom, longueur_m=t.longueur_m, pente_m_m=t.pente_m_m, dn_m=d,
            tn_amont_m=t.cote_tn_amont_m, tn_aval_m=t.cote_tn_aval_m,
            radier_amont_m=radier_amont, radier_aval_m=radier_amont - t.pente_m_m * t.longueur_m,
            radier_amont_impose=impose,
        )

    # --- contrôles par tronçon
    for r in res.values():
        if r.couverture_amont_m < params.couverture_min_m - tol:
            r.avertissements.append(
                f"Couverture amont {r.couverture_amont_m:.2f} m < {params.couverture_min_m:.2f} m."
            )
        if r.couverture_aval_m < params.couverture_min_m - tol:
            r.avertissements.append(
                f"Couverture aval {r.couverture_aval_m:.2f} m < {params.couverture_min_m:.2f} m "
                "(le terrain descend plus vite que la canalisation : augmenter la pente ou approfondir l'amont)."
            )
        pmax = max(r.profondeur_amont_m, r.profondeur_aval_m)
        if pmax > params.profondeur_max_m + tol:
            r.avertissements.append(
                f"Profondeur du radier {pmax:.2f} m > {params.profondeur_max_m:.2f} m : terrassement profond, "
                "à justifier (blindage, relevage, pente à revoir)."
            )

    # --- contrôles aux regards (jonctions amont -> aval)
    for j in ordre:
        for i in ups[j]:
            amont, aval = res[i], res[j]
            chute = amont.radier_aval_m - aval.radier_amont_m
            amont.chute_aval_m = chute
            if aval.cle_amont_m > amont.cle_aval_m + tol:
                conseille = min(res[k].cle_aval_m for k in ups[j]) - aval.dn_m
                aval.radier_amont_conseille_m = conseille
                aval.avertissements.append(
                    f"Clé de '{aval.nom}' ({aval.cle_amont_m:.2f} m) plus haute que celle du tronçon "
                    f"amont '{amont.nom}' ({amont.cle_aval_m:.2f} m) : risque de mise en charge à l'amont. "
                    f"Radier amont conseillé : {conseille:.2f} m (calage en clé)."
                )
            if chute > params.chute_max_m + tol:
                amont.avertissements.append(
                    f"Chute de {chute:.2f} m au regard aval : prévoir un regard de chute ou revoir le calage."
                )

    # --- exutoires
    if params.cote_exutoire_m is not None:
        utilises = {t.regard_amont for t in troncons}
        for j, t in enumerate(troncons):
            if t.regard_aval not in utilises and res[j].radier_aval_m < params.cote_exutoire_m - tol:
                res[j].avertissements.append(
                    f"Radier à l'exutoire ({res[j].radier_aval_m:.2f} m) sous le niveau du milieu récepteur "
                    f"({params.cote_exutoire_m:.2f} m) : évacuation gravitaire non assurée."
                )
    return [res[j] for j in range(len(troncons))]


# --------------------------------------------------------------------------
# Chemins et tracé
# --------------------------------------------------------------------------
def chemins_vers_exutoire(troncons: list[Troncon]) -> dict[str, list[str]]:
    """Pour chaque tronçon de tête, la liste des tronçons jusqu'à l'exutoire."""
    par_amont = {t.regard_amont: t for t in troncons}
    aval_utilises = {t.regard_aval for t in troncons}
    chemins: dict[str, list[str]] = {}
    for t in troncons:
        if t.regard_amont in aval_utilises:
            continue  # pas un tronçon de tête
        chemin, courant, garde = [], t, 0
        while courant is not None and garde <= len(troncons):
            chemin.append(courant.nom)
            courant = par_amont.get(courant.regard_aval)
            garde += 1
        chemins[t.nom] = chemin
    return chemins


def chemin_le_plus_long(troncons: list[Troncon]) -> str | None:
    """Nom du tronçon de tête dont le cheminement jusqu'à l'exutoire est le plus long."""
    longueur = {t.nom: t.longueur_m for t in troncons}
    chemins = chemins_vers_exutoire(troncons)
    if not chemins:
        return None
    return max(chemins, key=lambda tete: sum(longueur[n] for n in chemins[tete]))


def profil_en_long_png(
    troncons: list[Troncon], resultats: list[ResultatProfilTroncon], tete: str, titre: str = ""
) -> bytes:
    """Image PNG du profil en long du cheminement qui part du tronçon de tête `tete`."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    chemin = chemins_vers_exutoire(troncons).get(tete)
    if not chemin:
        raise ErreurProfil(f"Tronçon de tête inconnu : '{tete}'.")
    par_nom = {r.nom: r for r in resultats}
    regards = {t.nom: (t.regard_amont, t.regard_aval) for t in troncons}

    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=150)
    x0 = 0.0
    xs_tn, ys_tn = [], []
    bornes = [(x0, regards[chemin[0]][0])]
    y_min, y_max = math.inf, -math.inf
    for k, nom in enumerate(chemin):
        r = par_nom[nom]
        x1 = x0 + r.longueur_m
        # canalisation : surface entre radier et clé
        ax.fill_between([x0, x1], [r.radier_amont_m, r.radier_aval_m],
                        [r.radier_amont_m + r.dn_m, r.radier_aval_m + r.dn_m],
                        color="#9CC3E6", alpha=0.75, linewidth=0)
        ax.plot([x0, x1], [r.radier_amont_m, r.radier_aval_m], color="#1F4E79", lw=1.6,
                label="Radier" if k == 0 else None)
        ax.plot([x0, x1], [r.radier_amont_m + r.dn_m, r.radier_aval_m + r.dn_m], color="#1F4E79", lw=0.9,
                ls="--", label="Clé" if k == 0 else None)
        xs_tn += [x0, x1]
        ys_tn += [r.tn_amont_m, r.tn_aval_m]
        y_min, y_max = min(y_min, r.radier_amont_m, r.radier_aval_m), max(y_max, r.tn_amont_m, r.tn_aval_m)
        bornes.append((x1, regards[nom][1]))
        if k + 1 < len(chemin):  # chute au regard
            suivant = par_nom[chemin[k + 1]]
            ax.plot([x1, x1], [r.radier_aval_m, suivant.radier_amont_m], color="#1F4E79", lw=1.6)
        x0 = x1
    ax.plot(xs_tn, ys_tn, color="#6B4F2A", lw=1.8, label="Terrain naturel")

    bas = y_min - 1.2
    ax.set_ylim(bas, y_max + 0.6)
    for k, (x, nom_regard) in enumerate(bornes):
        ax.axvline(x, color="#999999", lw=0.5, ls=":")
        alignement = "left" if k == 0 else ("right" if k == len(bornes) - 1 else "center")
        ax.text(x, y_max + 0.55, f" {nom_regard} " if alignement != "center" else nom_regard,
                ha=alignement, va="top", fontsize=7)
    x0 = 0.0
    for nom in chemin:
        r = par_nom[nom]
        ax.text(x0 + r.longueur_m / 2, bas + 0.08,
                f"{nom}\nDN{r.dn_m * 1000:.0f} - {100 * r.pente_m_m:.2f} %\nL = {r.longueur_m:.0f} m",
                ha="center", va="bottom", fontsize=7, linespacing=1.25)
        x0 += r.longueur_m
    ax.set_xlabel("Distance cumulée depuis l'amont (m)")
    ax.set_ylabel("Cote (m NGF)")
    ax.set_xlim(0, x0)
    ax.grid(axis="y", color="#E0E0E0", lw=0.5)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, fontsize=7, frameon=False)
    if titre:
        ax.set_title(titre, fontsize=9)
    fig.tight_layout()
    tampon = io.BytesIO()
    fig.savefig(tampon, format="png")
    plt.close(fig)
    return tampon.getvalue()
