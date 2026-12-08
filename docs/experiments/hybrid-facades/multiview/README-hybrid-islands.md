# Contrôle des îlots multivues

Le test VGGT-1B (poids recherche, non commerciaux) emploie la révision
et le checkpoint épinglés par `scripts/audit_vggt_cpu.py` : CPU, 2 threads,
raster 504, repères SIFT sur 756. Contrôle public Herz-Jesu-P8 (EPFL)
0001/0002, puis P4/P5. Aucune photo ni géométrie privée n'est versionnée.
Les exécutions privées utilisent le filtre Linux seccomp qui bloque
la création de sockets, vérifié avant d'ouvrir les entrées.

## Contrôles réutilisables

- `fuse_masked_planes.py` transforme un masque image complète EXIF dans
  le raster rembourré du réseau, en érodant une bordure d'un pixel. Il
  réutilise le test de plans de `brickhouse.vision.depth_plane_bridge` :
  ajuster sur un damier de tuiles, tester les tuiles réservées, projeter
  vers l'autre masque après gel de la géométrie. Une profondeur cible
  plus proche peut être une occultation, ce n'est pas un accord.
  Optionnellement, la normale est comparée à MoGe dans le cadre de la
  même caméra, pas dans chaque cadre du monde. Les normales sont non
  orientées pour ce contrôle (signe indéterminé).
- `geometry_islands.py` propose une similitude propre à partir des 3D
  associées aux mêmes pixels d'une photo commune. Les points 3D ne sont
  pas alignés par voisinage. La correspondance raster préserve les centres
  des pixels après redimensionnement. La vérification retient un
  seuil relatif et un ensemble spatial gelés, puis contrôle la couverture
  et la profondeur des points pendant l'évaluation. Un succès reste
  au niveau proposition, jamais un rattachement métrique ou une
  validation indépendante.
- `check_three_view.py` ajuste deux chemins par P4 et P5 sans aucun
  échantillon de P3, quitte ensuite les vues communes et compare les
  points qui devraient coïncider dans la vue P3. La profondeur inférée de
  la troisième vue constitue une épreuve de fermeture, pas une mesure
  externe. Le contrôle révèle des contradictions que masquent les
  correspondances 2D et les ajustements sur l'image de jonction.
- Pour charger les nouveaux fichiers MASt3R avec le script existant
  `technology-review/pairs_run.py`, sauvegarder en plus la matrice
  `matches_held=goods`. Les autres champs sont inchangés. Cette matrice
  privée n'entre jamais dans le dépôt et n'est pas utilisée pour VGGT.

## Reproduction du test de code

```sh
PYTHONPATH=backend python -m pytest -q docs/experiments/hybrid-facades/test_islands.py tests/test_depth_plane_bridge.py
```

## Résultats

- **Public**, 504 px, deux images : 467 références RGB, erreur de reprojection
  médiane 0,489 px ; sur une troisième image exclue de l’inférence, après
  estimation de sa pose, 0,323 px sur 441 autres repères. Face aux matrices
  EPFL : rotation relative à 0,49°, direction du déplacement à 1,57°,
  profondeur relative à 0,75 % et 0,62 % d'erreur médiane sur tuiles
  réservées après ajustement d'un facteur. Ce n'est pas une nouvelle
  comparaison de résolution à protocole identique.
- **Maison, VGGT P4/P5** : reproduction à 1,523 px sur 29 références RGB.
  Sur 302 correspondances réservées produites par MASt3R 512, VGGT donne
  3,14 px médian (9,48 px au 90e percentile), et 18,9 % dans 2 px ; ce
  n'est pas la même population que les références SIFT. La mise en commun
  brute des cartes 3D VGGT et MASt3R n'est pas validée, même pour P4/P5.
- **Segmentation ciblée du support près du passage** : le masque guidé
  intégral mélange les surfaces. Un tiers séparé par lecture visuelle,
  sous le linteau, permet 475 et 554 reprojections compatibles (±4 % de
  la profondeur estimée) dans deux sens. Aucun résultat n'établit
  l'épaisseur des murs, le coin exact ou la profondeur de l'espace couvert.
  Les orientations ajustées VGGT et MoGe divergent de 12,2° et 19,7°.
  Le déplacement de la bande verticalement de ±2–4 points selon cinq
  positions confirme toujours le sens P4→P5 ; trois des cinq positions
  permettent le sens inverse, les deux plus basses étant trop étroites.
- **Maison, MASt3R P3→P4/P5** : confirme 159/159 et 119/119 correspondances
  réservées, mais les deux chemins de rattachement 3D divergent. Sur
  66 583 pixels communs à deux estimations de P3, non utilisés pour
  ajuster les deux transformations, erreur relative médiane 0,325 fois
  le rayon caractéristique, seuls 6,4 % dans 0,12 fois ce rayon. Pas de
  fusion géométrique de P3 : raccord hypothétique par lecture architecturale.
- **Maison, rue** : P1/P2 offre 32 repères MASt3R réservés dans une bande
  étroite de P1 (2,87 %) ; la caméra P2 est inexploitable. Aucun repère
  réservé pour P2/P3. Aucune chaîne métrique rue→jardin.
