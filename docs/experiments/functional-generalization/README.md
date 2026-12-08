# Des observations aux questions fonctionnelles

Reprise de `27d6e60` sur la même branche. Le contrôle complémentaire de MapAnything à résolution égale (`1ef4ba0`) est conservé. Aucun modèle, cliché ou extrait privé n'est ajouté au dépôt. Aucune fusion, aucun déploiement.

## Ce qui déclenche une question

1. Un détecteur propose des régions à partir des pixels. L'adaptateur `detected_openings.py` regroupe les boîtes redondantes dans **une** vue. Un recouvrement par la boîte d'un garde-corps met en doute la lecture du seuil : il n'établit ni l'occultation réelle, ni un accès. Un désaccord porte/fenêtre déclenche aussi une question. Sans région, relation ou contradiction, on ne demande rien.
2. `evidence_questions.py` organise chaque ouvrage par **fonction, composants, relations et contraintes**. La grammaire propose des hypothèses différentes pour accès, forme, appui, parapet et état d'un volume. Usages possibles des mêmes règles : ouverture ou allège, escalier droit/L/U, mur au sol ou structure portée, terrasse oblique/chanfrein, poteau proche du coin, bord protégé, solide/vide/masque/voisin. L'état sous un masque reste inconnu tant qu'aucune donnée ne le confirme. Un test de raccordement compare seulement deux points désignés dans le même repère, avec tolérance annoncée.
3. Chaque score indique ses indices, ses sources et leurs contributions, et reste **non calibré**. Le champ numérique hérité nommé `probability` sert au classement des hypothèses ; il ne signifie pas « probabilité vraie ». Deux mesures issues de la même image ou des mêmes pixels ne deviennent pas deux observations indépendantes. Les corrections déjà confirmées sont verrouillées ; un conflit les signale, sans les annuler.
4. Le [sélecteur de variantes](variants.md) affiche les choix réellement détectés dans la fiche et exporte des miniatures OBJ modifiables. Un choix n'écrase que sa propriété ; « je ne sais pas » ne change rien. Ces maquettes sont des exemples géométriques unitaires, pas des relevés.

Des familles peuvent rester entièrement non mesurées. Pour le moment, les indices pixels → questions sont réellement automatiques pour les **ouvertures ambiguës** et certaines observations géométriques. Les familles escalier, terrasse, supports et volume en général savent exploiter des observations et des ancrages, mais **ne bénéficient pas toutes d'un détecteur automatique validé**. Le moteur ne confond pas ancrage plausible, détection 2D et preuve photographique.

## Maison déjà étudiée : réévaluer sans écraser les corrections

- Les régions DINO accumulées sur cinq photos livrent 25 propositions de baies par vue après regroupement/seuil ; ce ne sont pas 25 baies physiques uniques. Les **deux questions** automatiques portent sur les ouvertures derrière la terrasse en P3 : 100 % de chacune des bandes basses de boîte recouvrent la boîte du garde-corps. Le moteur ne déduit pas la porte-fenêtre à droite des seuls pixels dans ce cycle. Les réponses déjà validées restent en place, donc pas de confirmation à redemander.
- Les rendus et le plan révèlent une interruption entre le bord béton et le départ de la lisse bois. Un retour local est construit en **variante** : forme et matériau exacts non résolus derrière les objets en P3/P4. Après réouverture des fichiers, le BVH réel passe de 0/4 à 4/4 touches de lisse aux mêmes points. 12/12 sondes libres sous le palier et 9/9 sous le bois dans les deux scènes. Contact du poteau avec le jardin et la poutre inchangé. 387 pièces de départ aux mêmes coordonnées/faces, 4 nouvelles pièces seulement ; la porte gauche, la porte-fenêtre droite, le bord oblique, les murs au sol, la position du Y et l'absence de bloc voisin sont préservés.
- Les rapports directs de la maquette montrent une incohérence d'échelle : baies et marches n'ont pas d'intersection avec les intervalles usuels choisis, sans variation des longueurs estimées. Avec les tolérances d'expérimentation (4–10 %), ouverture, marche et garde-corps recoupent 1,27–1,39 m par unité de maquette. Cette fourchette n'est pas une cote, n'a pas été calibrée et n'a redimensionné ni la maison ni les ouvrages. La bonne suite est de mesurer un seuil et une ligne de marches indépendamment des caméras. L'issue et la profondeur totale du passage restent inconnues, même si les sondes locales passent.

## Rejouer localement

```sh
export PYTHONPATH=backend
D=docs/experiments/functional-generalization
python -m brickhouse.vision.evidence_questions MANIFESTE.json [--answers REPONSES.json]
blender -b MAISON.blend --python-exit-code 1 --python "$D/check_house.py" -- CHECKS.json PLAN.json AUDIT.json
python "$D/review_house.py" DETECTIONS.json AUDIT.json RESULTATS
python "$D/variants.py" RESULTATS/opening-questions.json MINIATURES [--photos PHOTOS_LOCALES.json]
```

Le manifeste reçoit `state`, `observations` et éventuellement `conflicts`. Chaque indice photographique possède une vue et, si disponibles, une boîte normalisée, un groupe de provenance et une mesure. Une valeur de 0 signifie un indice négatif, non une absence d'observation. Les rendus du cycle utilisent l'option `functional_review.shared_deck_guard_return` ; elle est désactivée par défaut pour les anciens plans.
