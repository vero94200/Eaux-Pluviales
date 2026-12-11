# Dimensionnement eaux pluviales (étape 1 : hydrologie)

- `src/modeles.py` : Projet, Surface, types de surface (Cr)
- `src/hydrologie.py` : Montana, temps de concentration, débit rationnel, Caquot
- `data/montana.csv` : coefficients FICTIFS (EXEMPLE_FICTIF) à remplacer par les valeurs officielles Météo-France
- `data/ruissellement.csv` : Cr indicatifs, à valider selon la doctrine locale

Lancer les tests : `pip install -r requirements.txt && python -m pytest -q`

Point à valider avant tout usage réel : les formules de Caquot (coefficients et correction d'allongement)
doivent être comparées à un cas de référence (IT 77-284 ou dossier déjà instruit).
