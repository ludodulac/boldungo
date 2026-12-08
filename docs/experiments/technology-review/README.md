# Technologies 3D locales · BOLDÜNGO

Revue et expérience isolée depuis `028cf1a`. La reconstruction architecturale de la maison et les corrections du propriétaire sont **hors de ce cycle**. Aucune géométrie expérimentale ne remplace la maquette précédente. Aucun modèle, photo, masque, nuage ou pose privés n'est ajouté au dépôt. Aucun service externe d’inférence.

## Ce qui a été réellement exécuté

Comparaison initiale sur Herz-Jesu-P8 (EPFL, images 0000–0002). Lorsque des matrices EPFL sont disponibles, elles servent au contrôle, pas d’entrée des moteurs. Les photos canoniques P1–P5 passent ensuite localement. Quelques essais de segmentation sur d’autres bâtiments publics complètent ce contrôle. Linux AMD EPYC, 9,7 Gio de RAM, pas de GPU/CUDA ; calculs à 2 threads selon la méthode. On mesure le temps d’inférence ou de pipeline indiqué, pas le téléchargement, la première installation ou une performance garantie sur le matériel du propriétaire.

| Outil | Poids/exécution de l'essai | Fonction retenue | Licence et réserve |
|---|---|---|---|
| [DUSt3R](https://github.com/naver/dust3r) | ViT-L 224 linéaire, CPU, paires | Cartes de points et profondeur dense, mise en correspondance par géométrie ; beaucoup de propositions à vérifier. | CC BY-NC-SA 4.0, notices et jeux d’entraînement à examiner : recherche, non intégrable comme option commerciale telle quelle. |
| [MASt3R](https://github.com/naver/mast3r) | ViT-L 512 catmlpdpt metric, CPU, paires | Descripteurs denses et appariement réciproque, pose estimée séparément ; le nom « metric » ne valide pas les dimensions. | CC BY-NC-SA 4.0 et [notice des poids](https://github.com/naver/mast3r/blob/main/CHECKPOINTS_NOTICE). |
| [VGGT](https://github.com/facebookresearch/vggt) | 1B **research** épinglé, environ 4,68 Gio de poids, CPU, têtes caméra/profondeur seules | Poses candidates et cartes de profondeur dans un repère relatif ; nuage par reprojection. | Le checkpoint testé est non commercial. [Variante commerciale](https://huggingface.co/facebook/VGGT-1B-Commercial) séparée, accès HTTP 401 ici, pas testée. Ne pas interchanger les licences. |
| [SAM 2.1](https://github.com/facebookresearch/sam2) | Hiera Tiny, 149 Mio, CPU, masques automatiques de pixels | Prépropose des régions, sans identité d’ouvrage ni profondeur. À combiner avec vérification visuelle et géométrique. | Code et poids Apache 2.0 ; extension CUDA facultative non utilisée. |
| [COLMAP](https://colmap.github.io/) | PyCOLMAP 4.2.1, SIFT CPU | Pose et points clairsemés quand des correspondances sont vérifiables. Pipeline dense non mesuré. | BSD-3-Clause et ses dépendances. |
| [MoGe-2](https://github.com/microsoft/MoGe) | ViT-S [normal](https://huggingface.co/Ruicheng/moge-2-vits-normal), 135 Mio, FP32 CPU | Profondeur, normales et focale par photo. Ni correspondance ni repère 3D commun. | Poids MIT selon la fiche auteur et code MIT avec composants Apache 2.0. |

Autres pistes consultées, **non exécutées** : [MapAnything Apache](https://huggingface.co/facebook/map-anything-apache) pour des prédictions conjointes avec hypothèse d’échelle ; [Pi3-X](https://huggingface.co/yyfz233/Pi3X) et [VGGT-Ω](https://github.com/facebookresearch/vggt-omega). Un gain annoncé en mémoire GPU à l’entraînement n’est pas une preuve de bonne exécution CPU. Priorité au checkpoint explicitement autorisé et à un vrai benchmark avant intégration.

## Protocole et points à ne pas confondre

- COLMAP est jugé à la fois sur les inscriptions de vues et sur des poses relatives publiques indépendantes. Un résidu moyen/médian ajusté ne teste ni une photo absente ni une profondeur inconnue.
- Les paires DUSt3R/MASt3R montrent un compromis quantité/précision. Les contrôles sont fondés sur des correspondances et, en public, sur les matrices de référence ; ne pas assimiler points échantillonnés en PLY et correspondances correctes.
- Le diagnostic VGGT reprend `scripts/audit_vggt_cpu.py` ; raster d'inférence 252 ou 504, repères SIFT extraits séparément en 756. L’erreur P4/P5 est comparée sur les mêmes repères, sans déplacer l’une ou l’autre solution. Une vue réservée publique, non fournie au réseau, sert à une tentative de pose puis de vérification spatiale.
- Le nouvel adaptateur `brickhouse.vision.depth_plane_bridge` propose un plan dans un masque, mesure l’accord sur des tuiles non ajustées et confronte ce plan gelé à une autre vue. Une surface cible plus proche est une possible occultation, **pas** un accord. C’est une cohérence interne pour deux cartes du même moteur, pas une preuve indépendante de relief. Les rapports d’extension sont propres à la zone masquée, jamais une mesure du bâtiment entier.
- Les sorties de SAM et MoGe n’affirment pas « fenêtre », « niveau » ou « passage ». La lecture visuelle confronte matière, parties cachées, bords et fonction. La grammaire n’accepte ensuite que des éléments et relations avec témoins distincts. Aucune façade n’est complétée si le graphe reste disjoint.

## Exécution locale

Utiliser des modèles téléchargés **avant** les photos privées. Les scripts ne nécessitent aucune connexion pour l'inférence. Le blocage par filtre système a été vérifié sur Linux dans les essais VGGT, SAM et paires ; les scripts isolés ajoutent des protections Python selon le moteur. Seules les mesures agrégées anonymes sont versionnées. Les fichiers d'entrée, points, caméras, annotations et cartes restent hors Git.

```sh
PYTHONPATH=backend python -m pytest -q tests/test_depth_plane_bridge.py tests/test_architectural_grammar.py
# Sortie du script VGGT existant, pour les 3 vues publiques et l'image réservée :
python scripts/audit_vggt_cpu.py --upstream /MODELES/vggt --weights /MODELES/vggt-research.pt \
  --edge 252 --audit-edge 756 --held-out /EPFL/0003.png --output /tmp/vggt-check.json \
  --private-arrays /tmp/vggt-local.npz -- /EPFL/000{0,1,2}.png
# Vérification externe et nuage local :
PYTHONPATH=backend python docs/experiments/technology-review/vggt_benchmark.py \
  --arrays /tmp/vggt-local.npz --projections /EPFL/000{0,1,2}.png.P \
  --output /tmp/vggt-audit.json --ply /tmp/vggt-recherche.ply -- /EPFL/000{0,1,2}.png
```

[EPFL, Herz-Jesu-P8 et référence](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html), Strecha et al., CVPR 2008 (recherche/évaluation). Aucun poids tiers livré avec les résultats.

## Résultats de la confrontation

Détail : [paires apprises](pairs.md), [SAM](sam_README.md), [COLMAP et MoGe](other-methods.md), [agrégats VGGT](vggt-results.json).

- **Public :** COLMAP 3/3 caméras, 1 881 points et 0,17–0,40° d'écart en rotation relative. MASt3R 0,15–1,15° ; DUSt3R 3,17–8,31° sur les paires et réglages essayés. Avec VGGT, 1,24–3,70° d'écart de rotation, mais **9,41–17,05°** sur la direction entre centres. Une quatrième vue distincte, hors réseau d'inférence, offre après pose estimée un médian de **1,48 px sur 459 autres repères** au raster 252. Ce dernier contrôle n'est pas équivalent à l'angle indépendant des centres. Les unités des traces et seuils ne s'alignent pas automatiquement entre moteurs/résolutions.
- **Maison, VGGT :** 5 cartes et 5 poses candidates à 252 (32,26 s, 5 097 Mio de RSS), une seule des dix paires passe le seuil d'indépendance des repères RGB, P4/P5. Sur 28 repères exactement communs, le reprojeté de profondeur passe de **8,08 % à 0,30 %** de la largeur du raster en recalculant P4/P5 seules à 504 (47,26 s, 5 513 Mio). Contrôle additionnel : P4/P5 seules à 252 donnent **8,47 %** sur les mêmes repères. Dans cette paire, la hausse de résolution est déterminante ; isoler les vues à faible résolution ne suffit pas. Il ne s'agit pas d'une erreur métrique ni d'une preuve de précision derrière un obstacle.
- **Fusion réellement testée :** on examine les cinq plus grands masques par vue, sans donner de repère de pièce au générateur. Sur P4/P5, 3/10 régions passent le test de plan local. Une projection **entre deux masques** dépasse le seuil : 90,9 % d'accord sur 889 pixels cibles, dans le sens P4→P5. L'inspection des incrustations reconnaît une joue basse de l'escalier dans les deux photos. Le plan du masque cible est trop étroit pour un ajustement inverse stable. Un autre candidat, une zone de sol, s'accorde en profondeur avec l'image entière dans l'autre sens, mais pas dans un masque cible. Ni ces tests ni les masques ne prouvent un passage.
- **Public, même fusion sur Herz 0000 :** plan global 27,1 % d'inliers sur les tuiles non ajustées ; les cinq masques les plus grands donnent 97,5–100 % localement. Aucun transfert vers une autre profondeur VGGT ne passe le seuil de 65 %. Contrairement à un seuil local, ce contrôle révèle une fragilité des poses et des plans.
- **Proportions :** on produit un rapport d'étendue non orienté pour le patch, pas un rapport largeur/hauteur de façade vérifié. Le sol, la végétation et les seuils épuisent vite le recouvrement ; aucun nouveau métrage de la maison ni vide inspecté en arrière de l'occultation.

**Prochaine intégration :** enregistrer chaque îlot de vues avec un niveau de preuve, conserver un contrôle externe de pose, exposer les surfaces proposées sans figer leur identité. Comparer COLMAP + MoGe/SAM et un moteur multivue aux poids autorisés ; n'autoriser la grammaire à relier mur, dalle ou escalier qu'après association explicite et contrôle géométrique.
