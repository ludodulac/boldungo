# Maison entière : volumes, matériaux et circulation

Point de départ : `f57e24f`. La comparaison est **architecturale et qualitative**, pas photogrammétrique. Les images du modèle ne sont pas superposées aux photos : les quatre caméras virtuelles restent identiques entre variantes. Les photographies vérifiées restent les cinq originales du dossier `real-house-5`. Aucun relevé initial ni fichier de scène de référence n'est modifié.

| Essai | Résultat visuel |
| --- | --- |
| Trois interprétations de la façade | [Comparatif des proportions](experiments/house-massing/proportions-facade.webp) |
| Terrasse, palier, escalier et passage | [Comparatif avant/après, côté et trois-quarts](experiments/house-massing/reorganisation-avant-apres.webp) |
| Six variantes et quatre points de vue chacune | [Mesures sur les maquettes, empreintes et données des caméras](experiments/house-massing/report.json) |

## Acquis réutilisés

- `functional_knowledge.py` sépare déjà usage et identité pour les ouvertures, les escaliers et les plateformes. `scene/platform_structure.py`, `physical_support.py` et `exterior_spatial_hypotheses.py` distinguent structure, contact et hypothèse. La vérification de passage par neuf rayons locaux et le moteur de rendu perspective sont repris du cycle précédent.
- `scene/architectural_priors.py` contient des distributions françaises d'ouvertures, pas un catalogue validé des systèmes constructifs bretons. `scene/models.py` fournit déjà les catégories de matériaux ; `bricks/scene_materials.py` les propage aux pièces LEGO, sans en déduire une construction cachée. Ce cycle n'utilise pas LEGO.
- La description indexée `docs/PASSATION_CHATGPT.md` relève le zinc, le bois et le complexe massif. Elle propose un doute sur l'appartenance de cheminées. La note propriétaire du dossier `real-house-5` confirme deux volées en L et **une marche entre les deux surfaces**, sans donner leur hauteur ou dimensions. Zinc est une description humaine, non une identification automatique d'alliage.
- Le nouveau module associe rôle et indices matériels à des alternatives constructives explicites : couverture mince sur une structure distincte plutôt que toit plein ; platelage sur ossature indépendante ou appui côté mur + poteaux ; dalle au-dessus d'un vide avec jambages, mur ou points d'appui possibles. Chaque alternative indique ce qu'il faudrait observer et ce qu'elle ne fixe pas : pente, section, épaisseur, fixation ou capacité. Ni l'aspect gris, ni une localisation régionale n'est une preuve de zinc ou de technique constructive.

## Cycle 1 : silhouette et gabarit

P1 suggère une masse principale à trois niveaux perceptibles et un pignon peu saillant ; les rives de P2 rendent plausible un faîtage longitudinal. Les volumes à l'arrière ne permettent pas de décider de l'appartenance de toutes les masses visibles. La largeur de 9,30 m est **communiquée séparément** ; 7,20 m et la hauteur 6,5243 m sont des inférences antérieures. Leurs provenances ne sont pas équivalentes. À angle illustratif constant :

- Référence : largeur/hauteur hors pignon **1,10**. Élargir seul, sans changer l'altitude du faîtage, donne **1,43** et aplatit visuellement le pignon. La hauteur ne découle pas de cette largeur.
- Conserver la proportion frontale et l'augmenter à 9,30 m pousse la hauteur hypothétique à **8,43 m** au lieu de **6,52 m**. La profondeur reste figée à 9 m dans les deux essais pour isoler ces hypothèses ; les baies sont seulement retranscrites en proportions. Ce ne sont ni des cotes de baies ni un redimensionnement de la scène réelle.
- Sans mesure de hauteur indépendante ou rapport de proportion robuste, aucun des deux gabarits élargis ne peut être retenu. La scène de référence n'est pas déclarée correcte pour autant.

## Cycle 2 : organisation des annexes

P3 montre un garde-corps et un poteau bois. P4 permet de séparer un volume maçonné du bois et de conserver le vide sous la dalle. P5 recoupe qualitativement ce découpage et l'ordre du bois et du palier ; elle était déjà connue, il ne s'agit pas d'une validation indépendante à l'aveugle. La version d'essai remplace les bandes de bois superposées en plan au palier par un platelage simple sur son côté avant, conserve une joue extérieure plutôt qu'un bloc plein, et ne prolonge pas le bois dans la zone cachée.

Sur la maquette, le **plus grand recouvrement en plan** entre une pièce de bois et le palier passe de **2,52 à 0 m²** ; un bord commun de **2,20 m** devient possible. Une variante miroir a aussi un bord commun sans recouvrement, mais place la terrasse du mauvais côté au vu de l'ordre visible et est rejetée. Le dénivelé de 0,20 m utilisé dans le modèle n'est **pas** la hauteur mesurée de la marche. Le bord commun ne suffit pas à valider un accès : garde-corps, seuil et dégagement restent à contrôler. Les poteaux et jambes de force illustrent le chemin des charges sans affirmer un ancrage.

## Cycle 3 : couloirs distincts dans l'espace

La variante précédente laissait la volée haute partager 0,70 m du plan de la bouche à son extrémité. Dans la dernière variante, la volée haute passe côté mur, quitte toujours le plan arrière et rejoint la volée basse en L ; la bouche provisoire reste côté extérieur. Au droit d'une **seule coupe** dans la maquette : superposition projetée **0,70 → 0 m**, couverture du débouché d'escalier **70 % → 100 %**, neuf sondes locales sans obstruction dans la bouche proposée. Sa largeur hypothétique est désormais 0,94 m. Ce dernier chiffre est un résultat du découpage de la maquette, pas une cote réelle ou réglementaire. Ni le dégagement tout au long du parcours, ni l'orientation définitive, ni la marge par rapport au terrain ne sont démontrés.

## Reproduire et poursuivre

```sh
python -m scripts.benchmark_house_massing --output /tmp/house-massing-reproduction
python -m pytest -q tests/scene/test_massing_hypotheses.py tests/scene/test_house_massing_benchmark.py
```

Le script fabrique 24 PNG et six OBJ à partir d'une scène de référence et des cinq empreintes photographiques. Il vérifie la provenance et le cadrage complet de chaque série. Les panneaux regroupent des PNG sans ajouter de photos au dépôt. Les ouvertures sombres sont des repères graphiques, pas de la menuiserie mesurée ; terrain, voisinage et cheminée restent absents/à résoudre. Inspecter ensuite les rapports de hauteur étage/étage en façade et la pente réelle du terrain sur la rue. Pour les annexes, confronter la séparation des deux parcours à une **seconde coupe** et au bord visible des deux jambages en P4/P5, sans utiliser les mêmes repères pour ajuster et noter. Ne promouvoir une géométrie qu'après ce contrôle.

Scène source inchangée. Aucun déploiement.
