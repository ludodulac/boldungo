# Transfert des proportions relatives sur deux bâtiments publics

Trois photographies par bâtiment, deux largeurs d'analyse (655 et 1 000 px). Le
château de Sceaux vient du [jeu openMVG](https://github.com/openMVG/ImageDataset_SceauxCastle) ;
le portail de Herz-Jesu du [jeu dense multivue de l'EPFL](https://www.epfl.ch/labs/cvlab/data/data-strecha/).
Aucune photographie privée ni correction du propriétaire n'entre dans ce test.

Des repères publics ont été relevés approximativement ; les correspondances
SIFT dans leur voisinage ne participent pas à l'ajustement entre vues. Ce sont
donc des **repères réservés**, pas des photos totalement exclues de l'estimation
de la perspective. Le front de référence fixe un repère de comparaison, pas le
plan métrique du bâtiment. Les rapports entre longueurs projetées ne supposent
ni taille standard ni facteur de conversion en mètres.

À la largeur 1 000 px, médiane des écarts sur les repères réservés visibles,
rapportée à la largeur de l'image :

| Bâtiment / vue | Affine | Projectif |
|---|---:|---:|
| Sceaux 7101 | 6,45 % | 4,05 % |
| Sceaux 7108 | 12,07 % | 6,65 % |
| Herz-Jesu 0002 | 3,76 % | 1,64 % |
| Herz-Jesu 0007 | 2,28 % | 2,24 % |

Une meilleure position moyenne n'entraîne pas nécessairement de meilleures
proportions. Sur Sceaux 7108, l'écart de rapport porte/fenêtre passe de
19,9 points sans recalage à 6,9 en projectif ; sur Sceaux 7101, celui des
fenêtres adjacentes se dégrade de 5,0 à 9,3 points. Sur Herz-Jesu 0002, le
rapport statue/jambage est **écarté** parce que sa borne est partiellement
visible. Les reliefs, les approximations de saisie et la proximité de la
frontalité limitent l'interprétation : ces mesures ne valident ni la profondeur
ni la géométrie des parties cachées. Le changement de méthode est utile pour
tester la projection, mais ne justifie pas une correction géométrique
automatique sur chaque élément.

Voir les [mesures agrégées](results.json), qui ne contiennent ni photo, ni
point d'ajustement, ni matrice de recalage.

```bash
PYTHONPATH=backend:. python -m scripts.audit_relative_public \
  --sceaux /chemin/vers/sceaux/images \
  --herz /chemin/vers/herzjesu_dense/urd \
  --output /tmp/relative-public.json
PYTHONPATH=backend:. python -m pytest -q tests/test_relative_public.py
```
