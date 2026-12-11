# Dimensionnement eaux pluviales

Méthode réglementaire simplifiée - Pays de la Loire (SDAGE Loire-Bretagne).

## Lancer l'application
    pip install -r requirements.txt
    streamlit run app.py

## Lancer les tests
    python -m pytest -q

## Structure
- `app.py`, `pages/` : interface Streamlit (Projet, Surfaces, Bassin)
- `ui_commun.py` : éléments d'interface partagés (état de session, enregistrement/chargement JSON)
- `src/` : calculs sans dépendance à Streamlit (modeles, hydrologie, ouvrages, tableaux)
- `data/montana.csv` : coefficients FICTIFS, à remplacer par les valeurs Météo-France
- `data/ruissellement.csv` : Cr indicatifs, à valider selon la doctrine locale

## Points à valider avant usage réel
- Coefficients de Montana officiels
- Formules de Caquot comparées à un cas de référence (IT 77-284)
