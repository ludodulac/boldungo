# Terrain : indices d’image et hypothèses 3D

Un segment visuellement incliné ne donne pas une pente. Le module distingue
indices 2D (bordure, contact mur/sol, seuil, peinture et poteau), échantillons
3D de surfaces, qualité du repère vertical et indépendance du contrôle.
Une couche de provenance refuse les entrées étiquetées propriétaire ou
source inconnue. Une pente en unités relatives n’est ni une cote, ni une
mesure de gravité ni une validation de sécurité.

Le moteur gèle quatre solutions sur le groupe de réglage : plateau, plan
incliné, pente avec changement continu et différence de niveau. Il refuse
d'adopter une rupture si des photos distinctes n'observent pas les deux
côtés avec un gain suffisant sans dégrader les groupes de contrôle.

## Essai public : transfert entre photos

| Bâtiment | Points stéréo candidats au sol, réglage | Points stéréo candidats au sol, réserve | Proposition |
|---|---:|---:|---|
| Sceaux | 19 / 7 690 | 1 / 375 | niveau local provisoire |
| Herz-Jesu-P8 | 163 / 11 718 | 1 / 69 | niveau local provisoire |

Les points appariés par SIFT sont filtrés dans des masques locaux
SegFormer, pas par l'accord au plan. Aucun modèle n’est confirmé sur un
seul point. À Herz-Jesu, le modèle à saut améliore même l'erreur de ce
point isolé, mais il n’en reste aucun de l’autre côté du saut. À Sceaux,
les deux vues réservées sont localisées dans le repère des poses de
réglage, mais ni elles ni leurs nouvelles correspondances n’entrent dans
le calcul des surfaces. À Herz-Jesu on réemploie les matrices publiées.
L’axe vertical est une moyenne d’axes de caméras, non une référence
gravitaire.

```bash
PYTHONPATH=backend:. python -m scripts.audit_spatial_public_terrain \
  --sceaux /chemin/vers/sceaux/images --herz /chemin/vers/herzjesu_dense/urd \
  --segformer-local /chemin/vers/segformer-b0-ade20k --out /tmp/terrain.json
```

Dépendances expérimentales : OpenCV, pycolmap, SciPy, Pillow,
Transformers et PyTorch CPU. Sources des jeux :
[openMVG Sceaux](https://github.com/openMVG/ImageDataset_SceauxCastle),
puis C. Strecha et al. (CVPR 2008)
[Herz-Jesu-P8, EPFL](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html).
Photos et poids ne sont pas inclus dans les résultats.

## Maison expérimentale

Cinq photographies, mêmes masques ADE20K que l'expérience précédente,
segments LSD hors réseau : 7 propositions de bordure, 6 propositions de
contact de soubassement, aucun seuil ou poteau ne passe ce filtre. Sur P2,
les deux directions des segments de bordure atteignent 23,5°–32,3°
dans l'image, les deux lignes de soubassement 2,7°–7,1°. Elles pourraient
correspondre à des directions 3D différentes, et ne prouvent pas deux
pentes physiques. Ni cote propriétaire, ni ligne de peinture confirmée,
ni mesure de niveau ne sont introduites dans le calcul.

Pour reproduire les agrégats privés sans exporter de coordonnées : charger
les cinq rasters au moyen de `PIL.ImageOps.exif_transpose`, dans le même
ordre et aux mêmes dimensions que les tableaux `semantic_labels` de
`scripts.audit_architectural_depth`. Appliquer
`architectural_image_cues.line_segments(rgb, max_count=240)` puis
`classify_raster_ground_edges(lines, semantic_labels)`. N’enregistrer que
le nombre de lignes, le nombre de candidats par rôle et l’intervalle des
angles dans l’image. Les segments de bordure ou de soubassement ne sont
pas des correspondances entre vues ; la comparaison de leurs angles ne
suffit donc pas à établir une géométrie commune.

Contrôle supplémentaire à Herz-Jesu : stéréo dense SGBM rectifiée, cohérence
gauche/droite et masque du sol, puis dédoublonnage par voxel. L'ajustement
dispose de **3 595 candidats**, mais la paire réservée n'en laisse **aucun**
pour le sol. Le choix de modèle reste donc provisoire. Densifier le groupe
d'ajustement ne remplace pas un contrôle indépendant.
