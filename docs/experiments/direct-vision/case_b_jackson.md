# Jackson : cinq images d'une maison vernaculaire, sans plan

HABS / Library of Congress, Bristol (Wisconsin). Petite construction vernaculaire à deux niveaux, ancien relais remanié : ce n'est pas un échantillon de logement contemporain. Aucun relevé ni dessin consulté. Le cinquième cliché est un agrandissement d'un ouvrage, pas une cinquième vue indépendante du volume. Les cardinalités du fichier 3D suivent un repère de travail : sud local = façade principale à l'est sur le terrain.

| Image | Observations directes | Instruction | Inconnu |
|---|---|---|---|
| P1 | Bande d'égout longue, retour de pignon à gauche, travées à deux niveaux, petit toit pointu à l'aplomb d'une porte et diagonales courtes | Une seule faîtière dans le sens de la longueur; modèle de deux versants séparés pour l'auvent; contrefiches partant du mur, pas de poteaux au sol; approche courte | Dernière travée derrière les arbres, pente locale et longueur réelle |
| P2 | Pignon étroit presque vide; petite baie carrée basse à gauche; deux baies étroites à droite exactement superposées; pierres visibles sous bardage | Trois ouvertures asymétriques sur la même face, soubassement distinct | Profondeur du sol, intérieur derrière les baies |
| P3 | Pignon encadré par deux rampants et deux courts retours; carré haut, trois baies hautes; deux baies basses et une large entrée à gauche | Arêtes et retours en saillie; distinctes des ouvertures; aucune symétrie imposée avec P2 | Nature exacte du carré sous pignon, volume caché du seuil |
| P4 | Long égout; deux baies hautes visibles et trois courtes baies basses; aération basse; partie haute gauche occultée par l'arbre | Replacer chaque baie selon la position relative (approximative) sur la largeur projetée : baies hautes vers .28/.67, basses vers .09/.39/.69, aération vers .29; ne rien percer derrière l'arbre | Une travée supplémentaire reste possible, mais non figurée; plan non déduit du cliché |
| P5 | Porte large à deux vantaux vitrés, impostes latérales étroites verticalement divisées, grand couvre-joint supérieur plat; partie pleine en bas; deux types de surfaces visibles sous le seuil | Encadrement, traverses, montants et partie basse distincts; blocs dont les hauteurs sont provisoires et dont la largeur en bas est plus grande | Nombre de nez masqués par la végétation, épaisseur du mur, accès intérieur |

## Les six passes

1. **Masse et toiture.** Le corps principal mesure 10 × 6,4 en unités arbitraires. La relation pignon/égout P1/P2/P3 écarte un toit séparé au-dessus du retour. Le premier essai donnait 1,12 de montée au faîtage : P3 en vis-à-vis a montré un triangle trop plat. La variante monte à 1,38, essai visuel et non calibration.
2. **Façades et niveaux.** Quatre faces, un niveau intermédiaire provisoire à 2,5 pour expliquer deux rangs de baies. Pas de dalle intérieure inventée à ce niveau : le maillage extérieur aux passes 1 et 2 est identique, la géométrie des façades et le niveau sont référencés dans le fichier JSON. Les largeurs absolues et l'épaisseur des planchers restent inconnues.
3. **Ouvertures.** Découpe des panneaux de murs, pas uniquement des rectangles peints. P2 ne ressemble pas à P3 : conserver cette dissymétrie. La lecture initiale de P4 regroupait les fenêtres trop à droite; l'examen du comparatif les redistribue d'après les centres projetés. P3 et P5 exigent une baie latérale plus large que l'entrée principale.
4. **Ouvrages.** Le premier rendu ressemblait à un porche à poteaux, tandis que P1 montre une petite marquise triangulée contre la façade. Remplacer les deux montants au sol par deux jambes de force et conserver libre l'accès. Les blocs de P5 restent un ouvrage local indépendant.
5. **Raccords et espaces libres.** Les sols sous la marquise et devant l'entrée latérale sont représentés par des volumes de dégagement non rendus ; les marches s'empilent sans intervalle. Soubassement visible rapporté par segments, sans couvrir l'aération basse. Ni plan intérieur, ni grand perron inventé.
6. **Détails.** Le premier rendu lisait les baies comme des trous transparents et les façades comme des surfaces nues ; la variante ajoute vitrages, encadrements, traverses, bandes de bardage et rives. Le vitrage n'infère pas la profondeur habitable. Les couleurs neutres n'identifient pas la peinture d'origine (sources N&B).

**Retenue P6.** Il s'agit d'une vue lointaine prise hors série de construction, ouverte après un premier export et gardée hors de toutes les instructions géométriques. Ici le toit et les traverses de l'ensemble principal sont presque entièrement masqués par les arbres : pas de mesure fiable ni prétention de valider la hauteur du toit, les baies ou le nombre de marches. Le seul constat visuel est qu'une partie du long corps et l'auvent se situent dans le même ordre de gauche à droite que P1. Ne pas traiter la vue détail P5, intégrée au raisonnement, comme un contrôle indépendant.

Les versions décrivent une lecture guidée effectuée à partir des pixels par le modèle, et non une reconnaissance RGB automatisée par le moteur. Le moteur rejoue la géométrie, les étapes, les liens, l'abstention et les formats éditables. Les caméras des rendus de ce cas sont des vues approximatives, pas des caméras estimées. Voir le replay distinct de recalage par hypothèse sur le second cas public pour un test indépendant de cette question.

## Rejouer

Le manifeste des sources contient l'empreinte SHA-256 de chaque JPEG original. Télécharger uniquement les URL raster publiques vers `OUT/rgb/1.jpg` … `6.jpg` dans cet ordre. Depuis le dépôt :

```sh
PYTHONPATH=backend python docs/experiments/direct-vision/case_b_jackson.py OUT/before --initial
PYTHONPATH=backend python docs/experiments/direct-vision/case_b_jackson.py OUT/after
blender -b -t 2 -P docs/experiments/direct-vision/case_b_render.py -- OUT
python docs/experiments/direct-vision/case_b_plates.py OUT
```

Contrôle d'export : maillages 164 → 292 (découpes validées inchangées : 23, deux travées sous couvert exclues) ; deux poteaux au sol remplacés par deux contrefiches ; signatures natives BLEND et glTF binaire 2.0 vérifiées. Plus de maillages ne signifie pas que le bâtiment est mieux reconstruit. Les photographies gardent une forte perspective absente des vues orthographiques ; notamment la silhouette du toit arrière n'est pas comparable pixel par pixel. Les passes de bardage échantillonnées sont des indices de matériau, pas un décompte des planches.
