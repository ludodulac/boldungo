# Deux reconstructions à partir de photographies publiques calibrées

Source : [jeu de données EPFL, Herz-Jesu-P8 et entry-P10](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html), C. Strecha, W. von Hansen, L. Van Gool, P. Fua et U. Thoennessen, *On Benchmarking Camera Calibration and Multi-View Stereo for High Resolution Imagery*, CVPR 2008.

Le moteur calcule la géométrie à partir de vraies images, pas à partir d'une maquette fournie ni d'un nuage de points préparé. Il utilise néanmoins les matrices de caméra EPFL : cet essai ne teste pas le calage à partir de photos non calibrées ni l'estimation des mètres. Pas de mesure propriétaire. Aucun original n'est repris dans les fichiers de résultats.

1. Appariements SIFT mutuels, triangulation et contrôle de parallaxe et de reprojection. Fusion par voxels pour limiter les doubles votes.
2. Comparaison de trois volumes fermés : boîte selon les axes caméra, enveloppe convexe robuste, et boîte dont la façade est réorientée et positionnée par le plan vertical dominant. Les fermetures non photographiées restent des hypothèses.
3. Deux images entières sont réservées par scène. Leurs correspondances et points sont calculés séparément, sans intervention dans le choix du modèle. La distance aux plans de support est normalisée par la diagonale de la boîte ajustée, commune à tous les candidats. Une distance faible ne prouve ni la fidélité des surfaces non vues, ni la géométrie des toits ou des ouvertures. La distance par plan est une borne inférieure à l'extérieur des arêtes convexes.
4. Un maillage ouvert des petits voisinages cohérents visualise séparément ce qui est supporté par les points. Les grands sauts de profondeur et les trous ne sont pas rebouchés. La distance au sommet le plus proche n'est pas comparable à la distance aux plans sur les volumes fermés.

| Scène | Points d'ajustement | Contrôles indépendants | Étendue angulaire | Erreur médiane, boîte → convexe → plan dominant |
| --- | ---: | ---: | ---: | --- |
| Herz-Jesu-P8 | 6 390 | 69 | 65,7° | 6,86 % → 6,00 % → 2,71 % |
| entry-P10 | 10 438 | 629 | 81,0° | 6,07 % → 6,81 % → 1,68 % |

Sur Herz-Jesu, l'enveloppe convexe réduit l'erreur médiane mais fait baisser la part de points à moins de 2 % de la diagonale (11,6 → 7,2 %) : aucun progrès sans régression. Sur entry-P10, l'enveloppe convexe dégrade les deux. L'alignement du plan de façade améliore mieux les contrôles (31,9 % et 54,5 % proches de la surface), mais augmente le nombre de points strictement à l'extérieur (56/69 et 406/629) : le plan passe plus près des surfaces observées sans expliquer intégralement leurs saillies ni leur forme. Aucun des volumes fermés n'est validé comme un extérieur complet : moins d'un quart de tour de prises de vue, pas de vue de l'arrière. Les planches montrent les hypothèses, pas des façades certifiées.

## Reproduction

Prendre, pour `herzjesu_dense` et `castle_entry_dense`, les liens officiels « download images » et « download P-matrices ». Extraire les deux archives de chaque scène dans un répertoire nommé comme elle. La commande attend par exemple `/tmp/epfl/herzjesu_dense/herzjesu_dense/urd/0000.png` et `0000.png.P`. Les empreintes de ces fichiers sont dans le [rapport](external-reconstruction.json). Installer OpenCV, SciPy et Pillow en plus des dépendances de BOLDÜNGO.

```sh
PYTHONPATH=backend python -m scripts.benchmark_external_massings --data /tmp/epfl --output /tmp/boldungo-epfl
```

[Herz-Jesu-P8 : trois cadrages](external-Herz-Jesu-P8.webp) · [surface observée](external-Herz-Jesu-P8-surface.webp) · [entry-P10 : trois cadrages](external-entry-P10.webp) · [surface observée](external-entry-P10-surface.webp). Les OBJ de tous les volumes et des surfaces observées sont régénérés par le script.

Pour éprouver un extérieur réellement complet, employer au prochain essai une orbite de photos couvrant les quatre façades et le toit. Comparer les volumes (et pas seulement des plans proches des points d'une façade) à une référence utilisée après gel.
