# Séparer le bâti et le contexte sans annotation d'entrée

Deux méthodes : une proposition de lignes/couleur OpenCV et une segmentation
sémantique SegFormer-B0 ADE20K. Elles lisent le même RGB réorienté d'après
l'EXIF, sans identifiant de maison, mesure, maquette existante ou annotation
d'entrée. Le [checkpoint NVIDIA](https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512)
est chargé à partir de safetensors locaux. Les révisions et SHA-256 sont dans
le rapport. Aucun poids réseau, cliché, masque, crop ou repère individuel
n'est ajouté au dépôt. Aucune inférence distante.

La sortie distingue **sujet probable**, **contexte** (hors ciel), **terrain
candidat** (sous-ensemble du contexte) et **ciel proposé**. C'est une
segmentation de classes, pas d'instances : ni une teinte de ciel, ni la classe
« bâtiment » ne prouve l'appartenance à cette maison. Le crop protégé conserve
tous les pixels de sujet proposé, plus un tablier asymétrique. Le crop resserré
est réservé aux essais et peut éliminer les petits bords ambigus, mais doit
garder au moins 93 % du sujet et 36 % du terrain proposé, si présent. Aucun des
deux ne remplace le cadre entier, réversible et conservé pour tout contrôle.
La confiance est heuristique, non calibrée.

## Contrôle hors ajustement : cinq photos de la maison

Les anciens polygones de recherche HOUSE_REGIONS sont comparés **après**
la génération, pas utilisés pour estimer les masques ou les crops. Il s'agit
de zones larges, pas d'une vérité terrain au pixel : le tableau n'est ni une
mesure de précision de la segmentation réelle ni une preuve d'identité.

| Vue | Part du sujet proposé dans l'ancienne zone : lignes → SegFormer | Crop SegFormer resserré : part du cadre | Part de la zone relue conservée | Part du terrain proposé conservée |
|---|---:|---:|---:|---:|
| P1 | 71,6 % → 97,7 % | 55,1 % | 100 % | 37,9 % |
| P2 | 52,4 % → 82,9 % | 86,7 % | 100 % | 45,2 % |
| P3 | 46,6 % → 53,6 % | 100 % | 100 % | 100 % |
| P4 | 92,9 % → 98,1 % | 83,8 % | 100 % | 45,4 % |
| P5 | 76,2 % → 82,9 % | 75,6 % | 99,6 % | 39,5 % |

Sur P2, le filtre des lignes/couleurs peut prendre une partie du mur bleuté
pour le ciel ; le modèle relève de 38,4 % à 98,2 % la part de la zone relue
couverte (un contrôle relatif). Sur P3, la façade et des voisins restent une
masse continue pour le réseau ; le cadre complet est donc conservé pour la
modalité sémantique. P4 et P5 couvrent moins de zone relue que l'autre masque
par débordement : un masque mieux centré n'est pas nécessairement plus
exhaustif. Les deux crops P4 et P5 constituent une modalité d'inférence
distincte du plein cadre, pas une validation des poses ou du relief. Les voies
de circulation, le gravier et le terrain restant sont gardés dans le contexte
et disponibles dans les originaux.

## Transfert : cinq vues publiques, bâtiment de Sceaux

Sur les images 100_7100 à 100_7104 du
[lot openMVG](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19),
SegFormer conserve dans le crop focus entre **57,3 % et 66,6 % du cadre**, ainsi
qu'entre **38,0 % et 55,8 % du terrain proposé**, sans réglage propre à ces
vues. Cela démontre l'exécution sans paramètres de site sur un autre bâtiment,
pas l'exactitude des limites (pas d'annotations indépendantes pour Sceaux ici).

## Rejouer

Dans un environnement avec les dépendances du projet, ainsi qu'OpenCV, Pillow,
Torch CPU et Transformers (pour le modèle local) :

```bash
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONPATH=backend
python -m scripts.audit_hybrid_subject --model-dir /chemin/vers/segformer \
  --dataset-label private-house --review-house-regions --output /tmp/subject-house.json \
  frontend/benchmarks/real-house-5/0{1,2,3,4,5}-original.jpg
```

Sans --model-dir, seul le témoin lignes/couleurs est calculé. Aucun chemin
d'entrée ni coordonnées de masques ne sont écrits dans le rapport.
