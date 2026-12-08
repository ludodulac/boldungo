# Reconstruction hybride par façades et ouvrages

Base : `73fe324`. Branche d'expérimentation uniquement. Les modules précédents ne sont pas remplacés ; aucun photo, masque, poids, carte de profondeur, repère privé ou fichier 3D de la maison n'est ajouté au dépôt. Le traitement des modèles a été local et verrouillé au niveau système pendant les passages privés. Aucune mesure ni correction du propriétaire n'a servi d'entrée.

## Un graphe d'images n'est pas un graphe architectural

1. Chaque vue reçoit un panneau local : quadrilatère d'enveloppe (même s'il faut extrapoler un pied occulté), ouverture avec identité, et intervalle largeur/hauteur. Le moteur rectifie le plan, **sans déduire une échelle d'une homographie**. Les normales MoGe-2 et les rayons localement calibrés fournissent une autre estimation, acceptée seulement quand les quatre coins restent approximativement rectangulaires. La normale, le cadrage et le bas des façades restent des sources distinctes d'incertitude.
2. Chaque lien image→image porte le nombre de correspondances réservées, leur couverture et la présence ou non d'un contrôle externe aux appariements ajustés. P4/P5 forment un îlot local. P1, P2, P3 restent indépendantes. Les appariements MASt3R aident à reconnaître quelques mêmes éléments du jardin ; ils ne positionnent pas automatiquement les façades. Sur P3, la fermeture 3D n'atteint que **6,4 %** des pixels réservés selon le seuil documenté. Voir [le banc multivue](multiview/README-hybrid-islands.md).
3. Dans la maquette, les murs se joignent aux coins, les rives partagent un niveau relatif et la porte du jardin débouche au niveau de la dalle. On assemble par enveloppe orthogonale et hypothèse de rive continue, pas par fusion des nuages. On conserve les écarts entre panneaux : les rapports largeur/hauteur de MoGe sur les quads retenus **1,26 / 1,44 / 1,01** (P1 / P2 / P3) ne s'accordent pas tous avec une largeur commune, notamment parce que le pied de P3 est masqué et que le cadrage latéral est tronqué. La valeur de compromis n'est pas une cote. Les deux approches à la même famille de cartes de profondeur ne votent pas deux fois.
4. La terrasse, son Y, les deux volées, le parapet et le passage sont des pièces éditables. Une lecture visuelle identifie les fonctions ; les masques SAM ne fournissent ni catégorie ni profondeur. Ils peuvent confondre le jambage, le bandeau et les bacs devant l'ouvrage. En P4/P5, les guidages ciblés donnent 90 %/85 % sur des petits ensembles de vingt témoins, contre 50 %/55 % pour le meilleur automatique (sur les mêmes points, pas IoU). Le masque entier n'est pas un plan. Après séparation visuelle de la bande maçonnée sous le linteau, VGGT et MoGe confirment un patch plan, pas le raccord avec la dalle ni le fond du passage. Voir [signaux locaux](signals/signaux-locaux.md).
5. Les points 3D relevés dans le résultat VGGT 504 servent **en relatif** : rapport largeur du linteau / segment de jambage visible **0,54 / 0,52**, angle avec la rive **84° / 71°**. Cela soutient une variante à entrée latérale. La pose en bloc du module sur les façades est rejetée : un même bord de fenêtre se retrouve à des profondeurs très différentes lorsqu'on échantillonne de part et d'autre d'une discontinuité. La translation, l'échelle et les coordonnées globales de ce montage ne sont pas injectées ; seul le rapport local entre ouvrages ajuste la variante.

## Trois constructions et leurs limites

- **Premier montage latéral :** fermeture proposée par un retour de maçonnerie, mais le palier de changement de direction bloquait trois des douze rayons proches de l'entrée.
- **Entrée frontale :** variante géométriquement ouverte. Elle déplace la bouche vers le jardin dans les rendus P4/P5, et ne respecte pas l'orientation du linteau relativement à la rive.
- **Latérale hybride :** rapproche les rayons photo/position du linteau, déplace le retour d'escalier et prolonge le parapet sans traverser l'arrivée. **12/12** sondes de courte portée et **12/12** sondes d'approche traversent la bouche modélisée. Les sondes plus longues butent sur un retour **supposé**, pas observé : pas de preuve de la profondeur ni d'une sortie. Le décroché du platelage est une variante, sa forme exacte et ses appuis arrière restent indéterminés. Vérification Blender : **396** pièces fermées et de volume positif, pas une preuve d'absence de toute collision ni de stabilité réelle.

