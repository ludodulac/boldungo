# BOLDÜNGO : proportions et reconnaissance de la maison

Base `2285437`, branche expérimentale. Le comparateur part du L maçonné montré au cycle précédent, **pas d'un relevé retenu de la maison**. Il ouvre uniquement les cinq JPEG vérifiés : pas de croquis, de correction ou de cote du propriétaire. La largeur de la façade avant vaut 1 par convention. Les vues matching photo désignent des angles approchés et identiques entre maquettes, pas des caméras calibrées.

## Cycle 1 : regarder la maison avant de corriger les centimètres

Une caméra ajustée sur les fenêtres et la rive peut donner ce qui ressemble à un bon résidu local. Sur P3, elle place les repères réservés à une dizaine de pixels, et montre pourtant **presque toute la façade avant sur la droite**. Cette face n'est pas visible ainsi sur la photo. Réduire la profondeur du bois sous cette caméra améliore le recouvrement local du garde-corps d'environ 3 points, mais laisse le chant entièrement décalé.

On remet donc la méthode en question : à P3, un second couple de projections, presque de côté et fixé par la rive du toit, suit la visibilité du volume principal. Les fenêtres hautes restent réservées (écart médian autour de 15 px, à un format de 960 × 432). Avec ces deux angles, le raccourcissement de la terrasse ne produit plus le gain précédent. **La profondeur ne doit pas être décidée à partir d'une seule caméra qui montre la mauvaise façade.**

## Cycle 2 : reconstruire un ensemble de niveaux

Des essais changent séparément la profondeur du bois, du palier maçonné et du bâtiment ; d'autres déplacent ensemble terrasse, palier, bouche du passage, et escalier, sans laisser les supports détachés de leur niveau. Pour le jardin, le candidat bas améliore visiblement l'alignement du garde-corps : **19,0–19,4 % → 61,9–63,3 % de recouvrement** aux deux angles P3 approchés ; le chant passe de **0 % à environ 27 %**. Les recouvrements du corps principal côté jardin restent stables. En revanche la bouche maçonnée s'aligne **moins bien en P4 et P5**. Le candidat haut va dans le sens inverse. L'outil ne remplace donc pas la référence par le candidat bas. Les variations de profondeur du palier sont également contradictoires entre vues. Raccourcir la maison entière de 10 % fait perdre 3,0 points de silhouette à l’un des angles P3 et dégrade le garde-corps aux deux angles ; le meilleur alignement apparent du passage P4 ne justifie pas cette perte.

Ces scores comparent les masques visibles ou une ouverture nominale projetée avec des repères 2D ; ce ne sont ni des pourcentages de fidélité de la maison ni des preuves métriques. Les angles P4/P5 ont peu de repères stables (un seul bout de rive réservé par image) et observabilité plus faible : suffisamment pour refuser une annonce de validation, pas pour établir quelle hauteur réelle est correcte.

L'inspection classe d'abord les problèmes qui changent la lecture du bâtiment : orientation des volées, bouche du passage, hauteur du chant et garde-corps, avant les accents de matériau. Aucun bon résultat sur un de ces éléments ne rachète une dégradation forte d'un autre. Le bois est un indice d'apparence et de continuité du volume, pas une règle de dimensions. Les gabarits de fenêtres, seuils et bordures sont des repères relatifs, pas des mètres supposés. Sur P2, le terrain à niveau réduit l'écart de direction de la bordure dessinée d'environ 1,9° et 3,2° selon les deux caméras. Le choix de l'axe de la rue et le niveau réel restent inconnus ; le gain local ne valide pas un terrain plat.

## Cycle 3 : remonter du bord visible à l'hypothèse spatiale

L'[audit des photographies de l'escalier](experiments/relative-stair/README.md) retrouve deux tracés bas cohérents dans P3 et P5. Dans P5, le tracé haut partiel change de direction projetée de **79,6°** par rapport au tracé bas. Les couloirs sont revus sur les originaux, puis contrôlés par contraste sur des pixels réservés et segments LSD. Des bandes sont visibles au pied ; **on ne déduit pas le nombre de marches, le rapport de longueurs, ni la dimension du palier** de parties masquées.

Un [second essai](experiments/relative-appearance/flight-direction.json) croise les plans de projection de deux bords repérés en P3 et P5. Les familles de caméra donnent des orientations et des rapports course/élévation différents. Une seule des huit combinaisons place le départ représentatif sur le terrain déjà modélisé. Les contrôles P4 réservés ne résolvent pas le désaccord. Une variante à trois marches symboliques en haut au lieu de deux reste visible dans la comparaison mais se dégrade sur l'orientation haute P5 ; aucune préférence de circulation ou longueur réelle n'en découle.

## Transfert et reproduire

[Contrôle public Sceaux et Herz-Jesu](experiments/relative-public/README.md) : six photos, deux résolutions. Le mode projectif améliore les médianes de reprojection des quatre vues obliques réservées par rapport à l'affine, sans améliorer tous les rapports de fenêtres et de portails. Cela confirme qu'un bon score global peut masquer une mauvaise proportion locale. Les repères masqués sont exclus. Aucune profondeur métrique déduite ni correction propriétaire chargée.

- [Mesures et classement](experiments/relative-appearance/results.json)
- [Jardin : comparaison de modèles sans photographie](experiments/relative-appearance/render-only-P3.webp)
- [Escalier : comparaison de modèles sans photographie](experiments/relative-appearance/render-only-P5.webp)

Le PDF de comparaison associe les originaux aux rendus. Il est destiné à la conversation privée ; **les photos ne sont pas incluses dans les nouveaux commits**, et aucune inférence externe ne les a reçues.

```bash
PYTHONPATH=backend:. python -m scripts.benchmark_relative_appearance --output /tmp/proportions
PYTHONPATH=backend:. python -m scripts.audit_relative_flight_direction --output /tmp/directions.json
PYTHONPATH=backend:. python -m pytest -q tests/test_relative*.py
```

Suite utile : verrouiller la position de la bouche à partir de repères indépendants de la terrasse et ajouter une contrainte d'identité sur le bord haut. Sans cette distinction de profondeur, améliorer une vue de jardin peut dégrader la ressemblance du raccord dans l'autre vue.
