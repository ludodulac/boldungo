# Audit MASt3R hors ligne

Expérience de R&D, sans intégration logicielle ou fabrication. [Code et licence
de MASt3R](https://github.com/naver/mast3r/tree/f5209afc300cec36239a7ac992263f36847bbba0) :
CC BY-NC-SA 4.0, et les notices des jeux d’entraînement s’appliquent aux poids.
Ne pas embarquer le code ou les poids upstream dans un produit commercial sans
vérifier les droits. Les seules sorties versionnées de cet audit sont des
agrégats : pas de photo, de position caméra ni de correspondance individuelle.

### Protocole

1. Cloner le dépôt de recherche et ses sous-modules à la révision ci-dessus.
   Télécharger le checkpoint **officiel**
   [MASt3R ViT-L 512 CatMLP+DPT](https://download.europe.naverlabs.com/ComputerVision/MASt3R/MASt3R_ViTLarge_BaseDecoder_512_catmlpdpt_metric.pth).
   SHA-256 mesuré : `e28f91b488554653e2b46ddae9c78c1143e0bcb2e27d3e26cdb0b717f1568eb2`.
   Préparer PyTorch et torchvision CPU, NumPy, OpenCV, SciPy, Pillow, tqdm et
   huggingface-hub. Ne jamais charger un checkpoint pickle de source inconnue.
2. Essai sur les vues `100_7100` à `100_7104` du
   [château de Sceaux](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19)
   (photographies © Pierre Moulon, 2012), puis sur les cinq originaux de la
   maison, en local. Pas de pose/focale connue, de cote propriétaire ni de masque
   d’objet. La résolution d’entrée officielle 512 est aussi utilisée pour SIFT.
3. Les associations réciproques MASt3R (pas : 8) et les associations SIFT
   mutuelles avec ratio 0,77 sont soumises au même test : ajuster la matrice
   fondamentale MAGSAC sur trois quarts des tuiles source de 32 px et la
   contrôler sur le quart disjoint. Exiger au moins 16 associations réservées
   (au moins 35 % des candidates réservées), 24 d’ajustement et une couverture
   convexe d’au moins 2 % dans chaque image. Un graphe connecté n’est pas encore
   une reconstruction. Le contrôle par homographie et les cycles à trois vues
   sont rapportés séparément. Un cycle avec ancre réservée est réellement hors
   ajustement pour sa première arête seulement. Aucun espace métrique commun ou
   rattachement au bâtiment n’en découle sans contrôle supplémentaire.

Commande à adapter aux répertoires locaux :

```bash
python scripts/audit_mast3r_cpu.py --upstream /chemin/mast3r \
  --checkpoint /chemin/mast3r.pth \
  --checkpoint-sha256 e28f91b488554653e2b46ddae9c78c1143e0bcb2e27d3e26cdb0b717f1568eb2 \
  --public /chemin/sceaux/images/100_710{0,1,2,3,4}.JPG \
  --private /chemin/photos/0{1,2,3,4,5}-original.jpg --output audit.json
```

Le chargement réseau Hugging Face est désactivé et les tentatives de connexion
par les sockets Python sont bloquées pour l’inférence. Cette garde n’est pas
un isolateur réseau OS pour des extensions natives arbitraires. Ni les photos,
ni leurs métadonnées n’ont été envoyées à un service externe.

### Résultats mesurés

Toutes les inférences ont réellement tourné sur deux threads CPU, avec un côté long de 512 px.

**Sceaux.** Médiane de 24.4 s par paire.

| Méthode | Arêtes acceptées | Composantes (vues) | Médiane des correspondances réservées par paire | Triangles avec 3 arêtes acceptées et cycle ancré réservé |
|---|---:|---|---:|---:|
| MASt3R | 10/10 | 1–2–3–4–5 | 427 | 10/10 |
| SIFT | 10/10 | 1–2–3–4–5 | 87.5 | 10/10 |

| Paire | MASt3R : réservées compatibles / candidates | SIFT : réservées compatibles / candidates |
|---|---:|---:|
| 1-2 | 427 / 430 | 99 / 105 |
| 1-3 | 388 / 388 | 52 / 56 |
| 1-4 | 387 / 387 | 32 / 35 |
| 1-5 | 395 / 395 | 18 / 23 |
| 2-3 | 497 / 501 | 108 / 113 |
| 2-4 | 445 / 449 | 80 / 83 |
| 2-5 | 389 / 394 | 52 / 60 |
| 3-4 | 520 / 522 | 137 / 138 |
| 3-5 | 427 / 431 | 95 / 96 |
| 4-5 | 518 / 521 | 117 / 120 |

**Maison, cinq photos.** Médiane de 12.3 s par paire.

| Méthode | Arêtes acceptées | Composantes (vues) | Médiane des correspondances réservées par paire | Triangles avec 3 arêtes acceptées et cycle ancré réservé |
|---|---:|---|---:|---:|
| MASt3R | 3/10 | 1; 2; 3–4–5 | 0 | 1/10 |
| SIFT | 0/10 | 1; 2; 3; 4; 5 | 0 | 0/10 |

| Paire | MASt3R : réservées compatibles / candidates | SIFT : réservées compatibles / candidates |
|---|---:|---:|
| 1-2 | 0 / 0 | 0 / 1 |
| 1-3 | 0 / 0 | 0 / 1 |
| 1-4 | 0 / 0 | 0 / 1 |
| 1-5 | 0 / 1 | 0 / 0 |
| 2-3 | 0 / 0 | 0 / 2 |
| 2-4 | 0 / 0 | 0 / 1 |
| 2-5 | 0 / 0 | 0 / 0 |
| 3-4 | 165 / 165 | 0 / 2 |
| 3-5 | 105 / 106 | 0 / 0 |
| 4-5 | 307 / 308 | 0 / 12 |

### Vérification de l’appartenance à la zone du bâtiment

Les trois paires P3/P4/P5 ont été réexécutées. Les résultats sans masque sont
identiques. Une fois l’ajustement terminé, on applique les régions grossières
déjà relues pour l’audit PyCOLMAP, transformées dans le repère du recadrage
MASt3R. L’appartenance est vérifiée aux **deux** extrémités, pas uniquement
dans la vue source. Ces régions excluent une partie du contexte mais ne sont
pas des contours du bâtiment : des points intérieurs peuvent correspondre au
sol ou à d’autres objets. Aucun masque n’a guidé le réseau ou la géométrie.

| Paire | Correspondances réservées dans les deux régions |
|---|---:|
| 3-4 | 130 / 165 |
| 3-5 | 97 / 105 |
| 4-5 | 246 / 307 |

18 cycles restent dans les trois régions (dont 5 avec ancre P3→P4 réservée). C’est une piste de calage P3/P4/P5, pas une preuve de localisation des pièces ou des caméras. Aucune liaison avec P1 ou P2 n’a été établie.

Relancer avec `python -m scripts.audit_mast3r_cpu` et les mêmes arguments `--private`, sans `--public`, plus `--posthoc-house-regions`.
