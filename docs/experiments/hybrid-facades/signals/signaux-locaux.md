# SAM à points ciblés et géométrie locale MoGe

Ce banc compare des masques SAM 2.1 Hiera Tiny à 10×10 points automatiques
(grille existante de 73fe324) et à une sélection par points positifs et
négatifs. Le second cycle public ajoute une boîte visuelle à chaque cible.
La segmentation choisie est celle au score SAM maximal, sans utiliser les
points de contrôle. Le meilleur masque automatique est sélectionné *avec*
les points de contrôle : c’est une enveloppe haute de cette performance, pas
un sélecteur d'usage. Dix points positifs et dix négatifs sont évalués
pour chaque cible. Ils ne constituent ni un masque de vérité exhaustif ni une
mesure sur un grand jeu de données. Le deuxième cycle Herz réutilise les
points de contrôle pour comparer les deux interfaces, après avoir découvert
l'échec du premier sur cette photo ; le test château est une nouvelle image.

SAM et MoGe n’affirment pas qu’un objet est un jambage, une fenêtre ou un
mur, ni qu'un contour doit être une seule surface. L’expérience MoGe ne
calibre pas les vues privées : chaque point est dans le repère caméra de
sa photo. Elle réutilise le contrôle damier existant de
`brickhouse.vision.depth_plane_bridge` à 1,2 % de la profondeur médiane
prédite. Les normales prédites et les plans sont issus des mêmes images et
du même réseau, ce ne sont donc pas des capteurs indépendants. Les contours
levés sur un plan sont des propositions éditables ; ne reprendre en aval que
les candidats locaux et auditer visuellement les relations architecturales.

## Reproduire sur photographie publique

Les scripts héritent du garde système `deny_network` (seccomp Linux,
EPERM vérifié avant lecture des données pour SAM **et** MoGe). Préparer les
poids et les dépendances avant l'exécution, puis ne donner qu'un chemin local.
Python 3.12, Torch 2.15 CPU/FP32, deux threads. Modèles :
- SAM 2.1 Hiera Tiny, code `2b90b9f5ceec907a1c18123530e92e794ad901a4`,
  poids SHA-256 `7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69`.
- MoGe-2 ViT-S normals, code `74fbce054ebed49800de42d0ad0e83495065719a`,
  utils3d-moge `62f09d58509485564e24d5d9f6aac9ee9ebc0c37`, fiche
  [MIT](https://huggingface.co/Ruicheng/moge-2-vits-normal), poids SHA-256
  `79a16621928c2bf0ed04659218c55c01075e950507f40bb3332fb4c873d3e1dc`.
- L’ancienne expérience fournit `sam_local.py` et `other_moge.py`. Le script
  des plans utilise `PYTHONPATH=backend` à la racine du dépôt.

Avec les chemins vers les images publiques EPFL [Herz-Jesu-P8 (image 0000)
et Entry-P10 (image 0001)](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html) :
```bash
python run_sam.py --guard ../technology-review --weights /chemin/sam.pt \
  --out /tmp/epfl-sam --probes probes.public-r2.json H0=/chemin/herz/0000.png E1=/chemin/entry/0001.png
python run_moge.py --guard ../technology-review --weights /chemin/moge.pt \
  --out /tmp/epfl-moge --truth /chemin/herz H0=/chemin/herz/0000.png \
  H1=/chemin/herz/0001.png H2=/chemin/herz/0002.png
PYTHONPATH=../../../backend python fuse_local.py --regions regions.public.json \
  --depth-dir /tmp/epfl-moge --mask-dir /tmp/epfl-sam --out /tmp/epfl-planes.json
```

Ne pas versionner les originaux, annotations privées, annotations projetées,
masques, cartes, poses ni contours de la maison. Seuls les résultats agrégés
sont exportables au dépôt. Aucun ancien croquis ou cote propriétaire n'est
utilisé dans cette expérience.
