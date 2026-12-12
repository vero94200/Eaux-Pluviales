# Dimensionnement eaux pluviales

Méthode réglementaire simplifiée - Pays de la Loire (SDAGE Loire-Bretagne).

## Lancer l'application
    pip install -r requirements.txt
    streamlit run app.py

## Lancer les tests
    python -m pytest -q

## Structure
- `app.py`, `pages/` : interface Streamlit (Projet, Surfaces, Bassin, Réseau, Infiltration, Note de calcul)
- `ui_commun.py` : éléments d'interface partagés (état de session, enregistrement/chargement JSON)
- `src/` : calculs sans dépendance à Streamlit (modeles, hydrologie, ouvrages, reseau, tableaux, rapport)
- `data/montana.csv` : coefficients FICTIFS, à remplacer par les valeurs Météo-France
- `data/materiaux.csv` : coefficients de Strickler indicatifs
- `data/ruissellement.csv` : Cr indicatifs, à valider selon la doctrine locale

## Points à valider avant usage réel
- Coefficients de Montana officiels
- Assemblage série/parallèle et formules de Caquot comparés à un cas de référence (IT 77-284)

## Note de calcul
La page « Note de calcul » exporte un PDF et un classeur Excel. Tant que les coefficients de Montana sont
fictifs, les documents sont marqués « document d'essai ».
