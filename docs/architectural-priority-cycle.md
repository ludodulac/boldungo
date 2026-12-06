# Priorités architecturales : gros œuvre avant détails

Point de départ : `fdb843e`. Le modèle de référence reste intact. Le script régénère une maquette sans consulter de cote propriétaire. Les repères photographiques manuels employés pour cette expérience sont explicitement marqués. Les maquettes sont des hypothèses et non des plans d'exécution.

[Maison entière : quatre angles avant/après, 1 760 × 2 025](experiments/architectural-priority/maison-entiere-avant-apres.webp) · [Volume sous le palier : trois angles](experiments/architectural-priority/maconnerie-avant-apres.webp) · [Hypothèse d'escalier rejetée : trois angles](experiments/architectural-priority/escalier-controle-independant.webp)

[Résumé chiffré](experiments/architectural-priority/summary.json) · [Rapport complet compressé](experiments/architectural-priority/priority-blind.json.gz) · [Évaluation après gel](experiments/architectural-priority/post-hoc.json) · [Reconstructions à partir d'autres bâtiments](experiments/architectural-priority/external-method.md)

## 1. Comment le moteur classe ses erreurs

| Rang | Vérification | Exemples |
| --- | --- | --- |
| 1 | Maison entière | Orientation, volume, implantation, proportions, silhouette, gros écarts mur/toit |
| 2 | Relations entre objets | Appui du platelage, arrivée escalier–palier, passage sous le palier, liaison cheminée–toit, contact avec le sol |
| 3 | Géométrie des composants | Largeur du platelage le long du mur, profondeur perpendiculaire au mur, niveau, volume maçonné, présence et emplacement des ouvertures |
| 4 | Représentation | Garde-corps, parapets dessinés, lames et détails |
| Alerte seulement | Indicateurs mélangés | Enveloppe visible terrasse + garde-corps ; un meilleur masque ne prouve pas une meilleure terrasse |

`architectural_priority.py` descend du global vers le local et trie par importance, statut et intensité rapportée à la tolérance de chaque critère. Un examen manquant reste « inconnu », y compris lorsque la géométrie est propre dans le modèle. Aucun score n'échange un défaut majeur contre des gains de détails. Un candidat qui perd une mesure ou dégrade un contrôle comparable ne peut pas être promu. Un changement de largeur, profondeur, hauteur, position ou emprise n'est crédité que si **la quantité géométrique correspondante** change aussi ; un garde-corps peut masquer le platelage sans le changer. Une validation exige au moins une amélioration en photo alignée, mise de côté pour le test, sans problème prioritaire bloquant.

`architectural_components.py` inspecte les groupes séparés dans les triangles et dans ce qui est réellement visible dans le rendu (tampon de profondeur), mesure les surfaces de dessus lorsqu'elles sont identifiables, puis mesure la proximité de vraies faces aux joints échantillonnés. Cela n'établit ni la résistance des supports, ni l'absence de tous les obstacles. Les masques non comparables, les dessous cachés et l'altitude de référence manquante ne sont pas inventés.

## 2. Cycles sur la vraie maison

### Enveloppe et terrasse : refuser le mauvais gain

Les repères du mur côté rue sur P2 permettent de tester un modèle à angle droit. Suivant les coins extrapolés et la focale, le rapport profondeur/hauteur central vaut **1,21** et varie de **0,76 à 2,61**. La profondeur centrale conditionnelle serait **7,87 m** si le cadre était un rectangle et si la hauteur précédente était bonne. Comme le pied suit un terrain potentiellement en pente et que l'égout est coupé dans l'image, il ne s'agit pas d'une nouvelle mesure ni d'un deuxième étalon indépendant. L'enveloppe principale n'a pas été modifiée.

Sur P3, masques du bord de dalle et du garde-corps notés séparément. Trois cadrages approximatifs, fixés avant les essais :

| Variante | Recouvrement médian de l'enveloppe mélangée | Recouvrement du bord de dalle |
| --- | ---: | ---: |
| Référence | 80,9 % | 32,7 % |
| Platelage moins profond | **83,1 %** | **29,6 %** |
| Platelage plus profond | 81,6 % | 35,1 % |
| Garde-corps seul modifié, platelage identique | 71,1 % | 32,7 % |

L'ancienne logique aurait pu préférer réduire la profondeur ; le bord de dalle se rapproche moins de la photo. L'essai plus profond n'est pas validé : bord arrière et appui ne sont pas localisés dans une autre vue comparable. Le rapport sépare la largeur, la profondeur, l'emprise du dessus, l'altitude, le garde-corps et les appuis. La hauteur du platelage au-dessus du terrain reste inconnue.

### Ouvertures et raccordement maçonné : variantes visibles

P2 montre deux ouvertures réellement omises du rendu rue. La nouvelle variante découpe deux rectangles dans le mur et place un fond sombre en retrait : **0 → 2 ouvertures visibles**. Le modèle garde leur nature indéterminée (notamment fenêtre ou aération en bas) et le rapport conserve la sensibilité à un coin hors cadre. Les deux rectangles sombres côté jardin (P3) restent des pistes partiellement occultées : dimensions et seuils non inventés.

Sous le palier, P4 et P5 montrent une ouverture bordée de maçonnerie. Trois alternatives : aucune masse devant le palier, jambages + linteau, et remplissage plein témoin. Le modèle à jambages et linteau garde **25/25 rayons libres** au droit de la bouche modélisée ; le remplissage en bloque **25/25** et le contrôle de relation le rejette. Le rapprochement nominal entre jambage et dalle, et celui de l'escalier avec le palier, sont échantillonnés sur la géométrie. Le passage au-delà de la bouche et les altitudes réelles restent inconnus. La variante intéressante n'est pas promue : pas de calage photographique métrique indépendant.

### Escalier : le meilleur essai de profil échoue sur une autre photo

Sept trajets ont été testés sans changer le point d'arrivée sur le palier. Le meilleur réduit l'écart de direction médian de **38,2° à 3,6°** sur P3. P5 a été réservée pour comparer le tracé (seuls l'égout et la fenêtre calent trois hypothèses de focale ; aucun point de l'escalier n'a réglé la caméra). Pour la focale courte plausible, le même candidat dégrade l'écart de **1,8° à 22,3°**. Les deux autres focales donnent de meilleurs chiffres, mais l'incohérence suffit à rejeter la rotation. Le départ d'origine est conservé dans la variante en tête ; ni nombre de marches, ni sens du retour n'est déclaré exact.

## 3. Enquête qui repart lorsqu'une piste ne conclut pas

Le moteur pose les questions jusqu'au budget et ouvre des chemins indépendants quand la piste principale échoue : fût → contact du sol → relation de profondeur ; terrasse → bord du platelage → profondeur en stéréo ou, si le profil est réellement reconnu, réf. documentée ; cheminée → débord, souche et continuité au toit versus élément du voisin ; maçonnerie → couverture, piédroits, parement versus volume porteur. Il peut traiter des intervalles et des transferts dimensionnels, mais il garde ces pistes inéligibles tant que le profil et le chemin métrique ne sont pas établis. La saillie visible n'a pas été assignée arbitrairement à la maison ; aucune cheminée ou pente de terrain n'a été inventée.

Sources primaires : le [guide collectif des terrasses bois, FCBA et partenaires](https://www.fnbois.com/wp-content/uploads/2020/06/Guide_Terrasse-FNB-LCB-ATB-ARBUST-FCBA_avec_liens_BD.pdf#page=10) distingue platelage, ossature et appuis ; les [travaux d'enquête et références](recursive-photo-investigation.md) documentent la bordure et le poteau. Les références supplémentaires (souches et blocs maçonnés, notamment) sont aussi stockées avec leur champ et leurs limites dans le catalogue. Aucun de ces documents ne décrit la maison. Les recherches documentaires du logiciel restent une sélection locale ; les photos privées ne sortent pas de l'environnement de calcul.

La largeur à l'aveugle demeure **7,67 m [6,57–8,32]**. La commande d'évaluation lit ensuite **9,30 m**, hors de l'intervalle (écart 1,63 m). Ce résultat ne valide pas les dimensions restantes.

### Transfert à d'autres bâtiments

Deux extérieurs EPFL reconstruits sous forme de maquettes fermées provisoires, avec deux vues de contrôle chacun. Les façades principales sont mieux approchées mais les faces non vues ne sont pas validées. Sur un troisième bâtiment photographié tout autour par drone, 16 images vérifiées, deux méthodes de recalage et deux vues de contrôle : aucun modèle à 360° fiable n'est obtenu, faute de recouvrement et de poses cohérentes dans le sous-échantillon. Le [rapport de transfert](experiments/architectural-priority/external-method.md) conserve les données mesurées, les plans et les limites.

## Reproduire et continuer

```sh
PYTHONPATH=backend python -m scripts.benchmark_architecture_priority --output /tmp/boldungo-priority
PYTHONPATH=backend python -m scripts.benchmark_recursive_house score --frozen /tmp/boldungo-priority/priority-blind.json --output /tmp/boldungo-priority-post-hoc.json
python -m pytest -q tests/test_architectural_priority.py tests/test_architectural_components.py tests/scene/test_benchmark_architecture_priority.py tests/scene/test_recursive_photo_inquiry.py
```

Dépendances : projet Python 3.12, OpenCV, Pillow (et SciPy pour les expériences extérieures). Les OBJ et les PNG individuels sont régénérables ; aucun original de maison ou de jeu public n'a été ajouté à Git. Chaque planche paire réemploie le même cadrage d'une colonne à l'autre et une seule scène par variante.

**Prochaine expérience à mener :** donner à la même façade un repère de niveau vérifié dans P2–P4, puis exiger en P5 la reprise d'un trait du parapet, d'une arrivée d'escalier et d'un angle non utilisés au calage. Pour la terrasse, mesurer séparément l'arête intérieure et extérieure du platelage ou laisser la profondeur indéterminée. Examiner la silhouette de la souche dans au moins deux vues en distinguant maison et toiture voisine avant tout ajout.
