# Reconstruction externe : deux bâtiments, une photographie réservée par bâtiment

Deux maillages de façades incluant le relief des ouvrages et le sol visible, produits sans dessins du propriétaire, sans traces manuelles et sans modèles 3D préexistants. Ce sont des surfaces observées, non des bâtiments fermés. Une partie non reconstruite reste un trou sans interprétation; notamment aucune hypothèse de toiture ou d'arrière n'est construite. Cette étude ne prétend pas retrouver la calibration à partir d'images arbitraires.

## Provenance et reprise

Strecha, von Hansen, Van Gool, Fua et Thoennessen, « On Benchmarking Camera Calibration and Multi-View Stereo for High Resolution Imagery », CVPR 2008. [Images et caméras EPFL, notice et téléchargements](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html), jeux **entry-P10** et **Herz-Jesu-P8**. entry-P10 a été téléchargé dans ce cycle; Herz-Jesu-P8 a déjà servi dans BOLDÜNGO, réutilisé ici sans utiliser d'ancien résultat ni ajuster d'hypothèse sémantique à ce monument. Ces essais ne sont donc pas deux scènes jamais regardées par le projet. Ne télécharger que les archives *images* et *P-matrices* correspondantes; aucun LiDAR. Décompresser ensemble les PNG et leurs fichiers PNG.P. Concernant les images brutes et les maillages d'essai : usage local de recherche; non ajoutés au dépôt.

Dans un environnement avec Python, numpy, Pillow et OpenCV :

```bash
experiment=docs/experiments/public-building-reconstruction
python "$experiment/reconstruct.py" /path/to/urd /tmp/scene     --indices 0 1 2 3 5 6 7 --held 4 --disparities 224 --neighbors 2
python "$experiment/novel_view.py" /path/to/urd /tmp/scene/reconstruction.obj
```

Indices triés par nom de vue, rendu 760 px de large et échantillonnage de profondeur tous les 5 px. Les poses fournies sont fixes; la photographie 0004 n'entre ni dans le calcul des correspondances ni dans les couleurs du maillage. Sa pose connue sert exclusivement à rendre et comparer. La routine rectifie des paires proches, calcule une disparité SGBM, triangule dans le repère des poses et assemble une surface par paire. Elle ne pose pas de triangles à travers des sauts relatifs de profondeur >2,5%; le mode gardé exige en plus un retour droite→gauche à 1,5 px près. Les maillages de paires sont superposés dans le même repère, pas fusionnés en un solide étanche. La perspective réservée et un léger déplacement virtuel sont réellement rendus par rasterisation avec occultation. Le déplacement n'a pas de photo de référence.

## Résultats

Premier réglage de rectification à pleine conservation de champ : échec sur entry-P10; le couple d'images s'était réduit à quelques pixels utiles en hauteur. Après contrôle de la rectification et utilisation de la focale moyenne (alpha=-1), la couverture de 0004 par le maillage gardé passe à **59,5%** sur le château et **50,8%** sur l'église avec 1 voisin et 128 disparités. Une seconde passe change **à la fois** le nombre de voisins (2) et l'étendue de recherche (224), donc leurs gains ne sont pas séparables :

| Bâtiment | Triangles du maillage gardé | Pixels couverts dans la vue 0004, sans / avec contrôle droite-gauche | Erreur RGB sur les mêmes pixels, sans / avec |
| --- | ---: | ---: | ---: |
| entry-P10 | 92 958 | 80,3% / 64,7% | 15,26 / 15,09 |
| Herz-Jesu-P8 | 105 843 | 78,5% / 71,5% | 14,73 / 14,74 |

Ce contrôle réduit surtout la couverture. Il n'améliore pas sensiblement l'erreur RGB lorsqu'on compare les mêmes pixels. Cette erreur dépend en plus de la texture, de la photométrie et du maillage; ce n'est pas une erreur métrique. Les mesures de la première passe à 1 voisin n'incluent pas l'intersection des pixels. Voir [journal JSON](results.json).

L'inspection sans couleurs montre que les colonnes et le dessous du balcon dépassent bien du mur au château, mais les garde-corps et la zone sombre du fond sont fragmentés. Sur l'église, l'archivolte et la volée droite restent reconnaissables en volume; le fond sombre, le pourtour gauche et des marches se déchirent. Les trous sombres du rendu sont des **données manquantes**; ne pas les légender comme « vides architecturaux ». Ce test contrôle la contribution du recalage des vues et de la triangulation à la géométrie physique. Il ne valide pas à lui seul la reconnaissance automatique d'un type d'ouvrage ni une reconstruction complète depuis des vues non calibrées.
