# Atelier PLATÜNGO : partir du contour plutôt que du pixel

## Ce qui a changé

Cette expérimentation ne prend pas une miniature en entrée. Elle compile des
linéaires et des cubiques de Bézier, tracés à l'échelle de l'image et regroupés
par ouvrage sur le cas Luffy : chapeau, mèches, yeux, sourire, oreille, nez et
enveloppe du visage. Les tracés restent **guidés manuellement**, pas une
segmentation automatique. L'ordre des couches exprime les occultations, et
les profondeurs distinctes sont des choix de sculpture, pas une profondeur
mesurée ni une fonction des couleurs. Le compilateur ne connaît ni le
personnage ni l'image : le même schéma s'applique à des contours d'un autre
sujet. Les tracés du cas réel ne sont pas inclus dans le dépôt.

Les intersections entre les contours échantillonnés à leur précision source
et des empreintes de poses sont calculées par découpage polygonal. Le réseau
de coordonnées de tenons n'intervient qu'à ce stade, pour proposer des sièges
et des appuis. Réserver une empreinte complète autour d'une diagonale empêche
de mettre une deuxième pièce à travers son volume non carré. Une profondeur
commune par sous-surface permet de grandes tuiles plutôt que de texturer chaque
petit changement de couleur. Le maillage réel est relu à partir du fichier
LDraw exporté avant toute visualisation.

## Exécuter

```sh
python tools/platungo/contour_workshop.py contours.json sortie
python tools/platungo/verify_ldraw.py sortie /chemin/ldraw
python tools/platungo/side_contour.py sortie/faces-contours.json /chemin/ldraw snot/faces-snot.ldr 17,27 16,27 16,26 17,28
python tools/platungo/bracket_trial.py /chemin/ldraw snot/banc-bracket
python tools/platungo/hinge_sections.py /chemin/ldraw snot/banc-charniere.json
blender -b -t 2 --python-exit-code 1 --python tools/platungo/render.py -- /chemin/ldraw snot/faces-snot.ldr face relief profil
PYTHONPATH=tools/platungo python -m pytest -q tools/platungo
```

Créer au préalable le dossier `snot`. Il reste distinct de `sortie` : la
jonction latérale a son propre vérificateur de géométrie, et l'audit des pièces
à appuis verticaux ne sait volontairement pas la relire comme telle. Les
coordonnées facultatives de la commande permettent de ne chercher un ajout
latéral que dans un ouvrage choisi ; ce sont des coordonnées de montage
pour cet essai, non un paramètre du moteur d'interprétation.

Le JSON d'entrée contient `origin:[x,z]`, `extent:[w,h]`, `regions` dans
l'ordre d'occultation. Chaque région contient `module`, `color` LDraw,
`depth` en plaques à partir du dos, et `path` (premiers x,z ; segments
suivants x,z ou deux contrôles et une extrémité de Bézier). Options
`finish:"round"`, `core_color`, `curved:false`, `edge:false`.
Le SVG conserve les coordonnées d'origine ; il ne décrit pas une notice.

## Résultat expérimental

Une première relecture des maquettes réelles a révélé une pupille perdue et
des encoches brunes qui faisaient lire le sourire comme des dents manquantes.
La révision sépare les petites pupilles rondes à appui clair, conserve la
continuité blanche entre les rangées et étudie les courbes et diagonales avec
des pièces dédiées. Elle conserve une mèche passant devant le front, l'oreille
en arrière du visage et l'arc du chapeau autour de l'ensemble.

Les sept études sont posées sur leurs propres petits supports. Dans le
visage assemblé, toutes les pièces du relief sont reliées au support commun ;
les études seules ne constituent pas des modules interchangeables du modèle.
Le modèle s'abstient de prolonger vers les bras, les vêtements et le décor :
la mâchoire, le bord du chapeau et certaines mèches restent trop en marches,
le sourire trop massif, et le nez et l'oreille peu détaillés.

- Le module intégré `87087` → `3070b` conserve les deux liaisons verticales
  de la brique qu'il remplace. La liaison latérale est mesurée sur les mailles ;
  un décalage de 2 LDU est refusé. L'enveloppe de la pièce latérale ne
  rencontre aucune autre enveloppe. Ni résistance ni fatigue certifiées.
- Sur le banc indépendant `99781`, la tuile 1×2 reprend les deux tenons du
  bracket. Décalée de 2 LDU elle ne se connecte plus. Ce montage plus large
  n'est pas utilisé dans la sculpture.
- Les deux moitiés de la charnière `2429/2430` ont été tournées autour de leur
  axe sur un banc numérique. À 0° et +30°, l'échantillonnage extérieur au pivot
  ne voit pas de recouvrement ; à −30°, il en détecte 1 367 échantillons, et à
  −60°, 2 467. Les contacts du pivot et le balayage complet ne sont pas
  validés ; aucune charnière à angle libre n'est intégrée.
- La relecture des LDraw à appuis verticaux vérifie les inventaires, les
  positions, les enveloppes et les cavités typiques. L'assemblage et le
  maintien en main restent à tester, et cette expérience n'établit aucune tenue
  murale ni disponibilité commerciale actuelle.

Sources géométriques : [LDraw, bibliothèque officielle](https://library.ldraw.org/),
[format LDraw](https://library.ldraw.org/documentation/ldraw-file-format/ldraw-file-format-specification),
[pièce 87087](https://library.ldraw.org/parts/13106). D'autres références
artistiques sont conservées dans [l'atelier Studio](STUDIO.md).
