# Deux bâtiments publics : surfaces architecturales bornées

Ce banc compare un volume fermé de base, un maillage stéréo libre et une représentation hybride. Il ne teste pas le raccord de groupes de caméras déconnectés : leurs positions partagent déjà un repère calibré.

## Protocole reproductible

**Sceaux :** [photographies de Pierre Moulon, 2012, jeu officiel openMVG](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19). PyCOLMAP estime les poses des neuf vues d'ajustement à partir des seules intrinsèques publiées. Pour chaque groupe de cinq vues consécutives, le nuage ne conserve que les points suivis par au moins deux de ses vues. Les deux photos réservées (7103 et 7105) sont recalées dans des cellules spatiales distinctes de leurs cellules de contrôle ; des appariements jamais reliés au modèle d'ajustement servent ensuite à trianguler de nouveaux points de vérification.

**Herz-Jesu-P8 :** [jeu officiel EPFL](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html), C. Strecha, W. von Hansen, L. Van Gool, P. Fua et U. Thoennessen, *On Benchmarking Camera Calibration and Multi-View Stereo for High Resolution Imagery*, CVPR 2008. Les projections publiées sont utilisées, pas un modèle de référence. Deux groupes de quatre vues, dont deux communes, produisent chacun un nuage de points par stéréo SIFT. Deux photos complètes (0001 et 0005) ne servent qu'à trianguler les nouveaux points de contrôle.

**Transformation :** dédoublonnage sur une grille commune avant l'ajustement des plans. Le plan est proposé par des triplets et estimé à partir de supports répartis dans l'espace. Seules les cellules qui ont au moins deux points proches sont matérialisées ; aucun pont n'est tendu entre deux groupes de points. Les orientations sont des candidats « vertical », « horizontal » et « incliné », pas des étiquettes mur, sol ou toiture vérifiées. Les triangles stéréo ne sont remplacés que si leurs trois sommets et leur centre sont proches d'une tuile plane. La stéréo reste ailleurs ; les secteurs non photographiés ne sont pas rebouchés. Le filtre radial partagé limite les points très éloignés, sans prouver la séparation entre bâtiment et environnement.

**Contrôle :** mêmes points 3D réservés, même diagonale de référence, vraie distance au triangle fini pour toutes les variantes. Une distance faible ne suffit pas à valider une toiture, des ouvertures ou la fermeture du volume. Les résultats sont relatifs, sans estimation en mètres.

    git clone https://github.com/openMVG/ImageDataset_SceauxCastle.git /tmp/sceaux
    git -C /tmp/sceaux checkout fde7f5faba555e3c54700477c304488613346a19
    # Télécharger "images" puis "P-matrices" depuis la ligne Herz-Jesu-P8 de l'EPFL.
    # Les deux archives fournissent herzjesu_dense/urd/*.png et *.png.P.
    PYTHONPATH=backend:. python -m scripts.benchmark_hybrid_external \
      --sceaux /tmp/sceaux/images --herzjesu /tmp/epfl/herzjesu_dense/urd \
      --output /tmp/boldungo-hybrid-public

Dépendances expérimentales : PyCOLMAP 4.2.1, OpenCV, SciPy, Pillow. Le script ne télécharge et ne transmet ni photo ni pose. Les empreintes de données sont consignées dans le JSON.

## Résultats

[Planches sans photos d'origine, deux angles par scène](public-hybrid-comparatif.webp) · [Rapport complet](public-hybrid-results.json).

| Bâtiment | Points nouveaux réservés | Distance médiane boîte → libre → hybride | 90e percentile libre → hybride | Triangles libre → hybride |
| --- | ---: | --- | --- | --- |
| Sceaux | 372 | 5,226 % → 0,124 % → 0,213 % | 0,609 % → 0,600 % | 12 323 → 3 516 |
| Herz-Jesu-P8 | 69 | 7,560 % → 0,030 % → 0,264 % | 0,268 % → 0,516 % | 7 696 → 1 779 |

La représentation hybride est plus proche des contrôles que la boîte sur les deux bâtiments et réduit de 71 % puis 77 % le nombre de triangles du maillage libre. La part des contrôles à moins de 2 % de la diagonale reste identique (96,8 % puis 100 %). Elle n’est pas plus précise que le maillage libre au sens général : les médianes augmentent sur les deux bâtiments et le 90e percentile augmente sur Herz-Jesu-P8. Les images montrent des surfaces partielles et des lacunes, pas des volumes fermés.
