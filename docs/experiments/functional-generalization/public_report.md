# Essai externe : cinq photographies par maison, sans calibration fournie

Trois maisons jamais utilisées dans les essais précédents : **Haus am Horn**, une maison individuelle à toiture plate (Weimar) ; **Brewster House**, maison rurale à pignons (East Setauket) ; **Betsy Ross House**, petite maison de ville mitoyenne (Philadelphie). Elles sont devenues des maisons-musées : ce sont des types résidentiels réels, mais pas un échantillon de logements contemporains. Les originaux publics ont été choisis uniquement pour obtenir cinq vues extérieures distinctes ; aucun ouvrage/cadre de détail, aucune question, ni calibration, ni cote n'a été fournie au logiciel. Les angles n'offrent pas une couverture complète. Les dates, éclairages, distances et appareils peuvent varier. Le cadrage lointain de Brewster P1 a été conservé, malgré les échecs qu'il provoque.

Les fichiers, empreintes et liens individuels vers les **auteurs et licences Wikimedia Commons** sont dans [public_sources.json](public_sources.json) (suivre `file_page`). Les comparatifs privés rééchantillonnent les photographies et les mettent côte à côte avec la reconstruction ; les fichiers d'origine et les comparatifs ne sont pas dans le dépôt. La sixième vue ne sert jamais à construire, classer les hypothèses, régler les seuils ou fusionner les vues. Une fois la géométrie gelée, elle est soumise à un essai de calibration indépendante.

## Deux cycles : détection, construction, critique

1. GroundingDINO local (deux formulations × deux résolutions) produit des boîtes et libellés, non des objets confirmés. MapAnything Apache local et gratuit fournit cinq profondeurs et des poses à 252², à partir de pixels RGB seuls. Les correspondances mutuelles SIFT ne sont pas utilisées par ce modèle ; elles servent à vérifier les reprojections dans les deux sens. Aucun raccord transitif : une paire ne fusionne que si elle dispose d'au moins 12 mesures valides et si au moins 60 % des mesures de reprojection sont à l'intérieur de 2,5 % de la diagonale. Cela ne constitue pas un relevé de profondeur, surtout sur des photos proches avec peu de parallaxe.
2. Des régions sémantiques reçoivent des patchs de surface plane lorsque la profondeur les supporte. Pour ne pas laisser flotter les fenêtres dans un rendu vide, le deuxième cycle conserve des triangles éditables dans les régions de maison segmentées par GrabCut, sans extrapoler une coque arrière. Un saut de profondeur ou un contour du masque impose une coupure. Les panneaux sémantiques et les coques visibles sont deux calques séparés. Les couleurs servent à retrouver les observations ; elles ne certifient pas les matériaux. La détection d'arêtes répétées retient quatre rangs de marches en P1 et trois en P4 de Haus am Horn ; la vue montre la même volée de marches. Le raccord des paliers, le parcours caché et l'identité multivue ne sont pas établis par le moteur.
3. Premier classement exploratoire : chaque difficulté de profondeur d'une ouverture pouvait produire une question sur son type. Cette règle produit surtout du bruit. Classement prudent : garder les échecs de planéité dans les diagnostics, mais ne demander le type que si les indices d'image présentent une ambiguïté fonctionnelle localisée ou si des rôles s'opposent dans une zone mutuellement reprojetée. Aucun réglage avec les réponses. Les deux questions restantes opposent deux étiquettes détecteur dans le même cadre (Brewster P5). Les poids égaux de 1/3 sont un codage d'ignorance conditionnelle, **pas** des probabilités calibrées. Aucun examen automatique ne prend l'absence de surface pour la preuve d'un mur plein.

## Mesures

| Cas | Ouvertures proposées, par vue | Patchs sémantiques | Ajustements d'ouverture à vérifier | Triangles visibles / vues | Questions exploratoires / prudentes |
|---|---:|---:|---:|---:|---:|
| Haus am Horn | 31 | 47 | 12 | 23 008 / 5 | 3 / 0 |
| Brewster | 41 | 54 | 6 | 22 882 / 4 | 3 / 2 |
| Betsy Ross | 20 | 47 | 1 | 30 262 / 4 | 1 / 0 |

