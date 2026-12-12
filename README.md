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
- `data/montana.csv` : coefficients de Montana. Poste **Nantes-Bouguenais** renseigné (tableaux 2 et 3 :
  6 mn à 6 h et 6 h à 24 h, périodes de retour 5 à 100 ans) ; autres postes à compléter
- `data/materiaux.csv` : coefficients de Strickler indicatifs
- `data/ruissellement.csv` : Cr indicatifs, à valider selon la doctrine locale

## Points à valider avant usage réel
- Coefficients de Montana : poste Nantes-Bouguenais intégré (vérifier `periode_reference` sur la fiche
  Météo-France utilisée) ; compléter les autres postes de `data/montana_modele.csv`
- Assemblage série/parallèle et formules de Caquot comparés à un cas de référence (IT 77-284)

## Note de calcul
La page « Note de calcul » exporte un PDF et un classeur Excel. Si le poste sélectionné a des coefficients
de Montana fictifs, les documents sont marqués « document d'essai ».

## Renseigner les coefficients de Montana (autres postes)

1. Obtenez auprès de Météo-France la fiche « Coefficients de Montana » du poste le plus représentatif du site
   (formule des hauteurs : h(t) = a x t^(1-b), h en mm, t en minutes).
2. Ouvrez `data/montana_modele.csv` (postes de la région, a et b vides), recopiez les valeurs de la fiche
   dans `data/montana.csv` : une ligne par poste, période de retour et plage de durées.
   Renseignez `periode_reference` (ex. 2005-2021) et `source` (ex. « Météo-France, fiche Montana, poste X, éditée le … »).
3. Si vos coefficients sont exprimés autrement (intensité en mm/h, durée en heures), remplissez la colonne
   `convention` : `hauteur_mm_min` (défaut), `intensite_mm_h_min`, `intensite_mm_min_min`, `hauteur_mm_h`.
   Le programme convertit et refuse les valeurs invraisemblables.

Les données Météo-France ne peuvent pas être redistribuées sans son accord : vérifiez les conditions de
rediffusion avant de publier `montana.csv` dans un dépôt public.
