# Clarifier une reconstruction sans faire deviner tout le bâtiment

Le moteur reçoit des hypothèses déjà formulées par l'analyse locale (lecture visuelle, détecteurs et/ou grammaire des ouvrages). Il ne fabrique pas une étiquette ni une question en partant de pixels seuls. À partir du type d’incertitude déclaré (accès, occupation, appui, forme ou continuité), il propose une question courte ; le texte peut être précisé par l’application. Il identifie l'objet, compare les résultats géométriques réellement différents, donne priorité à la topologie, à l'accès et au support, et coupe le nombre de questions (3 par défaut). Le score n'est pas une probabilité validée : c'est la somme, sur les paires d'issues distinctes, du produit des poids normalisés et de la gravité maximale (accès ou topologie = 5, support = 4, forme = 2, apparence = 0,1). Deux hypothèses qui produisent la même reconstruction ne méritent pas de question ; une réponse déjà très vraisemblable ou un changement cosmétique passe après.

Le prototype produit une fiche HTML statique, sans connexion, bibliothèque distante ni suivi. Le lecteur voit des choix et peut laisser une question vide ou répondre « Je ne sais pas ». Le bouton télécharge uniquement les identifiants des choix retenus dans un JSON. Ne pas publier une fiche qui contient des extraits de photos : ils sont incorporés au document. La limite choisie par l'appelant concerne la fiche, et ne bloque pas l'ingestion des réponses déjà connues à des hypothèses valides.

Une réponse est intégrée à une **copie** de l'état autonome. Elle marque chaque propriété confirmée comme preuve propriétaire, sans transformer la preuve en observation visuelle. Un choix qui confirmait l'état initial ne déclenche pas de reconstruction. Un report ne modifie aucune propriété et n'est pas une preuve d'absence. Une réponse qui contredit une autre réponse sur la même propriété est refusée ; pour corriger une réponse déjà acceptée, rejouer la feuille modifiée depuis la version autonome figée.

## Exécuter de bout en bout

Depuis la racine du dépôt (Pillow nécessaire seulement pour les extraits) :

```sh
export PYTHONPATH=backend
D=docs/experiments/functional-cycle/questionnaire
python "$D/questionnaire.py" plan --state "$D/example-state.json" \
  --hypotheses "$D/example-hypotheses.json" --output /tmp/boldungo-priorites.json \
  --html /tmp/boldungo-fiche.html
# Ouvrir la fiche locale, sélectionner les réponses et télécharger son JSON.
python "$D/questionnaire.py" apply --state "$D/example-state.json" \
  --hypotheses "$D/example-hypotheses.json" \
  --answers ~/Downloads/boldungo-reponses.json --output /tmp/boldungo-reconstruction.json
python -m pytest -q tests/test_architectural_questions.py
```

Entrée géométrique : `state.objects` associe des identifiants stables aux propriétés JSON ; `state.depends_on` associe un objet à ses dépendances directes. Les alternatives écrivent des propriétés complètes (`changes: {object_id: {field: value}}`) sur des objets existants. Un ouvrage qui n'existe peut être représenté par une proposition avec état `unknown`, puis activé ou désactivé ; un formulaire ne peut pas inventer un nouvel identifiant à l'ingestion.

Sortie : `state.owner_evidence[object_id][field]` donne les IDs des réponses sources, `directly_changed` les objets dont une propriété a changé, et `affected` la fermeture des dépendances explicitement déclarées. Par exemple, confirmer que le porche est creux demande de reconstruire le porche **et son assemblage**, mais pas le toit. Le moteur de géométrie doit utiliser ces IDs pour remodéliser les ouvrages concernés ; la fiche seule ne modifie ni BLEND ni GLB.

Pour incorporer un extrait, ajouter `photo_region: {"view":"v2","bbox":[0.15,0.2,0.44,0.78]}` à la question et fournir `--photos mapping.json`. Le mapping local associe `v2` au chemin local d'une photo ; les coordonnées normalisées suivent l'orientation affichée (EXIF corrigé). Sans photo, la fiche peut afficher un schéma de localisation et les schémas génériques identifiés par `diagram` : `door/window/french_window`, `oblique_edge/cut_corner/square_edge`, `hollow/solid`, `supported/floating`, `continuous/interrupted`, `corner_support/central_support`.
