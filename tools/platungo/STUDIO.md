# PLATÜNGO Studio : contours et reliefs de deuxième génération

À partir de la **même** photo entrée localement, Studio produit trois maquettes différentes, sur trois formats essayés ici. La bibliothèque officielle LDraw, les couleurs/pièces BOLDÜNGO et la liaison mécanique contrôlée sont communes ; les profils et les familles mécaniques ne le sont pas.

## Chaîne expérimentale automatique

1. Retirer seulement les courtes bandes d'écran sombres, puis recadrer le même rapport que l'aire intérieure. Les couleurs viennent de couples pièce/couleur attestés dans le catalogue local (pas un relevé de stock).
2. Conserver un raster de travail de plus de 500 pixels de côté. Rechercher des îlots sombres compacts **majoritairement entourés de clair** dans un environnement chaud. Les motifs suffisamment convaincants deviennent des incrustations sombres sur halo clair au lieu d'être noyés dans le moyennage. Sur cet essai, les deux marques observées correspondent aux pupilles. Une petite arête sombre de la bouche a été écartée en exigeant une vraie fermeture du halo, contrôle visuel sur les trois formats. Ce n'est pas un détecteur d'identité ou une reconnaissance universelle du visage.
3. Distinguer les familles de matière claires, brunes, rouges et sombres, les incrustations claires et le fond. Exporter palette, composantes, limites et rôles des voisins dans `analyse.json`. Les couleurs ne suffisent pas à nommer des objets (cheveux, bord de chapeau, ombres) avec certitude.
4. Utiliser un champ de hauteur par distance aux limites et par famille. Les tuiles triangulaires 35787 et angulaires 14719 traitent des transitions 2×2 : elles utilisent trois positions de contact et réservent l'empreinte complète dans la vérification conservatrice. Les courbes et pentes sont tournées vers la pente ou la limite, pas affectées au hasard. De larges tuiles lisses couvrent les zones calmes.
5. Conserver un cadre et une peau arrière à joints décalés communs. Poser des briques compactes là où trois couches de volume étaient remplies. Vérifier appuis continus, graphes de connexion, géométrie des emboîtements typiques et cohérence des inventaires.
6. Regarder les rendus calculés à partir des **véritables fichiers LDraw exportés**, de face, de trois-quarts, en profil et détail. La première passe laissait des triangles dispersés dans les demi-teintes du visage et des anneaux sur presque tout le ciel. La passe retenue calme les petites transitions près des yeux et raréfie le fond texturé loin des épaules du sujet et des nuages. Le rendu dont le contour est plus visible ne promet pas une profondeur réelle mesurée dans la photographie.

## Profil et coût en pièces (pas de prix)

Format = extérieur, cadre inclus. Pour le format 56×40, la hauteur du point d'art culminant **à partir de la face des deux plaques de fond** (calcul sur l'enveloppe des meshes LDraw) vaut **16,0 mm en lisse, 25,44 mm en texturé, 44,8 mm en sculpté**. Épaisseur totale inclusive : **22,4 / 31,84 / 51,2 mm**. Un angle de vue plus rasant n'amplifie pas la vraie épaisseur.

| Tenons | Dimensions | Lisse | Texturé | Sculpture |
|---|---:|---:|---:|---:|
| 48 × 32 | 38,4 × 25,6 cm | 1493 | 1753 | 2058 |
| 56 × 40 | 44,8 × 32,0 cm | 2109 | 2514 | 2844 |
| 72 × 48 | 57,6 × 38,4 cm | 3007 | 3759 | 4023 |

- **Lisse.** Grandes surfaces calmes, quelques bords arrondis et vrais biseaux de transition. Lisibilité frontale. Le détail reste limité par la grille.
- **Texturé.** Rythme ponctuel d'anneaux et cônes dans le ciel et les nuages, grilles sur les matières éligibles, tuiles et pentes angulaires le long du contour. À 56×40, 35 cônes et 228 pentes angulaires.
- **Sculpture.** Le fond reste bas ; front, bras, chapeau, cheveux, cou et vêtement s'étagent à travers la profondeur du champ. Le volume participe à l'image, mais l'ombrage et les gradins deviennent plus visibles. À 56×40, 200 pentes courbes et 242 angulaires. Le raccord des mèches et le dessin des dents restent imparfaits.

## Vérification mécanique et prudence

Les neuf modèles passent le contrôleur modulaire puis la lecture indépendante des .ldr, nomenclatures, enveloppes réelles et sondes des cavités d'emboîtement. Le contrôle réserve les volumes affinés de manière conservatrice ; ne pas le présenter comme un essai d'emboîtement, de rigidité ou de tenue murale. Aucun achat ni stock validé. Les formats grands ou lourds sont à poser/contrôler à plat en prototype avant de réfléchir à une suspension.

Le banc **SNOT** indépendant connecte une plaque 3022 au support 87087 et sa perpendiculaire 3070b. On mesure le plan et la couronne du tenon latéral dans la vraie géométrie, puis on demande au moteur la connexion compatible et vérifie que le même montage déplacé latéralement de 2 LDU est refusé. Ce n'est pas une validation des techniques SNOT en général. **Aucune** connexion latérale n'est placée dans les neuf tableaux : la voie latérale dégagée et un sous-assemblage robuste demandent encore une planification avec des interfaces indépendantes du portrait.

## Reproduction locale

```sh
python tools/platungo/studio.py image.jpg sortie --width 56 --height 40
python tools/platungo/verify_ldraw.py sortie /chemin/ldraw
blender -b -t 2 --python-exit-code 1 --python tools/platungo/render.py -- /chemin/ldraw sortie/lisse.ldr face relief profil detail
python tools/platungo/snot_probe.py /chemin/ldraw sortie/banc-snot
python -m pytest -q tools/platungo/test_platungo.py tools/platungo/test_studio.py
```

Dépendances Studio : NumPy/Pillow/SciPy. Les LDR sont éditables unité par unité, avec un export par style et format ; les `STEP` par couche ne remplacent pas une notice testée. Voir [références d'atelier](REFERENCES.md). L'image utilisée pour la comparaison n'est jamais copiée dans Git. Aucun service d'analyse externe.
