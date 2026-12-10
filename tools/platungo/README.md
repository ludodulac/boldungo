# PLATÜNGO — premier tableau en relief

**Cycle 2 :** [trois directions et trois formats](STUDIO.md), [analyse optionnelle du portrait](PORTRAIT.md), [les quatre techniques LEGO de référence](REFERENCES.md). Ce document conserve le premier cycle comme point de comparaison.

Prototype indépendant de la reconstruction des maisons. L'objectif est un tableau LEGO de face, dans un cadre LEGO. L'entrée reste locale. La photo source, les rendus et les modèles artistiques de l'essai utilisateur ne sont pas inclus dans le dépôt.

## Ce qui fonctionne

- Convertit l'image RGB en gamme LEGO utilisée par des pièces réellement référencées dans les tables `data/raw` de BOLDÜNGO. Détecte certaines petites bandes sombres d'encodage, conserve le rapport d'aspect avec recadrage centré, repère contours et groupes de couleur, sépare par propagation le fond des zones chaudes, sombres ou enclavées.
- Compare un témoin plat, un relief compact en paliers et un relief sculpté à tuiles incurvées, pièces rondes, quartiers, grilles et cylindres. Les zones de même couleur ou hauteur sont groupées avec de vraies pièces de plusieurs tenons. Une brique remplace trois couches de plaques uniquement à volume extérieur constant.
- Pose des plaques 8×8 puis une peau décalée qui relie leurs joints. Cadre noir et bleu foncé entièrement en pièces. Les ouvertures laissées par les pièces rondes restent sur un fond de la même couleur, et les côtés du cadre restent en escalier, rien n'est collé au tableau. Le compte exact de pièces et la nomenclature sont exportés avec le modèle.
- Pour chaque variante, contrôle l'occupation, les appuis sous chaque empreinte et la connexité par tenons. Le vérificateur indépendant réouvre les LDR, compare placements et inventaire, recharge les pièces LDraw via le moteur BOLDÜNGO et vérifie par rayons le volume disponible sous chaque embase et les tenons déclarés. Le rendu Blender parse le fichier LDR final et utilise sa géométrie réelle. Les variantes sont assemblées à plat, sans SNOT ni éléments en porte-à-faux.
- Une correction **facultative et explicitement guidée** peut imposer une tuile 1×1 réelle sur une cellule saillante. Elle s'ajoute à la variante automatique au lieu de l'écraser. Exemple de format : `[[12,8,0,"98138"],[11,8,15,"3070b"]]` (colonne, ligne, couleur LDraw, pièce supérieure; grille intérieure).

## Utilisation

À la racine du dépôt, avec Python 3, Pillow, NumPy et au besoin pytest :

```sh
python tools/platungo/platungo.py image.jpg sortie --width 56 --height 40
python tools/platungo/verify_ldraw.py sortie /chemin/ldraw
blender -b -t 2 --python-exit-code 1 --python tools/platungo/render.py -- /chemin/ldraw sortie/sculpted.ldr
python -m pytest -q tools/platungo/test_platungo.py
```

Les dimensions incluent un cadre de deux tenons : largeur/hauteur multiples de 8 (jusqu'à 160). Le bloc généré pour le rendu est regroupé par matériau ; l'éditable est le fichier `.ldr` (par exemple à ouvrir dans BrickLink Studio ou un éditeur LDraw avec les pièces officielles). Les `STEP` structurent les couches, **pas** des instructions relues. La commande de rendu accepte ensuite `face`, `relief`, `rasante`.

Source de la géométrie et du nuancier : [bibliothèque officielle LDraw](https://library.ldraw.org/), pièces créditées à leurs auteurs LDraw ; les fichiers de pièces ne sont pas redistribués ici. L'exemple d'inspiration est le [LEGO Art 31212 La Voie lactée](https://www.lego.com/en-fr/product/the-milky-way-galaxy-31212). Les références de couleur/pièce sont attestées dans le catalogue local, sans garantie de stock, prix ou compatibilité avec tous les éditeurs.

## Premier essai, silhouette couleur photographique

Le témoin plat a nécessité 2265 pièces ; les paliers, 1730 ; le relief automatique, 2083 ; le relief retouché à partir de dix cellules repérées sur la photo, 2092. Cadre à 56×40 tenons (environ 44,8 × 32 cm), épaisseur nominale maximale 28,8 mm pour la version relief, 22,4 mm de hauteur maximale au-dessus des deux couches de fond et 16 mm entre le niveau d'art le plus bas et le capuchon le plus haut. La forme incurvée réelle varie à l'intérieur d'une pièce. Les contrôles numériques n'ont signalé ni chevauchement ni pièce sans appui. Les contre-tests rejettent une collision, un tenon absent et une tuile empilée directement sur une tuile.

La comparaison de face a révélé que le moyennage de couleur effaçait les pupilles et retenait un fin liseré noir du fichier source. Après suppression du liseré et retouche ciblée, les pupilles réapparaissent dans la version guidée. Chapeau et veste gagnent en volume ; le tracé du sourire, les mèches et les contours fins restent simplifiés. Le relief reste une interprétation locale dépendante de couleur/contraste, pas une compréhension fiable d'une personne ou de la profondeur d'une scène. Pas de test physique, de validation de charge ni de fixation murale ; tester d'abord à plat, ne pas suspendre sans validation spécifique. Aucun achat recommandé à ce stade.

## Atelier contours

[Contours Bézier, modules sculptés et raccords latéraux](CONTOUR_WORKSHOP.md).
