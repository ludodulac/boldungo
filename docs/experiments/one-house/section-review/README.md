# Bliesgau : proportions et niveaux, un quatrième état

Même maison familiale (2022), même dossier photographique. La photographie
[G01](https://images.adsttc.com/media/images/66b2/8e67/af7a/b000/018f/9bf4/medium_jpg/RM_WIB_01.jpg)
et [G12](https://images.adsttc.com/media/images/66b2/8e69/af7a/b000/018f/9bff/medium_jpg/RM_WIB_12.jpg)
montrent bien les deux rives, mais pas tous leurs points d'appui. [G08](https://images.adsttc.com/media/images/66b2/8e69/af7a/b000/018f/9bfb/medium_jpg/RM_WIB_08.jpg)
couvre l'abri et le retour. [G10](https://images.adsttc.com/media/images/66b2/8e69/af7a/b000/018f/9bfd/medium_jpg/RM_WIB_10.jpg)
montre l'oculus à travers les arbres. Photographe © Rory Gardiner, [galerie
ArchDaily](https://www.archdaily.com/1019811/bliesgau-house-roman-morschett).
Aucune photographie n'est copiée dans le dépôt.

## Contrôle effectué avant le nouveau plan

Le modèle à `50b3202` est une lecture photo seule. Les [coupes du
concepteur](https://www.swiss-arc.ch/de/projekt/wohnhaus-im-bliesgau/13190380#download)
ont ensuite été ouvertes uniquement pour contrôler cette version figée.
L'état révisé est **assisté par ces dessins** et ne constitue pas un nouveau
test aveugle. G02 est une entrée de la version déjà figée, pas un contrôle
indépendant du nouvel état. Les dessins constituent une référence de
conception, pas un relevé de l'existant.

| Contrôle en coupe | Ancien modèle | Lecture du dessin |
| --- | --- | --- |
| C1 : salon par rapport au plancher haut | +2,0 % de la portée de toiture | −4,3 %, ordre inversé |
| C1 : terrasse basse vs. salon | à niveau | à niveau |
| C3 : galerie par rapport au plancher haut | +8,1 % | à niveau |
| C1 : plancher haut par rapport à la rue | +1,3 % | −4,3 %, ordre inversé |
| C3 : hauteur de galerie au-dessus du terrain | 15,9 % | environ 12,7 % |

Observation directe : au sud, la rive basse avance vers le verger sans
deuxième faîtage. La galerie haute est étroite ; le platelage dans le retour
est plus profond et plus bas. Sur G01, l'ancienne direction de l'escalier était
une erreur. G15 montre de vraies marches intérieures et pas seulement un
plancher plus bas. Les coupes, le plan et les élévations ont aidé à comprendre
la continuité du toit, l'orientation des marches, l'abri, les dalles, les voiles,
la trace du seuil et les ouvertures. Voir les [coupes 01](https://cdn.swiss-arc.ch/assets/doc/6115e09a-816b-4d53-ac90-56acc9ee826b/schnitt.pdf)
et [03](https://cdn.swiss-arc.ch/assets/doc/b5649481-c3da-47b3-890d-70764f11ddc3/schnitt.pdf)
et le [détail de galerie](https://cdn.swiss-arc.ch/assets/doc/ca25ba23-9bb3-433b-b951-17df7678504e/detail-laube.pdf).

## Raisonnement transmissible

- Entrée guidée : un observateur attribue un nom, des photographies et des
  ancres aux ouvrages. Dans ce cycle, les stations et les différences de
  niveau sont tirées manuellement des dessins, en unités relatives, et les
  positions de trois caméras sont cadrées à l'œil.
- Calcul automatique : `section_witness.py` intersecte les véritables faces
  en 3D à des points sélectionnés. Il vérifie ordre et différence de hauteur
  normalisée, et rend « inconnu » lorsqu'une face est absente. Il ne prolonge
  pas les dalles hors de leur emprise et ne donne pas une altitude nulle à un
  témoin absent. Il accepte des maillages génériques, avec faces convexes ou
  triangulées pour le sondage.
- Le passage galerie à terrasse est contrôlé sur les dalles et marches réelles
  du modèle. Ajouter une cloison le bloque ; marquer la zone masquée rend
  le contrôle inconnu. Cela ne valide pas les dimensions, le passage dans
  l'ouvrage réel ni les autres trajets. Le terrain reste supposé.
- Le cadrage G08 est composé depuis six points de façade de l'abri (erreur
  d'ajustement 1,98 px). Deux points de toiture exclus restent décalés de
  12,0 à 13,1 px sur 528 px ; ce n'est pas un étalonnage ni un résultat
  photogrammétrique. Les mêmes caméras montrent l'avant et l'après.
- Contrôles révisés : 7 comparaisons de niveau compatibles, une hauteur
  terrasse–terrain encore discordante, deux indisponibles. Comme les plans
  ont guidé la réparation, ces accords ne valident pas celle-ci indépendamment.
  Aucun algorithme n'a identifié seul la maison, interprété le plan ou nommé
  les ouvertures depuis les pixels.

## Exécuter

Depuis la racine du dépôt, avec les dépendances Python et Blender :

```sh
lab=docs/experiments/one-house/section-review
python "$lab/assisted.py" /tmp/bliesgau
PYTHONPATH=backend python "$lab/control.py" /tmp/bliesgau/frozen-control.json
python "$lab/compose_camera.py" /tmp/bliesgau/framing.json
PYTHONPATH=backend python "$lab/check_revision.py" /tmp/bliesgau/audit.json
PYTHONPATH=backend python -m pytest -q "$lab/test_section_review.py"
blender -b --python "$lab/replay.py" -- /tmp/bliesgau
python "$lab/deliver.py" /tmp/bliesgau
```

Le viewer affiche l'original à côté du rendu seulement sur clic explicite :
l'image vient directement de son éditeur. Les rendus et maquettes sont
locaux ; ni les originaux ni les dessins ne sont embarqués.
