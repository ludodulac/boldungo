# Ouvrage isolé : distinguer la bouche, l’espace libre et le fond

Point de départ : `e71fa59`. Le précédent volume était visuellement mieux organisé, mais une ouverture a été découpée dans la face la plus commode, parallèle au jardin. Un linteau sombre peut être placé sur la mauvaise face ; le déplacer ne résout pas la question. Ce cycle a repris P3, P4 et P5 à l’œil, avec le mur de la maison et le bord en bois comme contexte. P1 et P2 ne montrent pas l’ouvrage : elles ne votent pas. Les surfaces sont rapportées à un repère local, pas à un relevé cardinal ou métrique.

## Photos et hypothèses isolées

- **P4** : le jambage droit de la bouche apparaît avant l’arête extérieure où la maçonnerie tourne vers le bois. Repères pointés au niveau du linteau : x 290 et 310 sur une image de largeur 495, à ±5 px par point.
- **P5**, contrôle visuel distinct : même ordre avec x 417 et 434. La volée basse masque une partie de l’approche et des détails du fond. Les deux photos ne sont pas un contrôle indépendant de profondeur : les caméras ne sont pas calibrées et aucun point du fond n’a été apparié avec certitude.
- **P3** : grand retour de maçonnerie visible entre l’escalier et le bois ; l’ouverture n’est pas identifiée de face. La végétation en masque une partie. Ce contrôle est un indice, pas une preuve par absence.
- **Plein / vide / inconnu** : la bouche et un dégagement derrière son plan sont lisibles sur P4 et P5. Pas de quantité de libre certifiée. Jambage, linteau et solides des joues ne doivent pas remplir le vide. Le fond, la porte et l’éventuelle sortie ne sont pas inférés d’une tache sombre ni d’un objet posé dedans.

| Comparaison contrôlée | Résultat |
|---|---|
| F (face jardin) contre C (face latérale), même profondeur nominale, même escalier, mêmes caméras | F place le jambage après le retour dans P4 et P5 (+10,5 / +10,7 % de largeur d’image). C le place avant (−6,0 / −4,4 %), comme les deux photos (−4,0 / −3,4 %). L’ordre est le résultat ; les amplitudes ne sont pas des erreurs de recalage. |
| B (arrêt à 0,38 largeur), C (1,14), D (sans fond modélisé sur 1,55) | L’ordre visible ne départage **aucune** de ces profondeurs. D construit une sortie pour voir l’effet, ne l’atteste pas. Dans la vraie maison, la profondeur et le sens au-delà du premier volume restent inconnus. |
| E (bouche comblée) | Contre-exemple visible et intersection avec le volume à préserver. |
| G contre C | Décoller la volée haute crée une tranche morte dans le plan. Le rapprochement au mur la supprime, mais le contrôle de contour du linteau ne teste pas ce raccord. |
| H puis I contre C | La volée basse est reculée latéralement puis le vide est déplacé vers l’extérieur du palier. Le jambage et le vide se lisent mieux, notamment en P5 ; la largeur apparente et l’approche restent approximatives. I est retenue pour illustrer l’hypothèse, pas comme maquette mesurée. |

À chaque cycle, les rendus ont été inspectés. Le premier rendu avait aussi inversé gauche et droite (repère local converti avec la mauvaise chiralité) ; ce défaut de caméra a été corrigé **avant** les comparaisons contrôlées. Les vues rapprochées ne sont pas des projections calibrées, et aucune cote propriétaire n’a été utilisée. Les 90° entre volées sont l’hypothèse en plan, pas le V apparent des parapets. Les trois niveaux sont modélisés séparément (cour, tournant, palier bois/béton), mais les extrémités de circulation sont classées inconnues, faute de modèle du terrain et des seuils.

## Contrôle après gel

Les fichiers de `freeze-before-sketches.sha256` ont été figés avant de rouvrir les dessins. C’est un contrôle séparé d’entrée, non un nouvel essai double aveugle : le cycle précédent avait déjà été évalué par croquis. Le dessin appuie la bouche en retour plutôt que sur le grand front de jardin et le rattachement de la volée haute au mur. Il précise ce que l’essai n’a pas retrouvé : une **porte en retrait**, des continuités de parapets plus nettes et le dégagement entre la joue basse et l’accès. I n’a ni cette porte ni ses raccords exacts. Le croquis ne valide pas 1,14 largeur de profondeur et n’a pas servi à corriger I. Ni la maison globale, ni la géométrie LEGO, ni les anciens résultats ne sont modifiés.

## Méthode réutilisable

1. Repérer un jambage, son linteau et une arête de retour au **même niveau**, séparés des pieds, ombres et occultants. Tester deux orientations dans un repère local de la façade. Employer la perspective pour comparer l’ordre de ces repères, sans convertir une pente apparente en angle 3D.
2. Donner à chaque bouche un plan, une normale **dirigée vers l’intérieur** et un intervalle fini latéral/vertical. Construire séparément l’espace vide, la maçonnerie et les objets rapportés. Un contact de bord ne remplit pas le vide.
3. Distinguer une borne libre observée d’un plan d’arrêt cohérent, d’une sortie appariée et d’une zone non vue. Deux observations du même point de vue ne suffisent pas. Une sortie vue ne prouve pas que le parcours est praticable.
4. Mettre la topologie à l’épreuve dans une coupe, un plan et une vue tenue à part. Vérifier la continuité avec les contrôles d’arêtes finies et les contacts de niveaux du moteur existant. Priorité au prochain cycle : une empreinte indépendante de la joue haute et un point du seuil du fond, pas une nouvelle optimisation du contour entier.

Pistes de méthode, non utilisées comme sources de mesures : [géométrie de métrologie à une vue, Oxford](https://www.robots.ox.ac.uk/~vgg/publications/2000/Criminisi00a/) et la [distinction libre / surface / non vu chez Curless et Levoy, Stanford](https://aperture.stanford.edu/papers/volrange/). Ce dernier part de mesures de profondeur ; ici, sans mesures fiables, la zone reste inconnue.

## Reproduire localement

Depuis la racine :
```sh
d=docs/experiments/solid-void
blender -b -t 4 --python "$d/render.py" -- "$d/variants.json" /tmp/boldungo-volume
PYTHONPATH=backend python "$d/check.py" "$d/variants.json" /tmp/boldungo-volume/projections.json /tmp/boldungo-volume/results.json
PYTHONPATH=backend python -m pytest -q tests/test_solid_void.py
```

Les rendus ont été réalisés localement. Un PDF privé contient les comparatifs, pas le dépôt. Le rapport est un contrôle des variantes isolées, pas une reconstruction automatique d’une autre maison.
