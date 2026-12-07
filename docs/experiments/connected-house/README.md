# Reconstruction par ensembles architecturaux, après 24ca5f8

Ce cycle reprend la maquette entière précédente (incluant le module de référence
anciennement guidé). Aucun croquis ni cote du propriétaire n'a été rouvert ou
employé pour ajuster les nouveaux essais. Cette révision n'est pas une nouvelle
reconstruction indépendante de la maison entière. Rendus et fichier de cette
maison restent privés. Voir aussi les [deux enveloppes publiques](../complete-public/).

## Procédure réutilisable

1. Rôles et relations dans brickhouse.vision.assembly_relations. Une relation
   s'appuie sur une zone occupée locale, pas sur l'enveloppe d'un volume
   oblique. Les résultats distinguent compatible, contradictoire et inconnu,
   avec provenance supposée, déduite ou observée. La géométrie seule ne prouve
   ni une fonction, ni une capacité portante. Aussi, un rebord de fenêtre ne
   permet pas d'inventer une dalle intérieure ; un parapet incliné sans
   témoin fini reste non vérifié, pas déplacé.
2. terrain_project.py : séparer les directions longitudinales d'objets
   supposés de niveau (rive et linteau des pavés de verre) des verticales
   proches (descente d'eau et jambage haut). Vérifier sur la ligne de bordure,
   avec ancrage commun ; le poteau électrique peut pencher et l'enduit
   change de ton sans changer de niveau. Un point haut de trottoir n'est pas
   confondu avec la chaussée. Tracer cinq points de même bordure réservés
   aux essais ; ce ne sont ni cinq témoins indépendants, ni une seconde vue.
3. proportions.py croise deux familles séparées et distingue les contrôles
   hérités des mesures. Le pignon P1 et la baie haute jardin P3 sont
   compatibles avec une large échelle commune (0,84 à 1,10 par unité de
   modèle). Les marches et le garde-corps ne donnent pas de cote de
   calibration car leurs dimensions proviennent de la maquette héritée.
   L'écart entre rangées de fenêtres et la hauteur d'un plancher ne sont pas
   interchangeables. Aucune mise à l'échelle métrique.
4. Revoir avant/après à caméra identique. Un variant est retenu uniquement
   pour les raccords ou proportions qu'il corrige, pas pour tout l'ouvrage.

## Cycles sur la maison

- **Témoin** : le dessus du poteau pénétrait la poutre de 0,078 unité de
  modèle au point sondé (rayons Blender). Les vitrages de deux entrées
  n'avaient pas de raccord de seuil modélisé. La bande de trottoir
  s'interrompait au coin du pignon et la bordure de rue changeait de pièce.
- **Raccords** : recouper le sommet du poteau à la sous-face de la poutre
  locale, sans déplacer le pied ou modifier les deux contrefiches.
  Le graphe trouve désormais un chemin géométrique sol/poteau/poutre/deck
  (avant 0, après 1), avec appui supposé au sol ; ce n'est pas une
  vérification de structure. Deux seuils connectent le bas de leurs
  dormants (cour et pignon) au parcours extérieur. Les trois raccords
  géométriques testés des volées aux paliers restent compatibles.
  Quatre paires de rayons autour du joint béton/bois trouvent le même
  niveau, ce qui ne démontre ni continuité complète ni fixation.
  Les murs et la toiture ne sont pas déplacés. Un recouvrement local
  mur/toiture (-0,060 unité) et la continuité du parapet restent à vérifier.
- **Terrain** : essais de direction à focale et témoins variables : 35
  profils sur 45 préfèrent une pente montante, 10 préfèrent le plat.
  Erreur médiane sur la bordure : 19,3 px à plat, 11,8 px pour l'essai
  5 %, 14,0 px à 10 %. Le modèle plus doux a aussi été rendu et comparé ;
  il décolle visuellement les pavés de verre du pied de mur, ce que P2
  ne permet pas de trancher. P1 montre le virage du trottoir mais pas un
  second calibrage. Conserver la pente héritée comme hypothèse, souder
  des bandes continues et relier le parvis. Aucun pourcentage retenu comme
  pente réelle.
- **Pignon** : relever la rangée haute à partir de la baie gauche dans
  P1, sans bouger le milieu, les seuils, le toit ou la façade jardin.
  La baie haute droite tenue à part passe de 6,1–6,9 à 0,6–0,8 points
  d'écart en hauteur rectifiée selon trois choix de coins du plan.
  C'est un contrôle spatial distinct sur la même photo, pas une vue
  indépendante. Les deux baies médianes conservent leurs scores.

Les surfaces cachées derrière le palier, les hauteurs de plancher, la pente
réelle, la position du poteau en profondeur et les cheminées restent distinctes
de ces corrections. Les modèles publics sont fermés par construction : la
fermeture ne valide ni le derrière ni la profondeur.

## Exécuter localement

- python terrain_project.py (ou ajouter une destination JPG et P2 JPEG) ;
  python proportions.py ; python facade_height_check.py.
- Blender : assemble.py -- prior.glb cameras.json DEST base, joint, grade5
  ou high. high est la version retenue. JSON des caméras compatible avec
  look_at de pose-integration ou voir format du cycle visual-geometry-fusion.
- Avec PYTHONPATH=backend, python check_graph.py BEFORE/witnesses.json
  AFTER/witnesses.json. Les témoins Blender détaillés restent locaux.
- Tests : test_connected.py, tests/test_assembly_relations.py, et tests du
  dossier complete-public. Le GLB et le .blend sont exportés de la même scène.

Pas de fusion, pas de déploiement, pas de transmission de photos privées.
