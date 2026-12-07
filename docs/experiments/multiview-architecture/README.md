# P4/P5 : de l'appariement à un ouvrage modifiable

## Ce que l'on voit

L'ouverture sous le palier possède un linteau presque horizontal dans les
images, un jambage maçonné visible et un retour plein perpendiculaire candidat.
Le couronnement de ce retour est observable au contact du garde-corps en bois.
L'arbre, les plantes, les bacs et le parapet de l'autre volée masquent une partie
du panneau et le pied du côté opposé de l'ouverture. Une zone sombre ou un objet
dans le fond ne constituent ni un arrêt 3D ni une mesure de profondeur. Le toit
et les fenêtres sont visibles au-dessus, mais leurs angles n'ont pas servi à
imposer des longueurs à ce sous-ensemble.

## Deux cycles isolés

1. **Caméra et ouvrage.** 75 appariements SIFT mutuels, dont 26 dans des
   cellules spatiales réservées et 16 dans la zone du portail exclue de
   l'estimation initiale (les deux ensembles peuvent se recouper).
   32 appariements restants compatibles avec un modèle épipolaire robuste
   servent à démarrer le calage. Le raffinement optimise ensemble les caméras
   locales et un objet composé de longueurs libres, avec faces orthogonales
   et coins visibles relevés manuellement. Parmi ces coins, le pied extérieur
   est exclu des deux images. Pas de cotes, de croquis du propriétaire ni de
   géométrie de l'ancienne maquette. À la focale illustrative de 1 250 px,
   sur les 26 appariements tenus à part, l'erreur épipolaire médiane passe de
   **1,37 à 0,66 px** sur une grille 495 × 1 100. Les 26 appariements ne sont
   pas tous vrais : 16 → 19 sous 2 px. Ce contrôle indique une géométrie
   épipolaire locale, et non une calibration globale, un bon alignement de
   toutes les arêtes, ou une bonne reconstruction en mètres. Le sol, la
   terrasse et la toiture ne sont pas modifiés dans cet essai.

2. **Pied de jambage.** La variante à base d'un seul niveau manque le pied
   extérieur du jambage (13,73 px dans P4 et 12,55 px dans P5 au réglage
   illustratif). Caméras et cinq autres coins figés, on autorise ce seul pied
   à descendre le long du montant. Le déplacement estimé dans **P4 seulement**,
   vaut 3,7 % de la hauteur d'ouverture. Il ramène l'erreur de ce même coin
   dans **P5 non utilisée pour cette correction à 6,65 px**. Les sept
   focales essayées améliorent ce contrôle et aucune ne supprime le résidu.
   Les clicks semblent indiquer que la base en biais de la maçonnerie n'a pas
   à coïncider exactement avec le seuil ; ni pente exacte ni preuve physique.
   Les axes indépendants et les variantes sans déplacement évitent de déformer
   le panneau entier pour compenser une caméra incertaine.

### Sensibilité plutôt que métrique

Le rapport largeur / hauteur de l'ouverture varie de **0,54 à 0,65** sur
les sept focales testées (650–2 000 px), et le développement du **retour
extérieur visible** de 0,55 à 0,58 fois cette hauteur. Ce sont des sensibilités
conditionnelles, pas des intervalles statistiques. Les deux photos partagent
beaucoup de texture mais peu de rotation apparente (environ 4°). Paramètres
internes simplifiés (focale commune, centre image, aucune distorsion), erreur
de clic, masquage et dégénérescence géométrique restent possibles.
La profondeur du passage est **inconnue**. Elle n'est ni celle du retour
extérieur, ni la dimension à donner à une éventuelle porte au fond.

Cet essai est distinct de VGGT et n'a pas requis ses poids ni ses cartes.
Le contrôle historique [VGGT P4/P5](../vggt/method.md) mesurait un transfert
de profondeur sur d'autres correspondances et raster ; ses valeurs ne sont
pas directement comparables à l'erreur épipolaire ci-dessus.

## Rejouer sans déplacer les photos

Sous OpenCV, SciPy, Pillow et NumPy, exécuter :

```sh
python reconstruct.py /local/P4.jpg /local/P5.jpg \
  --private-witnesses /local/witnesses.json --output results-local.json \
  --visual /local/overlay.jpg --obj /local/portal.obj
python -m unittest -v
```

Le JSON local donne, pour chaque clé, `[[x_P4,y_P4],[x_P5,y_P5]]` dans le
raster 495 × 1 100. Clés : `header_right` et `header_left` (extrémités du
linteau), `foot_inner` (pied côté baie), `top_outer` (haut du coin maçonné
entre façade et retour), `foot_outer` (pied extérieur de ce coin),
`top_return` (haut à l'autre bout du retour). Les annotations du cas,
l'illustration et l'OBJ restent locaux ; seul le rapport numérique agrégé
est conservé ici. L'OBJ distingue trois objets nommés (linteau-bandeau,
jambage, retour) et représente une coque ouverte en unités de hauteur de baie.
Aucun fond de passage ni plancher ne sont inventés ; la base distante du
retour est explicitement provisoire.
