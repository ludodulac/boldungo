# Thorpe : une nouvelle maison pavillonnaire, cinq vues

Bungalow Lustron préfabriqué de 1950. Type de logement standard mais devenu
patrimonial : ce cas n'est pas un échantillon de maisons contemporaines.
Attributions, références et empreintes des cinq vues et des deux vues mises à
part dans `attribution.json`. Les métadonnées ne sont pas un intrant géométrique.

## Reconstruire sans attendre la calibration

* P1 : pignon bas, carrelage en retrait et porte derrière le plan avant.
* P2 et P4 : mêmes deux baies sous auvents, fascia et bout du pan rue.
* P3 et P5 : retour arrière et fenêtres de même forme. Ne pas inventer
  la façade ouest presque entièrement masquée.
* P4 : passage éclairé à travers le carport, support visible et claustra ajouré.
  Le clocher derrière n'appartient pas à la maison.

Premier cycle : trois enveloppes indépendantes de la profondeur estimée. Un
corps strictement rectangulaire bouche les 9 trajets du porche ; une annexe pleine
bouche les 9 trajets du carport. Le modèle à porche et carport ouverts préserve
les 18 trajets échantillonnés. Deuxième cycle : après inspection du rendu, ajout
du claustra et du linteau, et ouverture sur le retour effectivement visible.
Troisième : positions des deux baies de rue vérifiées par homographie 1D.
Sur le cliché de Phillip Pessar, distinct des cinq vues, les deux erreurs
conditionnelles sont 9,47 → 1,32 et 9,67 → 0,33 points de largeur de façade.
La géométrie des deux passages est identique. 46 des 55 pièces ont une
signature identique ; 9 différences résultent des deux ouvertures et de
leurs panneaux adjacents. La vérification est conditionnelle à trois
ancrages et à la part du décroché du porche, provisoire. Aucun plan, aucune
cote vraie et aucune pose estimée utilisée pour conclure à une échelle réelle.

Ascendant : MapAnything Apache local CPU 252 × 252, 63,09 s d'inférence, sans
pose fournie. Combinaison avec détections GroundingDINO et filtrage RGB/SIFT
du cycle précédent. Aucun des 10 couples ne passe. 5 groupes séparés, 29
patches sémantiques et 23 672 triangles de surface visibles dans quatre vues.
La pose pour l'autre photo ne passe pas non plus. Les normales de profondeur
ne sont pas assez stables pour ajuster la pente du toit ; elles n'ont pas été
utilisées pour déformer la maquette. La conservation du vide ne signifie pas
une mesure de profondeur ou une garantie de circulation sur l'ouvrage réel.

## Exécuter les modèles éditables

Depuis ce dossier, Python avec NumPy puis Blender 4.x :

```sh
python specimens.py
python axis_fit.py
blender -b -t 2 --python-exit-code 1 --python build.py -- editables-v2
blender -b -t 2 --python-exit-code 1 --python build.py -- editables-v2 --hybrid-only
blender -b -t 2 --python-exit-code 1 --python verify.py
```

Le fichier Thorpe généré par `specimens.py` explicite des tracés visuels
de l'expérience, pas une grammaire autonome. Les variantes pleines sont des
témoins délibérément incorrects, non des résultats de détection. Les sources
de fond utilisées pour la méthode ascendante utilisent le format du cycle
`functional-generalization`. Les résultats de normales proviennent du NPZ obtenu
localement, non versionné. `axis_fit.py` et les relectures des modèles
sont rejouables sans poids de modèles et sans connexion externe.
