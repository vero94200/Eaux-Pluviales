# Dimensionnement eaux pluviales

Méthode réglementaire simplifiée - Pays de la Loire (SDAGE Loire-Bretagne).

https://eaux-pluviales-sgqyd9tpencubndxzw962w.streamlit.app/
## Lancer l'application
    pip install -r requirements.txt
    streamlit run app.py

## Lancer les tests
    python -m pytest -q

## Structure
- `app.py`, `pages/` : interface Streamlit (Projet, Surfaces, Bassin, Réseau, Infiltration, Note de calcul, Profils en long, Comparaison Caquot/rationnelle)
- `ui_commun.py` : éléments d'interface partagés (état de session, enregistrement/chargement JSON)
- `src/` : calculs sans dépendance à Streamlit (modeles, hydrologie, ouvrages, reseau, profils, tableaux, rapport)
- `data/montana.csv` : coefficients FICTIFS, à remplacer par les valeurs Météo-France
- `data/materiaux.csv` : coefficients de Strickler indicatifs
- `data/ruissellement.csv` : Cr indicatifs, à valider selon la doctrine locale

## Points à valider avant usage réel
- Coefficients de Montana officiels
- Assemblage série/parallèle et formules de Caquot comparés à un cas de référence (IT 77-284)

## Note de calcul
La page « Note de calcul » exporte un PDF et un classeur Excel. Tant que les coefficients de Montana sont
fictifs, les documents sont marqués « document d'essai ».

## Renseigner les coefficients de Montana (obligatoire avant tout usage réel)

1. Obtenez auprès de Météo-France la fiche « Coefficients de Montana » du poste le plus représentatif du site
   (formule des hauteurs : h(t) = a x t^(1-b), h en mm, t en minutes).
2. Ouvrez `data/montana_modele.csv` (postes de la région, a et b vides), recopiez les valeurs de la fiche
   dans `data/montana.csv` : une ligne par poste, période de retour et plage de durées.
   Renseignez `periode_reference` (ex. 2005-2021) et `source` (ex. « Météo-France, fiche Montana, poste X, éditée le … »).
3. Si vos coefficients sont exprimés autrement (intensité en mm/h, durée en heures), remplissez la colonne
   `convention` : `hauteur_mm_min` (défaut), `intensite_mm_h_min`, `intensite_mm_min_min`, `hauteur_mm_h`.
   Le programme convertit et refuse les valeurs invraisemblables.
4. Supprimez les lignes `EXEMPLE_FICTIF` : l'avertissement « coefficients fictifs » disparaît alors.

Les données Météo-France ne peuvent pas être redistribuées sans son accord : ne publiez pas `montana.csv`
rempli dans un dépôt public.
