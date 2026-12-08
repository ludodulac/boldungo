# DUSt3R et MASt3R : reconstruction par paires sur CPU

**Unités et limites.** Ce n’est ni un relevé de bâtiment ni un lancement commercial. Les deux moteurs renvoient des cartes de points denses par paire. La profondeur est relative, y compris si le nom du checkpoint MASt3R contient « metric ». Plusieurs cartes par paires ne constituent pas une scène commune. Il faut relier les caméras, vérifier la triangulation et isoler le bâtiment du contexte.

## Protocole

- Public : trois vues 0000 / 0001 / 0002 d’[Herz-Jesu-P8 (EPFL)](https://www.epfl.ch/labs/cvlab/data/data-strecha/), trois paires, 3072 × 2048 à l’origine. Les matrices caméra de référence servent seulement **après** inférence, pour vérifier les correspondances, rotations et directions du déplacement. Le côté long est 224 px pour DUSt3R 224 linear et 512 px pour MASt3R 512 CatMLP+DPT. Redimensionnement complet, arrondi à la grille de 16 px, sans découpe centrale ; SIFT voit exactement la même image que le moteur testé. Le seuil 1,5 px est exprimé dans ce repère redimensionné, donc ne représente pas exactement le même angle pour les deux moteurs. La comparaison entre familles inclut résolution et méthode de sélection distinctes.
- Correspondances DUSt3R : plus proches voisins réciproques en 3D entre deux cartes prédites dans un repère commun, confiance ≥1,5. MASt3R : plus proches voisins réciproques dans l’espace des descripteurs appris, grille de 8 px. Les matches sont contrôlés par la matrice fondamentale indépendante dérivée des caméras EPFL ; une ligne épipolaire compatible n’établit pas à elle seule une bonne association.
- Poses : deux PnP RANSAC localisés avec profils de focale et centre principal pris en milieu d’image. Une tuile source sur quatre est réservée au contrôle de la reprojection interne. Comparaison publique des deux poses relatives avec les matrices EPFL. Les paramètres et pixels individuels ne sont pas publiés.
- Profondeur publique : pour les matches compatibles, triangulation à l’aide des matrices EPFL, avec parallaxe >1° et profondeur positive. Une seule échelle estimée sur des tuiles non réservées. Erreur relative et corrélation des rangs sur le jeu réservé. Référence triangulée conditionnée aux matches candidats, pas carte de profondeur terrain-vérité dense.
- Privé : essais en local sur les photos disponibles, sans cote propriétaire et sans service distant. Les contrôles épipolaires hors ajustement utilisent une séparation par tuiles, différent du protocole à caméras fournies. Pas de revendication d’échelle, précision, alignement cinq vues, ni profondeur réelle des zones occultées. Seuls agrégats numériques versionnés ; les photos, cartes, poses et nuages restent dans l’espace de travail.
- Exécution sur AMD EPYC 9V74, deux threads PyTorch, pas d’accélérateur GPU. Les temps de forward excluent chargement, estimation des poses et production des artefacts. Poids officiels vérifiés par SHA-256 ; aucune dépendance aval après l’acquisition des poids. En plus de HF hors ligne et de la garde de sockets Python héritée, test réseau du processus x86-64 : le filtre seccomp de `pairs_filter.py` empêche la création et la connexion de sockets avant le démarrage du Python ; `socket.socket()` renvoie EPERM. Pas d’entrée réseau héritée. `unshare -n` n’était pas permis, d’où ce filtre.

## Compatibilité et licences

| Moteur | Code et poids évalués | Limite |
|---|---|---|
| DUSt3R | [Code et poids officiels](https://github.com/naver/dust3r), DUSt3R ViT-L 224 linear, SHA-256 `b568afecd51e1e7642f897e91090b43007fb324cb15d8f9395d191a9326a4725` | Le code est CC BY-NC-SA 4.0 ; notices et conditions amont des poids à respecter. Aucun poids embarqué. |
| MASt3R | [Code et poids officiels](https://github.com/naver/mast3r/tree/f5209afc300cec36239a7ac992263f36847bbba0), MASt3R ViT-L 512 CatMLP+DPT, SHA-256 `e28f91b488554653e2b46ddae9c78c1143e0bcb2e27d3e26cdb0b717f1568eb2` | Code CC BY-NC-SA 4.0 ; lire [CHECKPOINTS_NOTICE](https://github.com/naver/mast3r/blob/main/CHECKPOINTS_NOTICE) et les restrictions des jeux d’entraînement. Référence de R&D, pas une dépendance commerciale. |

## Reproduire localement

Préparer les dépôts de recherche aux révisions indiquées dans les résultats, sous-modules inclus, PyTorch CPU, torchvision, OpenCV, SciPy, NumPy et Pillow. Télécharger les deux checkpoints officiels avant la session isolée ; la commande d’audit ne télécharge rien. Ne pas utiliser un checkpoint non vérifié. Exemple DUSt3R sur les trois vues publiques avec leurs fichiers `.png.P` :

```bash
exp=docs/experiments/technology-review
python "$exp/pairs_filter.py" /tmp/boldungo-offline.bpf
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 setpriv --no-new-privs \
  --seccomp-filter /tmp/boldungo-offline.bpf python "$exp/pairs_run.py" \
  --bold . --upstream /chemin/mast3r --weights /chemin/dust3r-224.pth \
  --model dust --kind public --size 224 --photos /chemin/urd/00{00,01,02}.png \
  --out /tmp/du-stereo.json
```

Choisir `--model mast --size 512` et le checkpoint correspondant pour MASt3R. `--artifacts` désigne un dossier **local hors dépôt** existant, pour les sorties PLY, cartes et comparatifs. `--kind private` n’utilise aucune calibration externe. Ne jamais copier les sorties privées dans le dépôt.

## Résultats publics, sur les mêmes trois paires

| Produit par le moteur | DUSt3R 224 | MASt3R 512 |
|---|---:|---:|
| Temps d’inférence par paire (2 threads) | 2,66–3,80 s | 16,99–18,45 s |
| Mémoire RSS maximale du processus sur trois paires | 2 389 Mio | 5 424 Mio |
| Matches du réseau à ≤1,5 px du contrôle épipolaire | 1 392–2 277 | 1 455–2 579 |
| Fraction des matches réseau à ≤1,5 px | 15,1–24,8 % | 100 % sur ce petit jeu |
| SIFT au même seuil et à la même résolution (fraction) | 95,5–98,6 % | 92,5–98,0 % |
| Erreur de rotation relative | 3,17–8,31° | 0,15–1,15° |
| Erreur de direction du déplacement relatif | 2,83–41,31° | 0,26–2,73° |
| Erreur relative médiane de profondeur réservée après échelle | 5,74–11,22 % | 2,20–2,96 % |

Dans les rendus, les retraits des baies se lisent sur les deux cartes, mais les
correspondances DUSt3R acceptées restent surtout visibles au sol. Le panneau
MASt3R donne des associations réparties jusque sur la façade. À 512 px, ses
associations passent toutes le contrôle épipolaire de ce test, **pas** un
contrôle d'identité unitaire. Les correspondances SIFT vérifiées restent une
option légère et précise pour contrôler les poses là où le recouvrement suffit.
La meilleure paire ne représente pas un bâtiment non contraint.

Détail : [agrégats publics](pairs-public-results.json). Deux tests géométriques
indépendants des poids contrôlent le calcul épipolaire, le sens de translation
et la récupération des coordonnées après appariement.

## Résultats privés, sans référence de calibration

Le seuil d’acceptation d’une arête demande au moins 16 matches réservés
compatibles, au moins 35 % des candidats réservés, 24 matches d’ajustement
compatibles et une enveloppe convexe couvrant au moins 2 % des deux images.
Les mêmes critères sont utilisés pour SIFT et les matches appris : le nombre
de matches seul ne suffit pas.

DUSt3R couvre les dix paires des cinq photos en 1,45–2,08 s de forward
chacune, RSS maximale 2 360 Mio. Deux paires franchissent le seuil sous ce
protocole : **P3–P4** (80 matches réservés, couverture 8,1 % et 11,7 %)
et **P4–P5** (565, couverture 43,4 % et 20,0 %). P1–P2 présente 65 matches
réservés, mais seulement **0,35 %** de couverture de P1 ; l’arête est rejetée.
Les matches P3–P4 sont regroupés près du toit et de la partie basse. La
confirmation par deux ordres d’inférence n’est pas demandée par ce protocole
(plus permissif que l’ancien audit DUSt3R du dépôt). Une matrice ajustée à
des matches peu répartis ou coïncidents ne valide pas le recalage. Sur P4–P5,
le relief dense ne montre pas de fond net derrière l’ouverture ; ce nuage ne
permet pas de trancher passage versus renfoncement.

Voir [DUSt3R privé, agrégats](pairs-private-dust-results.json).

### Ce que BOLDÜNGO peut réutiliser

1. Utiliser MASt3R comme générateur de pistes locales (en R&D) sur des paires à
   recouvrement réel. Rejeter ce qui échoue au contrôle des tuiles, tester les
   boucles sur plusieurs vues et vérifier que les points ne sont pas uniquement
   sur le trottoir, un fil ou la maison voisine.
2. Le réseau produit assez de points pour estimer des plans, mais leur nombre
   ne correspond ni à des points 3D indépendants ni à des pièces d'architecture.
   Faire passer les régions SAM à la géométrie avec transformation explicite
   du repère image et vérifier les surfaces dans une autre vue.
3. Ne transmettre à la grammaire que des plans et contacts qualifiés. Un plan
   stable peut être un trottoir, une surface de toiture, un mur voisin ou un
   retour de dalle. Les rôles, la fermeture cachée et le franchissement du vide
   exigent des témoins distincts. Aucune hypothèse de profondeur seule ne donne
   la preuve d’une sortie.

### Contrôle croisé SAM 2.1 et cartes des paires

Sur l'image publique 0000, le script `pairs_mask_bridge.py` utilise les cinq
premiers masques automatiques SAM par aire (repère plein cadre, pas de labels),
puis ajuste et réserve des tuiles dans chaque carte de points, sur les mêmes
régions. Le masque principal correspond au sol à l'inspection : 100 % des
2 200 points réservés compatibles pour chacun des deux modèles, orientations
non signées proches à **4,18°** dans leurs repères caméra estimés. Sur les
cinq régions, DUSt3R en retient une comme plane et MASt3R en retient trois ;
les autres régions sont trop étroites. Ces données ne certifient ni angle
réel du terrain, ni attribution à un ouvrage. Les deux réseaux voient les
mêmes images, leurs erreurs ne sont donc pas indépendantes. [Agrégats](pairs-bridge-public.json).

Les rendus de profondeur sont normalisés séparément entre les centiles 5 et
95 et masquent les points à faible confiance. Les mêmes couleurs ne
correspondent donc pas à la même distance d’un panneau à l’autre. Les
projections horizontales utilisent X du modèle et la profondeur, pas un plan
au sol orienté ou métrique.

**Exemple de faux sentiment de réussite, P1–P2 :** MASt3R fournit 32 points
réservés compatibles (couvertures convexes 2,87 % et 28,53 %). Cela franchit
le seuil statistique, mais deux bandes de matches portent l'essai, presque
toute la profondeur de confiance apparaît au sol dans le panneau, et
l'estimation de la seconde caméra ne donne aucune pose. Ce lien ne connecte
donc pas le bâtiment. Changer résolution et recadrage modifie les résultats :
ce cas n'avait pas franchi l'ancien audit sur images recadrées. Ne pas
additionner les « arêtes acceptées » comme des poses fiables.

MASt3R couvre les dix paires des cinq photos en 8,18–9,88 s de forward
chacune, RSS maximale **5 525 Mio**. Outre P1–P2 non confirmé, trois
liens candidats forment le triangle P3–P4–P5 : **159/159**, **119/119**
et **302/304** points réservés compatibles. Sur P4–P5, les deux PnP
mesurent 1,17 et 0,98 px d’erreur médiane sur les projections de leurs
propres cartes, un indicateur interne uniquement. Sur P3–P4 et P3–P5,
le second PnP est moins cohérent (3,41 et 3,45 px ; 21,8 % et 24,0 % à
2 px). Ce triangle n’est donc pas un calage complet validé et il ne relie pas
la façade rue. SIFT ne franchit pas le seuil sur les photos privées dans
ce protocole. [Agrégats MASt3R](pairs-private-mast-results.json).

Croisement SAM sur P4 : le masque automatique du parapet gauche donne
**99,6 % de compatibilité plane sur 1 858 pixels réservés** dans MASt3R.
Dans DUSt3R, la quantité de points issue du même masque ne couvre pas
assez le plan pour une hypothèse non dégénérée. C’est utile pour proposer la
face du parapet, pas pour déterminer un plancher derrière le vide. Sur
l’ouverture, une zone sans profondeur de confiance subsiste dans le rendu.
[Contrôles par masque, agrégats](pairs-bridge-private.json).
