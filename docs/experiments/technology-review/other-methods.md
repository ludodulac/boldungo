# Contrôles CPU complémentaires : COLMAP et MoGe-2

Tests Linux CPU AMD EPYC, sans CUDA, deux threads d'inférence, aucun service facturé. D'abord le contrôle public Herz-Jesu-P8 (fichiers 0000, 0001 et 0002 et matrices EPFL), ensuite les cinq images canoniques de la maison, localement. Pas de photo, nuage ou pose privés dans Git.

## PyCOLMAP 4.2.1 / SIFT

[Code et licence BSD 3-clause](https://github.com/colmap/colmap). Reconstruction **creuse** CPU : SIFT, vérification géométrique des paires et reconstruction incrémentale. Distincte de PatchMatch dense : [exigences officielles](https://colmap.github.io/install.html). Images remises à 1 400 px maximum, SIMPLE_RADIAL par vue, au plus 3 500 SIFT. La reconstruction ne voit pas les matrices EPFL ; nous les lisons après l'ajustement pour comparer les rotations relatives et directions de translation dans le repère caméra. Pas de mesure de mètres ni de vérification d'échelle.

- Public : trois vues enregistrées ensemble ; **1 881 points**, dont **706** sur au moins trois images, résidu médian ajusté **0,141 px**. Les trois erreurs indépendantes d'orientation relative sont **0,166°, 0,398°, 0,232°** ; les directions de translation **0,869°, 1,199°, 0,491°** (paires 0/1, 0/2, 1/2). Cinq secondes pour le calcul, pas pour l'installation.
- Maison : une seule paire vérifiée sur dix, **P4/P5**, 64 correspondances vérifiées puis **62 points 3D**, aucun sur trois images. Résidu médian ajusté **0,180 px**, environ 4,6 s. Ni pose indépendante ni profondeur dense ; pas de recalage des cinq vues. Un résidu bas sur deux vues ne transforme pas cette petite zone en maison entière. Travailler avec un graphe d'îlots, pas une fusion forcée.

## MoGe-2 ViT-S avec normales

[Code Microsoft](https://github.com/microsoft/MoGe) MIT sauf sous-composant DINOv2 Apache 2.0 ; [poids de l'auteur](https://huggingface.co/Ruicheng/moge-2-vits-normal) MIT, 135 MiB. Source 74fbce054ebed49800de42d0ad0e83495065719a, utils3d-moge 62f09d58509485564e24d5d9f6aac9ee9ebc0c37, poids SHA256 79a16621928c2bf0ed04659218c55c01075e950507f40bb3332fb4c873d3e1dc. PyTorch 2.15.0+cpu, FP32, 800 tokens, longueur maximale d'image de 640 px. Poids chargés depuis un fichier local avec blocage des connexions Python. Le modèle produit par image profondeur et normale, une carte de points XYZ d'origine caméra et une focale **interne** estimée. Le masque de validité n'est pas une segmentation d'ouvrage. Le modèle n'estime pas les poses **externes** et ne relie pas les photos.

- Public : 3/3 sorties, environ **2 à 3 s/vue**, résidence mémoire maximale environ **0,84 GiB** dans la première exécution. Pour contrôler la profondeur relative, triangulation SIFT réciproque avec les matrices EPFL ; points à reprojection >1,5 px / non devant les caméras exclus. Ajuster un scalaire avec les pixels de la seule vue A dans des tuiles en damier, puis mesurer A et B sur les autres tuiles. Aucune échelle ni pose n'est ajustée sur B. Médianes des erreurs de profondeur de B : **2,69 % et 8,41 %** sur **259** et **99** points réservés. Au 90e percentile : **6,62 % et 11,36 %**. Les normales ramenées au repère public diffèrent de **9,00° / 9,75°** en médiane (angles non signés : même plan si directions opposées), et **20,84° / 18,51°** au 90e percentile. Cela suggère un prior de direction utile, pas un plan exact ni un étalon d'échelle. Les coins texturés qui correspondent ne testent pas uniformément toutes les surfaces.
- Maison : cinq prédictions indépendantes et cinq nuages caméra-locaux. Sur les panneaux, les grandes faces restent lisibles mais les objets devant le bâtiment, les occultations et les profondeurs dans les ouvertures restent mélangés ; aucune intégration des cinq caméras ni comparaison métrique privée. La profondeur d'un pixel dans une ombre ne démontre ni mur derrière, ni passage.

Les panneaux associent photo, profondeur en couleurs relatives à **chaque image** (ne pas comparer les couleurs entre vues) et normales RGB caméra-locales. Les nuages PLY sont diagnostiques, pas des maquettes d'architecture.

## Autres pistes et raccord au moteur architectural

[MapAnything](https://github.com/facebookresearch/map-anything) propose mouvement/calibration/profondeur et visibilité. [MapAnything Apache](https://huggingface.co/facebook/map-anything-apache) est un candidat d'intégration ; ne pas assimiler ses termes à la variante de recherche, et ne pas annoncer un résultat local puisque ce moteur lourd n'a **pas** été exécuté ici. [Pi3-X](https://huggingface.co/yyfz233/Pi3X) propose des cartes de points et poses conjointes, mais il n'a pas été exécuté ici.

Recommandation : commencer par un graphe de poses et de correspondances vérifiées ; traiter les profondeurs/normales monoculaires et les masques comme **propositions**. Ne confronter les plans qu'une fois ramenés dans un repère commun sous contrôle indépendant. Alimenter ensuite la grammaire BOLDÜNGO avec des témoins visuels issus de la même surface, leurs limites et des hypothèses alternatives. Ne pas convertir chaque segment ou aplatissement d'une carte de profondeur en dalle, panneau ou trémie. Si le graphe reste disjoint, conserver des scènes locales séparées.

## Reproduire sans envoi réseau

Les deux scripts ne téléchargent pas de modèle. Préinstaller PyCOLMAP 4.2.1 et OpenCV, plus le code MoGe et son module utils3d_moge dans le PYTHONPATH pour l'autre essai. Télécharger les **poids seuls**, avant de présenter des images privées. Les fichiers .P sont facultatifs et réservés au contrôle public.

    python other_colmap.py Herz/000{0,1,2}.png --truth Herz --out /tmp/colmap-public
    HF_HUB_OFFLINE=1 python other_moge.py Herz/000{0,1,2}.png --weights /MODELES/moge-2-vits-normal.pt --truth Herz --out /tmp/moge-public
