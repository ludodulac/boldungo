# MapAnything Apache — évaluation locale

Révision officielle [facebook/map-anything-apache](https://huggingface.co/facebook/map-anything-apache/tree/f1b59a965c3d894a42c59b223d5f1b87cbe83fda) : Apache 2.0, poids téléchargés sans authentification ni frais, 2 253 444 224 octets. Ne pas substituer la variante recherche `facebook/map-anything` (non commerciale), ni supposer que la licence des images EPFL est celle du modèle.

- Source [MapAnything 1.1.4](https://github.com/facebookresearch/map-anything/tree/3d10cf7a3016fc0f9bb13a071ee66c47b10be0d9), UniCeption 0.1.7 et [DINOv2](https://github.com/facebookresearch/dinov2/tree/7764ea0f912e53c92e82eb78a2a1631e92725fc8). L'appel Torch Hub est limité à la copie locale DINOv2 ; les paramètres viennent tous du safetensors épinglé. Les 76 noms absents autorisés sont des alias exacts de stockage et de taille de paramètres présents, pas des couches laissées au hasard.
- AMD EPYC 9V74, CPU à 2 threads, configuration photo seule (sans intrinsics, cotes ni caméras en entrée). L'AMP `bf16` demandé par la procédure amont se résout en **fp16** sur CPU dans cette version de MapAnything ; les poids stockés sont fp32. L'audit redimensionne et masque indépendamment les images pour trouver des correspondances SIFT, et transfère exactement les centres de pixel entre rasters.
- L'inférence privée n'a lu les photos qu'après l'autotest de la barrière seccomp. Le filtre local x86_64 interdit la création de sockets, `connect` et `io_uring_setup` ; les processus d'inférence n'ont pas besoin du réseau. Les fichiers d'entrée, points, caméras estimées, cartes et vignettes privées sont hors Git. Les nombres ci-dessous sont réservés au diagnostic, pas à l'étalonnage.
- Source publique : [Herz-Jesu-P8, EPFL](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html), Strecha et al. (CVPR 2008) ; images 0001 et 0002. La vue 0003 est tenue à l'écart de l'inférence. Les caméras EPFL restent réservées à une validation externe supplémentaire.

## Résultats

| Cas | Raster, temps d'inférence CPU, RSS max | Contrôle indépendant du modèle |
|---|---|---|
| Herz-Jesu-P8, 2 vues | 504 × 336 ; 60,10 s ; 5 085 Mio | 467 repères RGB, erreur de reprojection médiane 1,90 px ; 67,0 % à 3 px ou moins |
| Maison P4/P5, 2 vues | 224 × 504 ; 39,12 s ; 5 013 Mio | 29 repères RGB, erreur de reprojection médiane 4,37 px ; 13,8 % à 3 px ou moins |

### Publique : géométrie contrôlée

En utilisant les vraies matrices EPFL uniquement pour l'audit, on trouve **0,785°** d'écart de rotation relative et **1,691°** sur la direction de la ligne entre les deux centres. La longueur de cette ligne vaut 83,8 % de la référence. Après estimation d'un seul coefficient sur **242 repères de la première vue**, les erreurs relatives médianes de profondeur sur **220 repères spatialement réservés** sont de **2,36 % et 1,84 %** ; sans recalage d'échelle, **18,38 % et 18,17 %**, respectivement. Ainsi, ni le nom du modèle ni un bon score 2D ne justifient d'utiliser sa mesure métrique brute.

Sur 0003, la pose est ajustée uniquement sur un sous-ensemble des références d'image. Les **352 repères non employés pour la pose** sont reprojetés avec un médian de **1,38 px** et **92,9 % dans 3 px** ; ceci n'est ni une estimation directe de la pose par le modèle, ni une validation des surfaces occultées. À l'inspection, les cartes distinguent le retrait sous les arcs et l'avant de la colonne. Les marches et garde-corps restent lissés ; ils ne sont pas importés comme des solides.

### Maison : l'espace couvert ne se déduit pas d'une carte colorée

On distingue visuellement le bord d'entrée et des profondeurs plus fortes dans l'ouverture, mais l'apparence du vide varie entre les deux cartes. Une petite zone interne testée près de l'ouverture ne contient aucun repère SIFT réservé ; il n'y a **aucune confirmation indépendante du fond**. Les deux photos ne suffisent pas à poser précisément le vide ni à prouver une sortie. VGGT recherche à 504 avait obtenu 1,52 px, 82,8 % dans 3 px au précédent cycle sur 29 repères ; la mise en page de l'entrée diffère entre modèles, donc pas une ablation normalisée ni un classement universel. MapAnything est un candidat utilisable en local (et distribuable sous les conditions Apache), pas un remplacement automatique du couple lecture visuelle + contrôle géométrique.

## Protocole reproductible

Télécharger les sources et les poids publics **avant** de donner des entrées au programme ; ne pas utiliser un démonstrateur hébergé avec les photos privées. Le script vérifie les empreintes des fichiers officiels et le chargement complet.

```sh
# Chemins d'exemple et pointeurs de versions, pas des services payants.
CODE=chemin/vers/map-anything
DINO=chemin/vers/dinov2
CHECKPOINT=chemin/vers/le/dossier-avec-config-et-safetensors
LAB=docs/experiments/functional-cycle/mapanything
ROOT=/chemin/prive/vers/sorties
mkdir -p "$ROOT"
cc -std=c99 -O2 "$LAB/offline_filter.c" -o "$ROOT/offline-filter"
"$ROOT/offline-filter" > "$ROOT/offline.bpf"
export PYTHONPATH="$CODE:$PWD/scripts"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 XFORMERS_DISABLED=1
# Dépendances d'inférence: Python 3.12, torch/torchvision CPU, opencv, safetensors,
# uniception==0.1.7 et dépendances amont (pas d'extensions CUDA requises).
setpriv --no-new-privs --seccomp-filter "$ROOT/offline.bpf" \
  python "$LAB/run_apache.py" --private --weights "$CHECKPOINT" --dino "$DINO" \
  --arrays "$ROOT/geom.npz" --summary "$ROOT/run.json" --edge 504 --amp \
  "$EPFL/0001.png" "$EPFL/0002.png"
setpriv --no-new-privs --seccomp-filter "$ROOT/offline.bpf" \
  python "$LAB/audit_apache.py" --arrays "$ROOT/geom.npz" --out "$ROOT/audit.json" \
  --projections "$EPFL/0001.png.P" "$EPFL/0002.png.P" --held "$EPFL/0003.png" \
  "$EPFL/0001.png" "$EPFL/0002.png"
python -m pytest -q -p no:cacheprovider "$LAB/test_audit.py"
```

Le script `comparison.py` peut générer un montage **local** pour l'inspection des cartes et des repères RGB. Ne pas versionner sa sortie privée. Les couleurs de profondeur ne comparent pas deux échelles métriques : elles sont normalisées par vue. Plusieurs modèles ayant les mêmes sources photo ne représentent pas plusieurs capteurs.

### Trois vues, contrôle supplémentaire

P3/P4/P5 en raster carré 392, hors réseau : 76,58 s, pic RSS 5 012 Mio.
P4/P5 conserve 29 références et 2,32 px médians ; P3 ne fournit que 5 et 7
correspondances mutuelles vers les détails, insuffisantes pour contrôler un
raccord. [Contrôle agrégé](three-view-rgb-audit.json). Le format, le padding et
la résolution diffèrent de la paire 504 : ceci ne mesure pas un gain isolé
dû à la troisième vue. Aucune pose n'a été reprise dans les maquettes.

À résolution et remplissage identiques (392 × 392, même fenêtre et mêmes
29 repères réservés), P4/P5 seuls donnent 2,40 px de médiane et 72,4 % dans
3 px (50,97 s). L’ajout de P3 donne 2,32 px et 82,8 % (76,58 s), sans
raccord vérifié de P3. [Témoin apparié](paired-392-ablation.json). Essai
local ponctuel, sans changement de la maquette.
