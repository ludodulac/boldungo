# SAM 2.1 Tiny : propositions de masques locales

Source officielle Meta [SAM 2](https://github.com/facebookresearch/sam2/tree/2b90b9f5ceec907a1c18123530e92e794ad901a4), commit `2b90b9f`, [installation sans extension CUDA](https://github.com/facebookresearch/sam2/blob/2b90b9f5ceec907a1c18123530e92e794ad901a4/INSTALL.md) et [licence Apache 2.0](https://github.com/facebookresearch/sam2/blob/2b90b9f5ceec907a1c18123530e92e794ad901a4/LICENSE) du modèle et du code Meta. Le [checkpoint officiel sam2.1_hiera_tiny.pt](https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_tiny.pt) a été téléchargé avant toute inférence ; SHA-256 `7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69`. PyTorch 2.15.0+cpu, torchvision 0.29.2+cpu, Python 3.12.16 ; pas de GPU ni d'extension CUDA, iopath 0.1.10 et Hydra Core 1.3.2. Les documents officiels demandent au moins Python 3.10, torch 2.5.1 et torchvision 0.20.1. Dépendances et poids ne sont pas redistribués.

## Protocole reproductible

Dans un Linux muni de libseccomp, après installation des dépendances et récupération des poids :

```sh
export PYTHONPATH=/chemin/local/vers/sam2
python docs/experiments/technology-review/sam_local.py \
  --weights /chemin/local/sam2.1_hiera_tiny.pt --out /tmp/masques --threads 2 \
  0000.png red/002.jpg gropius/006.jpg rietveld/006.jpg
python docs/experiments/technology-review/sam_probes.py /tmp/masques \
  docs/experiments/technology-review/sam_public_probes.json --out /tmp/points.json
python -m pytest -q docs/experiments/technology-review/sam_test_probes.py
```

Pas de téléchargement au chargement du modèle ; le test bloque les sockets au niveau du noyau et vérifie l'échec d'ouverture d'un socket IPv4 avant de lire les photos. Les fichiers de sortie restent locaux. Entrées RGB corrigées de l'orientation EXIF et réduites à au plus 720 px sur le grand côté ; encodeur SAM 1024 px. Grille automatique 10×10, lots de 10, seuil d'IoU prédite 0,80, seuil de stabilité 0,92 ; sans découpage ni annotations données au modèle. Les matrices booléennes `masks` des fichiers NPZ sont dans le repère du JPEG réduit, `[masque,y,x]`, triées par aire décroissante, sans lien d'identité entre les vues. Les couleurs de l'aperçu représentent des propositions, pas des classes. Le nombre de masques et l'union des pixels colorés ne sont ni un rappel d'ouvrages ni une qualité de segmentation.

Les références publiques sont [Herz-Jesu-P8 (EPFL)](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html) et les images 002, 006, 006 de [l'inventaire public](../grammar-public/photos.json) pour Red House, maison Gropius, et maison Schröder. Les points positifs et négatifs ont été choisis visuellement sur les photos avant lecture des masques ; un candidat doit inclure tous les points positifs et exclure tous les négatifs. C'est un contrôle oracle de disponibilité d'une proposition parmi celles générées, pas une identification automatique, ni une vérité de segmentation dense.

## Interprétation et intégration

Un masque isole parfois un morceau de façade, une vitre, une bande d'ombre ou un objet rapporté sans préciser sa fonction. L'ordre des masques ne permet pas de reconnaître le même ouvrage sur une deuxième photo. Un masque sombre sous un palier ne valide ni une ouverture, ni une profondeur, ni une sortie. Pour BOLDÜNGO, utiliser ces régions comme **propositions de regroupement**, pas comme frontières ou labels certifiés : recaler exactement le repère image et préserver aussi les pixels non couverts ; estimer des plans pour les points 3D intérieurs et contrôler le résidu sur des points réservés et plusieurs vues ; associer les hypothèses d'ouvrage grâce aux contacts et contradictions de la grammaire. Le test SAM seul ne mesure aucun angle, aucune distance, aucune pose ni aucune géométrie.

## Résultats mesurés (grille 10×10)

| Entrée | Masques conservés | Union image | Temps CPU (s) |
| --- | ---: | ---: | ---: |
| Herz-Jesu-P8 0000 | 12 | 26,49 % | 13,85 |
| Red House 002 | 16 | 50,47 % | 14,38 |
| Gropius 006 | 4 | 31,61 % | 16,41 |
| Schröder 006 | 8 | 5,09 % | 13,47 |
| P1 | 8 | 83,31 % | 14,64 |
| P2 | 5 | 80,20 % | 13,22 |
| P3 | 8 | 28,94 % | 13,96 |
| P4 | 12 | 28,76 % | 13,25 |
| P5 | 9 | 53,42 % | 12,21 |

Pic de mémoire de processus : 1 037 Mio (public), 1 073 Mio (privé). Fichiers et contexte d'exécution communs, temps mur dépendant de la charge, code et matériel ; pas de benchmark GPU. Les photos privées n'ont pas quitté le processus local pour l'inférence ; aucune photo, carte de masque ou annotation privée n'est versionnée.

Résultats de l'oracle des points : **1/4 cibles publiques** (panneau Schröder seulement) et **1/4 cibles privées** (garde-corps de P3, la deuxième proposition par aire). Le masque mural de P1 absorbe la fenêtre haut-gauche sélectionnée ; aucune proposition P4/P5 ne couvre même un des trois points sombres observés sous chaque linteau, alors que le parapet de P5 est partiellement séparé. Le parement, le ciel et les objets au sol peuvent contribuer à une couverture élevée sans isoler davantage d'ouvrages. Ensembles de quatre cibles non représentatifs, ne pas interpréter le taux comme une précision moyenne. Trois tests ciblés passent.

Attribution benchmark : C. Strecha, W. von Hansen, L. Van Gool, P. Fua, U. Thoennessen, [On Benchmarking Camera Calibration and Multi-View Stereo for High Resolution Imagery (CVPR 2008)](https://infoscience.epfl.ch/record/126393/files/strecha_cvpr_2008.pdf), Herz-Jesu-P8 ; utilisation pour recherche/évaluation.

Sensibilité sur exactement la même image de Red House : une grille 16×16, seule modification, augmente de **16 à 23** masques et l'union de **50,47 à 53,58 %**, mais n'isole toujours **aucune des deux cibles** vérifiées. Le temps passe de 14,38 à 30,39 s. Multiplier les propositions sans les ancrer dans des indices architecturaux n'est donc pas démontré utile ici. Reproduction : relancer avec `--points 16` et la seule image Red House, en mettant son identifiant `02` à `01` dans une copie locale du fichier de points.
