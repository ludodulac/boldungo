# VGGT sur CPU : géométrie multivue expérimentale

[Code source officiel Meta](https://github.com/facebookresearch/vggt/tree/a288dd0f14786c93483e45524328726ab7b1b4ce) et [checkpoint public VGGT-1B](https://huggingface.co/facebook/VGGT-1B/blob/main/model.pt). L’essai utilise le checkpoint de recherche **non commercial**. L’accès sans authentification au checkpoint commercial répond `401 GatedRepo`. Le checkpoint n’est ni redistribué ni nécessaire au fonctionnement usuel de BOLDÜNGO.

Le programme reçoit les pixels RGB de fichiers locaux uniquement. Pour cet essai CPU, chaque image est ajustée à un carré de 252 px avec marge blanche, sans étirement. La correspondance avec ces marges est conservée pour l’audit. Aucune annotation, dimension, focale fournie, pose connue ou ancienne maquette n’intervient dans la prédiction de VGGT. Seules les têtes caméra et profondeur sont conservées. Pas d’ajustement supplémentaire du réseau ou d’optimisation de la maquette. La taille et la puissance estimées ne constituent pas une mesure en mètres.

Le premier audit utilise des correspondances RGB SIFT mutuelles indépendantes des prédictions de VGGT. Il n’intervient pas dans leur ajustement. Les correspondances sont vérifiées par géométrie épipolaire et doivent occuper au moins trois cellules distinctes dans chaque vue. Le rapport donne le résidu de Sampson de la caméra prédite et l’écart de reprojection du point reconstruit avec la profondeur source. Cet audit reste **dans les vues connues** et atteste la cohérence uniquement sur les surfaces appariées, pas sur tout le bâtiment. Une paire sans référence suffisamment répartie reste non évaluée, même si VGGT renvoie deux matrices.

Sur le jeu public, des vues complètes sont tenues à l’écart. Une partie de leurs pixels appariés par SIFT sert à estimer **leur pose seule**, au moyen des profondeurs et des caméras calculées auparavant. Le contrôle utilise les cellules disjointes d'un damier. Les paramètres internes sont la médiane des estimations des vues d’ajustement, et ne sont pas recalés sur les vues réservées. Les correspondances SIFT visibles peuvent appartenir à l’environnement et ne certifient pas les fenêtres, les paliers ou les supports individuels.

Les profondeurs, les matrices et les visuels de travail privés ne sont pas publiés. Les rapports privés ne contiennent ni chemin, ni coordonnées, ni métadonnées EXIF, ni image. Sur les illustrations géométriques, les couleurs identifient les vues et non les matériaux ; les points à faible confiance et les extrêmes sont filtrés uniquement pour la lisibilité, jamais pour calculer les scores.

## Reproduire Sceaux

Utiliser le [jeu original de Sceaux d’openMVG](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19/images), le code VGGT exactement au commit indiqué et le fichier de poids dont le SHA-256 est vérifié par le script. Installer PyTorch CPU, `huggingface_hub`, `einops`, NumPy, OpenCV, Pillow, et Matplotlib si le visuel est demandé. Exécution mesurée avec PyTorch 2.15.0+cpu et deux threads.

```bash
OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2 OMP_NUM_THREADS=2 \
  python scripts/audit_vggt_cpu.py --upstream /chemin/vggt \
  --weights /chemin/model.pt --edge 252 --output sceaux.json \
  --visualize sceaux.png \
  --held-out /chemin/sceaux/images/100_7103.JPG \
  --held-out /chemin/sceaux/images/100_7105.JPG \
  /chemin/sceaux/images/100_710{0,2,4,6,8}.JPG
```

### Première exécution

Le [test court](sceaux-smoke.json) utilise les images 7100 et 7102 à 168 px. Le réseau pré-entraîné produit les deux cartes de profondeur et estimations caméra en **8,72 s** (temps d'inférence, poids déjà chargés) et culmine à environ **1,4 Gio de RSS** pendant l'exécution concurrente. Cela ne représente pas la taille du fichier de poids mappé (5,03 Go) ni le coût du téléchargement. Parmi 47 appariements vérifiés dans des cellules réparties, le résidu de Sampson médian est de **2,91 px** et l'écart de reprojection médian du relief prédit de **7,89 px** ; un seul contrôle est à moins de 3 px. Ce premier essai confirme la faisabilité CPU, pas la précision 3D.

### Sceaux : cinq vues d'ajustement, deux vues inédites

À 252 px, **33,26 s** d’inférence. Les dix paires sont vérifiables par SIFT. La médiane des dix écarts médians de reprojection du relief est **17,52 px** (étendue **5,00 à 55,76 px**). La scène contient donc un relief utilisable comme piste, mais ses propres couples de caméras et profondeurs ne sont pas suffisamment cohérents pour une validation métrique.

| Vue exclue de l'ajustement | Contrôles distincts | Erreur médiane sur les contrôles | Fraction ≤ 3 px |
| --- | ---: | ---: | ---: |
| 7103 | 252 | 3,77 px | 33,3 % |
| 7105 | 214 | 4,04 px | 36,9 % |

Le [rapport brut](sceaux.json) conserve les hypothèses et les tests. Les vues inédites ont été recalées séparément sans réajuster le relief. Les résultats ne sont pas comparables pixel pour pixel au précédent PyCOLMAP : celui-ci avait davantage de vues d’ajustement, des images plus grandes et une focale publiée fournie au départ. Le nuage neutre montre des panneaux de recouvrement, mais aussi des feuillets séparés : il ne s’agit pas d’une enveloppe propre, encore moins d’une façade arrière validée.

### Maison : cinq clichés, mêmes poids, aucune annotation

**29,69 s** d’inférence pour cinq entrées à 252 px et 142 380 valeurs de profondeur non rembourrées. Le nuage issu de ces sorties présente plusieurs feuillets non raccordés. Aucun calage de la maison entière, même si les cinq caméras ont une sortie numérique.

- [Premier contrôle à 252 px](house.json) : aucune paire ne dépasse cinq appariements mutuels. Ne pas traiter une prédiction comme un lien de recouvrement.
- [Contrôle indépendant à 1 536 px](house-high-audit.json) : SIFT calculé sur les originaux, puis conversion à la grille VGGT en respectant les marges et les centres de pixels. Les caméras et profondeurs ne sont pas recalculées. Sur P4/P5, **22 correspondances** vérifiées réparties dans six cellules de chaque vue ; **13,05 px** de résidu de Sampson médian et **23,69 px** d’erreur médiane de transfert du relief à l’échelle de 252 px. Aucune correspondance à 3 px ou moins. P2/P5 donne 17 matches mutuels mais seulement neuf compatibles avec une géométrie commune ; toutes les autres paires restent insuffisantes.

Le résultat P4/P5 contredit concrètement le calage VGGT, au-delà de l’absence de contrôle sur les petites images. Il est cohérent avec le choix de garder indépendant le sous-ensemble P4/P5 calculé par l’ancien essai PyCOLMAP, plutôt que de fusionner sa géométrie avec les prédictions VGGT. Rien ici ne valide les proportions, le terrain, l’escalier, le béton ou la terrasse de la maison.