Les cinq comparatifs distinguent photo originale, ancien rendu et nouvelle maquette. Les caméras de rendu ajustées aux panneaux ou aux repères du mur hôte ne sont pas des caméras certifiées : le reprojeté de la façade d'ajustement n'est pas un contrôle indépendant. Les pièces nouvelles ne sont pas utilisées pour régler ces caméras. L'arrière est une fermeture simple ; pas de cheminée incertaine ajoutée. Les seuils, la rue, la longueur haute de l'escalier et la position précise du poteau doivent encore être vérifiés. Observé / déduit / supposé s'applique à l'existence ou à l'identité, **jamais** à la précision métrique des solides. Le flux LEGO est inchangé.

## Autres bâtiments

[Deux ouvrages EPFL](../hybrid-public-assembly/README.md) utilisent des façades reconstruites indépendamment par stéréo avec **caméras fournies**. Les assemblages Blender matérialisent le portique, les colonnes, les arcs et les fonds de porche. Les pierres et les ouvertures portent des témoins distincts. Comparaison à caméra fixe sur des photos réservées : deux coins de garde-corps passent de 46,23 à 2,37 px médians en entry-P10 ; deux témoins de bas de vantail de 23,20 à 3,65 px en Herz-Jesu-P8. Ce sont des contrôles ponctuels, non une reconstruction indépendante de l'ensemble du bâtiment. Aucun arrière invisible n'est inventé.

## Voie commerciale, sans mélanger les checkpoints

- Envisager la chaîne [COLMAP (BSD-3-Clause)](https://github.com/colmap/colmap/blob/main/COPYING.txt), [MoGe-2 ViT-S normals (poids MIT)](https://huggingface.co/Ruicheng/moge-2-vits-normal), [SAM 2.1 (Apache 2.0)](https://github.com/facebookresearch/sam2). Garder les notices des bibliothèques et vérifier les conditions des jeux d'images pour chaque distribution. La voie privée n'a pas besoin d'un service hébergé.
- [MASt3R](https://github.com/naver/mast3r) et le checkpoint VGGT de recherche de cet essai ne sont **pas** des poids à embarquer dans la version commerciale. [VGGT-1B-Commercial](https://huggingface.co/facebook/VGGT-1B-Commercial) est distinct et soumis à ses propres conditions ; non testé. [MapAnything Apache](https://huggingface.co/facebook/map-anything-apache) est un candidat multivue explicitement Apache 2.0, étudié ici sur documentation, non testé. Les photos EPFL ne constituent pas une licence commerciale des données.

## Reproduire sans envoyer les images

`hybrid_facades.py` est indépendant de Blender et des checkpoints. `prepare.py` consomme les observations locales, les normales **et intrinsics normalisées**, les liens audités, une hypothèse d'ouvrage optionnelle et une observation relative de `lift.py`. `cameras.py` ajuste une caméra par façade fixée ; `build.py` adapte le résultat vers Blender et GLB sans image embarquée. La lecture visuelle des quads, de l'identité des ouvertures, des guides SAM et des appuis n'est pas automatisée à ce stade. Le dossier privé livré contient le plan des variantes et ses entrées locales ; il ne contient ni originaux ni modèles pré-entraînés.

```sh
export PYTHONPATH=backend:docs/experiments/technology-review
E=docs/experiments/hybrid-facades
python "$E/lift.py" P45.npz PICKS.json HOST.json LIFT.json --assembly
python "$E/prepare.py" FACES.json ASSEMBLAGE.json --planes PLANES.json --links LIENS.json \
  --module PRIOR_OUVRAGE.json --lift LIFT.json
python "$E/cameras.py" ASSEMBLAGE.json CADRAGE.json CAMERAS.json
blender -b -t 3 --python "$E/build.py" -- ASSEMBLAGE.json CAMERAS.json rendu hybride
python -m pytest --import-mode=prepend -q tests/test_hybrid_facades.py \
  tests/test_depth_plane_bridge.py tests/test_architectural_grammar.py "$E/test_lift.py" \
  "$E/signals/test_local.py" "$E/multiview/test_islands.py" docs/experiments/hybrid-public-assembly/test_public.py
```

**Prochaine expérience :** ajouter une vue de transition entre P2 et le jardin sur des bâtiments publics, tester MapAnything Apache aux mêmes repères réservés que VGGT et automatiser l'identification des plans hôtes avant tout assemblage. Si l'îlot reste disjoint, garder l'assemblage provisoire plutôt que publier une métrique fictive.
