# Ajuster l'appareil sans déplacer le bâtiment

Expérience locale sur la géométrie de référence figée au commit `711964d`. Les
coordonnées world sont dans la scène d'origine (X est, Y nord, Z haut).
Pinhole : pixels carrés, point principal au centre, distorsion non estimée.
La focale est une hypothèse balayée entre 0,56 et 2,8 largeurs d'image ;
la translation n'est exprimée qu'en unités du modèle conditionnant le résultat.

Pour chaque photo, on ajuste quatre coins de la fenêtre haute et deux extrémités
de la rive de **mur** (proxy simplifié de la sous-face de toit dans la maquette
figée). Ces marques manuelles ne sont pas un relevé de l'architecte, notamment
près des masques végétaux ou du débord de toiture. Ni jambage de palier, ni coin
ou poteau de terrasse, ni nez de marche n'ajustent la caméra. Le score de ces
témoins n'est calculé qu'ensuite et peut faire rejeter une pose qui améliore les
seuls points d'apprentissage. Le coût robuste équilibre les familles de points.

Trois tours : pose libre, côté du mur contraint d'après le côté visible,
puis ajout des propositions d'orientation obtenues automatiquement. La pose
libre met à tort P4/P5 à l'est. La contrainte visible les maintient à l'ouest,
mais le modèle existant et ses proportions approximatives imposent des tensions.
Le témoin P4 est particulièrement révélateur : l'ancienne caméra alignait
assez bien deux repères de l'annexe, mais pas la maison, ce n'est pas une
calibration non plus.

| Vue | Hôte initial → contraint (RMS, px) | Témoins initiaux | Pose libre | Pose contrainte | + directions auto |
|---|---:|---:|---:|---:|---:|
| P3 | 53,97 → 10,25 | 111,43 | 132,94 | 132,94 | 119,05 |
| P4 | 114,89 → 25,28 | 4,20 | 239,88 | 67,66 | 31,38 |
| P5 | 79,02 → 13,01 | 110,60 | 235,92 | 85,64 | 84,09 |

Les rendus et surimpressions ont été revus visuellement. Les poses améliorant
un indicateur restent rejetées comme calibration : P4/P5 approchent le sol
ou la focale maximale du domaine lors de l'ajout automatique des
directions ; P3 reste moins bon sur les témoins. Le bâti n'est jamais déformé
pour améliorer l'alignement photo.

LSD local, longueur, inclinaison et contraste relatif proposent l'arête
toit/ciel et des verticales, réutilisant l'extracteur du dépôt. La rive
**toit/ciel** n'est pas la rive **sous-face/mur** : les mélanger induit un
biais systématique, particulièrement dans P4. Comparés après coup à une
marque manuelle distincte, les meilleurs candidats toit/ciel sont rang 1
dans les trois images entières (0,36/0,44/1,31 px de distance moyenne
à la ligne, 85/100/71 % de recouvrement). La verticale éloignée de la
maison apparaît aux rangs 1/6/7 dans une zone sommaire de bâtiment ; la liste
contient aussi des fenêtres et du voisinage. Le classement n'identifie
donc ni le mur ni l'arête physique de façon garantie. L'expérience avec
directions suppose provisoirement que le premier bord de toit est orienté
comme la façade. Aucun apprentissage invérifiable ni données externes ;
les images et surimpressions restent hors Git.

Reproduction locale (OpenCV, NumPy et SciPy ; `p3.jpg` 710×320,
`p4.jpg` et `p5.jpg` 319×710 : réductions des originaux à 710 pixels
au plus sur le grand côté, sans recadrage) :

```sh
PYTHONPATH=backend python docs/experiments/camera-refinement/run.py /chemin/photos /tmp/surimpressions > /tmp/poses.json
PYTHONPATH=backend pytest -q tests/test_frozen_camera.py
```

La sortie pose est OpenCV `rotation_rows` world→camera, axe Z avant ;
pour Blender, utiliser `R.T @ diag(1,-1,-1)` dans la rotation world,
position `center`, et focale horizontale en mm = `focal_px*sensor_width/largeur`.
Ces paramètres sont des hypothèses conditionnelles, pas un relevé métrique.
