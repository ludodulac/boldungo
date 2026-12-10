# Une maison contemporaine, trois lectures
**Maison familiale individuelle construite en 2022 dans le Bliesgau.** Dossier expérimental destiné à approfondir un seul bâtiment réel depuis des photographies couleur au niveau du sol. Ce n'est pas le résultat d'une reconstruction automatique. L'échelle du fichier est arbitraire.
[Architecte Roman Morschett](https://roman-morschett.com/work) · [Galerie, photos © Rory Gardiner](https://www.archdaily.com/1019811/bliesgau-house-roman-morschett)
## Lecture photographique
Les numéros G correspondent aux suffixes des photos RM_WIB ; voir `sources.json` pour les fichiers et leurs empreintes. L'image G05 prise de l'autre côté d'une rue plus haute n'est qu'un contrôle contextuel, pas une vue aérienne. Aucune cote ni plan d'architecte, aucune photo privée dans les entrées de construction.
| Vue | Indice exploité | Ce qu'elle ne fixe pas |
|---|---|---|
| G01 | L'égout continu côté gauche change de hauteur; galerie sur appuis et bord du platelage derrière l'escalier. | Hauteurs réelles ou appuis masqués. |
| G03, G08, G11 | À l'extrémité côté abri, les poteaux précèdent un mur plein reculé sous la même toiture; la galerie latérale reste visible de l'autre côté du volume. | Profondeurs exactes de l'abri et du pignon. |
| G04, G06 | Seuil de rue indépendant du terrain jardin, baie d'entrée avec vantail et vitrage fixe, petits châssis distincts; la ligne d'égout rue ne porte pas la rupture visible au jardin. | Distribution des pièces et étalonnage métrique. |
| G09, G12, G13, G15 | Galerie et terrasse couverte à des niveaux différents, niveaux intérieurs également distincts; la galerie reste un passage plutôt qu'une simple rive de façade. | Nombre de marches extérieures à la liaison et qualification réelle des seuils. |
| G10 | Cadre circulaire et vitrage visible près du pignon. | Partie haute du pignon derrière l'arbre et position précise de la fenêtre. |
| G02 (après gel) | Baie basse plus large, presque jusqu'au platelage; fond de béton: les appuis ne sont pas un volume de maison. | Géométrie complète cachée; le nombre des appuis n'est pas démontré. |
## Itérations
1. Le premier modèle utilisait un bout fermé, une couverture uniforme et une masse sous le platelage. Les rendus montrent immédiatement qu'il manque le vide de l'abri et que le jardin est traité comme une seule altitude.
2. On construit l'abri en retrait sous sa toiture, les assemblages de la galerie sur appuis, et deux hauteurs de platelage. Après avoir figé cette première reconstruction spatiale (empreinte dans le manifeste), G02 est ouverte; elle ne valide pas les dimensions.
3. Reprise du dessin: élargir la baie inférieure; organiser le plancher bas et ses appuis; garder l'égout rue continu et n'introduire la variation de rive qu'au jardin; séparer le passage d'entrée et sa vitrine; ménager un passage en coupe avec de vrais supports de marche. Ce dernier modèle est guidé par G02, et n'est donc pas vérifié indépendamment par cette image. Les six états Blender sont sauvegardés séparément.
La profondeur des pièces, le point de contact réel entre jardin et marches, le détail du raccord de toiture côté jardin, le nombre exact de châssis côté rue sous les arbres et la mécanique de l'escalier entre les deux platelages restent des **hypothèses dessinées**. L'extérieur est modélisé en pièces éditables; l'intérieur au-delà des seuils n'est pas reconstitué.
## Vérifications reproductibles
`build.py` produit le JSON (agrégats de murs/béton, vitrages, marches, charpente, pas un nuage de points). Les interprétations ont été saisies par observation directe, et les vérifications sont automatiques. Utiliser :
```sh
python docs/experiments/one-house/build.py /tmp/bliesgau
PYTHONPATH=backend python docs/experiments/one-house/inspect_house.py /tmp/bliesgau
blender -b -t 2 --python-exit-code 1 \
  --python docs/experiments/contemporary-surfaces/render_house.py -- /tmp/bliesgau 2 1 2 3 4 5 6
```
Le contrôle des cheminements réutilise l'enveloppe balayée et les surfaces bornées. Il lit les vraies faces, pas des chemins idéaux sur une grille. Les trois trajets du modèle passent (rue → seuil, volée jardin → galerie, liaison galerie → terrasse); inclure une paroi devant la porte bloque le premier trajet et la même paroi d'état inconnu rend le résultat indéterminé. Les approches invisibles ne sont pas testées. Le modèle a lui-même été corrigé : un faux seuil de menuiserie traversait le passage et le dernier saut de l'escalier n'avait pas la même hauteur que les autres.
La caméra est réestimée indépendamment pour chaque hypothèse sur G06; 6 repères d'ajustement et 4 repères réservés à deux petites fenêtres. Tous les RMS d'ajustement dépassent le seuil de 15 px, cette vue peu oblique ne suffit pas à valider la profondeur. Pas de modèle déclaré gagnant sur le score, pas de cotes, pas d'avis sur la sécurité réelle. Voir `results.json`.
