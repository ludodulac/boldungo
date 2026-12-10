# Contrôle de parcours sur surfaces orientées et bornées

Ce travail prolonge le calcul de parcours d'`inspect_stairs`, qui sait déjà décomposer un escalier en marches, contremarches et paliers, et choisir un chemin sur un palier. Il ne propose pas un deuxième planificateur. `route_legs_from_stairs(report)` adapte ses segments, en retirant seulement les raccords de longueur nulle. `inspect_route` vérifie également des trajets fournis manuellement, sans chercher de chemin de remplacement.

## Représentation et vérifications

- Une `SurfacePatch` conserve un contour 3D convexe, une orientation par l'ordre des sommets, une fonction, une source et deux axes distincts : occupation (solide, vide, masqué, inconnu) et qualité de preuve (observé, déduit, supposé, inconnu). Elle ne traite pas de carte de profondeur, de photo ou de fusion de caméras. Un contour concave doit être subdivisé en faces valides sans boucher son creux.
- `surface_relation` intersecte les deux contours finis : angle commun, jonction en T, croisement, chevauchement coplanaire ou absence de contact. Pas de connexion si seuls les plans infinis se coupent. Pas de jonction vérifiée avec une surface masquée. Ce n'est pas une analyse de résistance ou d'appui porteur.
- Le volume du corps est le balayage d'une empreinte carrée alignée sur les axes et d'une hauteur d'essai. Chaque face est coupée par les demi-plans de ce volume. Cette géométrie évite les faux blocages provoqués par les boîtes englobantes des murs obliques et n'oublie pas un petit linteau entre des rayons espacés. Le carré reste une enveloppe conservatrice, pas un profil humain articulé.
- L'appui est contrôlé continûment au centre et des deux côtés du chemin (trois traces, pas toute la superficie du pied). Le contrôle fixe les deux points d'une contremarche et vérifie une hauteur maximale fournie par l'appelant. Un mur recouvrant encore l'ouverture n'est pas effacé par une simple surface marquée « vide ». Une surface hypothétique ne devient pas une observation parce que le modèle passe.
- Une enveloppe qui touche une surface masquée reste inconnue. Un modèle incomplet ou dont la position initiale n'est pas explicitement connue libre ne peut pas être annoncé « libre ». Même « libre dans le modèle » ne signifie pas libre pour une personne dans le bâtiment réel ou conforme à un règlement.

## Rejouer sur l'ouvrage Dowell public

1. Générer la phase 6 de Dowell avec `build_dowell.py` de la série « direct-vision ».
2. Depuis le dépôt : `PYTHONPATH=backend python docs/experiments/spatial-routes/dowell_route_replay.py /chemin/dowell/revised/phase-6.json /tmp/dowell-route.json`.

Le rejeu isole le milieu du palier d'entrée de la vraie maquette Dowell déjà livrée. L'inspecteur lit les faces réellement exportées de son palier, de sa sous-face et de ses quatre colonnes. Il ne vérifie ni les marches d'approche ni la traversée de la porte fermée. En unités relatives du modèle, la hauteur du palier est 0,710 et la sous-face est à 3,715, soit une hauteur conditionnelle de 3,005 ; aucune cote réelle n'est déduite. Les quatre fûts joignent la dalle de palier géométriquement. Avec rayon d'essai 0,18 et hauteur 1,85 :

| Variation locale | Résultat calculé |
|---|---|
| Assemblage géométrique gelé | libre sur le tracé étudié dans le modèle |
| Plaque basse artificielle débordant à peine sur le trajet | manque de hauteur, témoin (0,173 ; −4,715 ; 2,520) |
| Même plaque et hauteur, décalées en dehors de l'enveloppe | libre dans le modèle |
| Première plaque remplacée par une surface masquée | indéterminé, jamais déclarée solide ni libre |

Les trois modifications sont des contrôles négatifs ou d'incertitude injectés, pas des éléments aperçus sur les photos. L'assemblage lui-même n'a pas été modifié.