Ce sont des comptes de **propositions dans des vues**, pas des objets physiques uniques ni un rappel mesuré. Les maquettes montrent des faux poteaux et faux platelages, des fenêtres superposées entre deux vues, des murs incomplets, et des zones voisines parfois incluses. Le toit et la forme générale ressortent davantage avec le calque de profondeur, mais le rendu presque photographique d'une vue d'entrée ne démontre ni les autres côtés ni la justesse métrique. Les OBJ sont des surfaces locales éditables, pas des maisons fermées ou assemblées. Une orientation isolée ou un vide non visible reste inconnu.

Une seule paire passe le garde-fou : **Haus am Horn P2–P3**, 286 correspondances exploitables, erreur médiane bidirectionnelle de 0,962 % de la diagonale. Les trois photos réservées échouent à produire une calibration contrôlable : pas assez d'appariements indépendants pour caler puis vérifier une caméra nouvelle. Quatre autres vues réservées de Haus am Horn, sondées séparément après ce résultat, échouent aussi. Il n'y a pas de validation sur une vraie vue nouvelle ni de reconstruction globale valide sur ces maisons.

**Rejeu des réponses simulées.** Après gel des exécutions, lecture visuelle des zones proposées dans les cinq photos et examen des vues réservées, sans imposer leur calibration. Les 7 questions du classement exploratoire et les 2 du classement prudent portent sur des fenêtres déjà nommées « fenêtre » dans l'état initial. À Brewster, la vitre en retrait près du bord gauche et la fenêtre étroite à petits carreaux au-dessus des arbustes sont bien des fenêtres. La réponse confirme la catégorie, mais ne crée pas une profondeur, ne baisse pas arbitrairement un seuil et ne comble aucune zone opaque. Rejeu réel : **aucune amélioration de rôle, aucune modification de maillage**, tous les objets hors du périmètre inchangés. Les 2 questions prudentes sont déclenchées automatiquement, mais ce test ne démontre pas qu'elles étaient utiles à la reconstruction. Pour mesurer un gain causal, sélectionner des bâtiments dont l'image réservée documente réellement une alternative (passage ou mur derrière un masque), sans sélectionner ces réponses à l'avance.

Détails des mesures, identifiants générés, décisions du relecteur, hash de chaque géométrie gelée et résultats de rejeu : [public_metrics.json](public_metrics.json).

## Reproduire localement

Télécharger les cinq fichiers et la réserve d'un cas depuis le manifeste, vérifier les SHA-256. Pour la réserve Horn, le manifeste indique aussi la vignette utilisée. Les entrées DINO ont été produites par `scripts/audit_architectural_objects.py --model CHECKPOINT_LOCAL --house PHOTO1 ... PHOTO5 --threshold .24 --output RESUME.json --private-scratch HORS_DEPOT/detections.json`. Le checkpoint GroundingDINO Tiny est vérifié par ce script. Produire `depth.npz` par le runner Apache MapAnything du [cycle précédent](../functional-cycle/mapanything/README.md) (`--edge 252 --square --threads 2 --amp`, uniquement les cinq photos). Les logiciels ne chargent pas les images privées ; ce sous-protocole contient exclusivement des photos publiques.

```sh
PYTHONPATH=backend python docs/experiments/functional-generalization/public_geometry.py \
  --depth depth.npz --detections detections.json --output OUT \
  --holdout RESERVE.jpg PHOTO1 PHOTO2 PHOTO3 PHOTO4 PHOTO5
PYTHONPATH=backend python docs/experiments/functional-generalization/public_replay.py \
  OUT/geometry.json reponses-gel.json OUT/rejeu
python -m pytest -q docs/experiments/functional-generalization/public_checks.py
```

Le modèle/système doit être dans le même environnement pour retrouver tous les seuils exactement ; une autre version d'OpenCV peut modifier les résultats de segmentation et de SIFT.
