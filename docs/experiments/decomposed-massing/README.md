# Photo-décomposition : quatre modèles complets, mêmes caméras

[Comparatif 2640 × 1760, quatre angles](decomposed-massing.webp) · [Données et contrôles](decomposed-massing.json)

Référence de départ : la plus récente variante de hauteur provisoire du commit `4399d23`, recalculée des cinq photographies locales sans cotes du propriétaire. La nouvelle géométrie est **visuelle, non métrique**, non déployée et distincte de toute personnalisation LEGO. Cadrages de comparaison fixes. La planche ne contient aucun pixel photographique.

## Lire avant de dessiner

- **P1** : les quatre principales ouvertures montrent des jambages et traverses en léger relief autour d'ouvertures creuses ; elles ne sont pas interchangeables. Un montant central sur chacune sépare des panneaux visibles. Le petit ensemble bas gauche reste indéterminé ; l'ensemble bas droit évoque plutôt une ouverture large à deux vantaux, avec une subdivision basse. Un changement de couleur marque le pied du mur ; il ne détermine ni structure ni altitude. Les rives obliques sont sombres et étroites. Couleurs et saillies utilisées comme témoins : aucune matière (pierre, bois, métal, PVC) n'est certifiée.
- **P2** : le tuyau vertical visible à la jonction P1/P2 oriente la connectivité de façade ; son diamètre reste pictural. Une limite de revêtement traverse seulement une partie du mur au-dessus d'un remplissage sombre à motifs répétitifs. Elle ne détermine pas un étage. Le trottoir apparaît en dénivelé apparent ; aucune cote de sol n'est déduite.
- **P3/P4** : une séparation façade-toiture est visible vers la maison voisine, qui n'est pas ajoutée au modèle cible. Une subdivision verticale sur l'ouverture haute du jardin est corroborée dans les deux photos. Les parties basses près du platelage restent occultées, sans menuiseries inventées.
- **P5** : le bâti voisin et la souche en limite ne sont pas suffisamment séparés ; leur propriété et la géométrie arrière restent non déterminées. L'escalier, son palier, le bois et le dessous du platelage ne sont pas redessinés par le scénario de relief retenu. Les détections LSD ajoutent des indices d'axes dans les quatre images portrait, pas des dimensions ou une attribution de chaque segment.

## Variantes, test et décision

1. **Référence** : choix de volume au cycle précédent.
2. **Reliefs et creux** : ajout de petites géométries bornées (traverses, seuils, tableaux, subdivisions, tuyau, remplissage sombre rue, changements de revêtement). Aucun déplacement d'ouverture ni changement du gros volume. La ressemblance des façades change de façon visible. Par rapport à la référence, les 11 surfaces de fond des ouvertures sont inchangées en 3D ; le témoin d'ouverture le plus couvert en projection P1 conserve environ 71 % de sa surface sombre après ajout des montants. Il s'agit d'une subdivision et non d'une suppression d'ouverture. La silhouette P1 reste pratiquement inchangée et les trois projections P3 contrôlées restent stables. L'annexe garde exactement sa géométrie et le contrôle nominal d'accès conserve 0/25 rayons bloqués. Garder comme variante visuelle, pas comme scène validée.
3. **Rives et faîtage décentré** : emplacement du faîtage déduit de la rectification P1, de 0,491 à 0,513 largeur de façade. Deux rives minces construites sur les arêtes. Perte de 0,089 point de silhouette P1 par rapport à la référence ; projections P3 stables. Les rives observées sont plausibles, mais ce déplacement de faîtage n'est pas mieux justifié et reste une variante.
4. **Longueur concurrente** : profondeurs approximatives des profils P2 et P3 transposées dans la hauteur du cycle précédent ; 1,004 → 0,904 largeur de façade. Pour le diagnostic, le déplacement en longueur est cohérent pour tous les éléments (les contacts sont transportés avec la coque) ; l'accès reste à 0/25 rayons bloqués. P1 reste stable mais les projections P3 perdent jusqu'à 4,84 points de silhouette et le platelage/escalier seraient étirés longitudinalement. Cette hypothèse de gros volume est rejetée. P3 est déjà une source d'aspect pour cette variante, ses projections ne sont donc pas une validation externe.

Les masques P1/P3 ne sont que des projections sous caméras approximatives fixées avant comparaison, pas des repères 3D calibrés. P3 constitue un contrôle distinct pour les modifications centrées sur P1, mais seulement un contrôle de nuisance pour le modèle de longueur qui l'utilise. Ne pas traiter la stabilité de silhouette comme une validation des dimensions de détail, de la sécurité d'accès, du matériau, d'un inventaire complet, ou de la façade masquée.

Rejouer dans le dépôt (`PYTHONPATH=backend:.`) :

```sh
python -m scripts.benchmark_decomposed_massing --output /tmp/boldungo-decomp
python -m pytest -q tests/benchmarking/test_decomposed_massing.py
```
