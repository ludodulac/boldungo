# Assembler un ouvrage, sans confondre contact et continuité

Départ : `1ad2946`, branche `feat/photo-reconstruction-validation`.
Architecture et non LEGO. Reconstruction avec les cinq JPEG vérifiés ;
pas de cotes, croquis ou anciennes corrections du propriétaire, ni de maquette
existante comme entrée. Les poses sont provisoires. Les images, annotations
illustrées, rendus privés et résultats intermédiaires restent hors Git. Pas
de transmission des photographies à un service externe.

## 1. Joints bornés et volumes

`architectural_join.py` teste deux segments finis et leur recouvrement, pas
la seule proximité de leurs droites ou des deux plans infinis. L'appartenance
à la maison, au portail ou à l'escalier reste distincte même lorsqu'un
raccord semble plausible. Un pot ou une feuille ne peut pas fusionner deux
faces. Une face extrapolée fournit un raccord **dans une hypothèse** et non
une preuve de continuité. On peut extraire les paires de segments directement
des contours finis de deux faces.

La maçonnerie du portail est reconstruite comme un ensemble de cellules
occupées, en retirant explicitement les cellules du passage. Les faces
internes entre deux cellules occupées sont supprimées. Les contrôles
détectent un bord ouvert, une orientation contradictoire et les jonctions
d'arêtes non-manifold (plus de deux triangles). On ne bouche pas le passage
pour rendre l'enveloppe étanche. La fermeture d'une enveloppe n'est ni
une preuve de sa géométrie réelle ni une vérification de portance.

**P4/P5, arête du retour.** Un autre essai rétroprojette deux petits
contours bornés sélectionnés séparément sur les faces avant et latérale,
sur un éventail de poses et de positions du plan latéral. Avec une
tolérance de 0,12 largeur d'ouverture et un segment partagé d'au moins
0,13, 12/12 poses P4 et 8/10 P5 trouvent un rapprochement. Les positions
latérales tolérées ne sont pas les mêmes : 0,56–0,72 P4, 0,52–0,61 P5.
C'est un indice compatible avec un coin maçonné, pas la localisation
précise du joint ni une cote. Les poses et l'hypothèse orthogonale
participent aux résultats.

## 2. Reconstruire puis inspecter huit variantes maçonnées

On réutilise `independent_ouvrage.py` pour matérialiser marches, volées,
palier intermédiaire, parapets et raccord nominal au palier haut.
Le portail, son linteau, ses jambages et le vide forment un ouvrage avec
délimitation du sol. Les parois de maison ne sont que du contexte
provisoire, parallèle au retour ; les déclarations de raccord sont
étiquetées comme hypothétiques. La maison n'est ni recalée ni modifiée.

Hypothèses : en L avec joues maçonnées, en U, dessous ouvert, fond reculé,
panneau au nu du front (contre-test), maison séparée par un jeu, palier en
L déplacé, et correction de l'assemblage en U. Les deux jambages et la
dalle sont fermés de façon cohérente dans le modèle ; la géométrie cachée
des parapets, de la maison et du fond n'est pas mesurée. La vérification
spatiale des marches et paliers reste en statut inconnu à cause du
contexte non modélisé, même quand aucun obstacle modélisé n'est signalé.
Les compteurs de marches des variantes ne sont pas déduits des photos.

Les zones P4/P5 ont été relues avant la reconstruction. Le contour du
pot, de la végétation et des pièces au premier plan est neutralisé,
ainsi que la zone sombre pouvant cacher davantage. Le tampon de profondeur
ne compte que la première face rencontrée et distingue les joues, le
palier/portail, le sol, l'arrière et le contexte. Un obstacle « précoce »
est un hit avant un quart de la profondeur nominale, pas une mesure de
la profondeur réelle. Scores par région : la même grande façade
ne peut compenser une mauvaise joue ou un passage obturé.

### Essai initial, correction, contre-vérification

- **Panneau plein** : 100 % des rayons testés dans la bouche (arrondi)
  sont interceptés trop tôt dans P4 et P5. Laisser la bouche ouverte ou
  poser un fond reculé produit pratiquement le même test proche.
  La méthode ne conclut ni à une traversée ni à une porte.
- **Réglage d'approche de l'escalier** : 75 assemblages en U, choix sur
  la bouche et la joue basse intérieure P5. Six respectent la borne
  d'occlusion ≤20 % au raster réduit ; parmi eux on maximise la couverture
  partielle de la joue. La solution recule la volée basse de 0,40 largeur
  relative et raccourcit sa course (1,75→1,10) tout en augmentant celle
  de la volée haute (0,92→1,15). Ces rapports sont des hypothèses.
- **P5, raster 405 × 900** : première pose, 45,7→9,4 % de la bouche
  occultée trop tôt entre l'U initial et la variante corrigée ;
  couverture de la joue intérieure 87→99 %. Dans la seconde pose,
  l'occultation passe de 44,7 à 6,1 %. La bande extérieure, hors sélection,
  passe de 18 à 26 % : toujours loin d'une forme fidèle.
- **P4 réservée** : l'occultation de la bouche s'améliore de 19 à 16 %,
  mais la couverture de la joue intérieure tombe de 87 à 37 %.
  Le retour du portail ne correspond qu'à environ 6 % de sa zone en P5
  contre 100 % en P4. Aucune variante n'est acceptée.
- **Contrôle photo supplémentaire** : estimer la profondeur du retour
  sur une vue et réserver sa pointe sur l'autre laisse varier l'erreur
  d'environ 5 à 160 px selon la hauteur et la pose ; beaucoup de choix
  tombent à la limite du balayage. Ne pas prendre le meilleur cas pour
  une localisation robuste du palier.

## 3. Terrasse bois : cinq assemblages et un contrôle de connexion

Le platelage et le pan incliné délimitent une emprise. Le garde-corps suit
son bord (joints de retour continus dans le modèle), la poutre est sous la
surface et les deux bras du Y et le poteau ont des contacts **finis** :
une direction en photo ne peut pas pallier l'absence d'une surface d'appui.

Une variante centrée, un rectangle décentré, deux variantes avec pan coupé
et une variante volontairement disjointe ont été rendus. L'ajustement à
six repères de rive/garde-corps P3 laisse les traces du poteau et des
bras en réserve. À 960 px de largeur et selon les traitements :

| Essai | Écart latéral de l'axe du poteau, P3 |
| --- | ---: |
| Centré | 73,8–75,7 px |
| Rectangle décentré | 18,4–22,3 px |
| Pan coupé, poteau proche du bord | 24,5–26,5 px |
| Pan coupé, poteau reculé | 12,5–14,0 px |

Le recul dégrade le bras droit : 2,5–2,9→7,9–9,4 px. Un jeu de 0,026
dans le modèle rompt le contact des bras avec la poutre et le chemin
vers le sol, alors que la direction projetée du poteau varie à peine.
P4 montre un indice bras–poteau mais laisse incertain l'appui à la
sous-face ; P5 masque le joint côté maçonnerie. Ni le plan exact,
ni l'ancrage réel, ni l'implantation 3D du poteau ne sont validés.

## 4. Contrôles sur d'autres bâtiments

La courbure du profil est comparée à une ligne droite sur des points
marqués alternés et réservés :

- [Kilmahew, Lairich Rig, vue du passage](https://www.geograph.org.uk/photo/1594755)
  et [vue d'ensemble](https://www.geograph.org.uk/photo/1594750) :
  médiane 0,17 contre 6,60 px. Un fond visible, une paroi et le contexte
  indépendant étayent la continuité d'un vide. Retirer ce témoin
  redonne « vide proche seulement », sans certifier la traversabilité.
- [Fleckenstein, Nemracc](https://commons.wikimedia.org/wiki/File:Outside_staircase_of_Ch%C3%A2teau_du_Fleckenstein_01.jpg) :
  0,55 contre 3,61 px. La zone sombre voisine est plus sombre que la
  vraie ouverture (24 contre 53 de luminance médiane). L'entrée couverte
  reste étayée sans conclure que le côté lointain est un débouché.

Ces contrôles publics sont des essais sur traces et visibilité réelle ;
ils ne sont pas une restitution métrique des deux bâtiments.

### Méthodes existantes étudiées

- [O-Snap](https://www.cg.tuwien.ac.at/research/publications/2013/arikan-2013-osn/) :
  rapprocher des patches bornés selon des adjacences plausibles.
- [PolyFit](https://3d.bk.tudelft.nl/liangliang/publications/2017/polyfit/polyfit.html) :
  sélectionner des faces candidates à partir de plans et fermer une enveloppe.
- [Kinetic Surface Reconstruction](https://doc.cgal.org/6.1.3/Kinetic_surface_reconstruction/index.html) :
  partition locale par extension bornée de surfaces.
- [Labatut et al.](https://imagine.enpc.fr/publications/papers/CGF09.pdf) :
  utiliser les rayons de visibilité pour contraindre le volume. Une
  région cachée derrière une mesure plus proche reste non observée.

Le prototype adapte leurs principes. Il n'exécute pas ces bibliothèques
ni leurs algorithmes complets.

### Rejouer

```sh
export PYTHONPATH=backend:.
python scripts/audit_masonry_corner_intervals.py --photos "$PHOTOS" --out "$OUT/corners.json"
python scripts/benchmark_masonry_assembly.py --photos "$PHOTOS" --out "$OUT"
python scripts/benchmark_timber_assembly.py --output "$OUT/timber.json" \
  --private-board "$OUT/timber.jpg" --private-projection-board "$OUT/timber-projection.jpg"
python scripts/audit_public_assembly.py --public-dir "$PUBLIC" --out "$OUT/public.json"
python -m pytest -q tests/vision/test_architectural_join.py tests/test_masonry_assembly_benchmark.py \
  tests/test_timber_assembly.py tests/test_public_assembly.py
```

Le PDF privé contient perspectives, plans, coupes et surimpressions
avec masque. Tous les rendus d'une variante utilisent le même état
géométrique ; le rapport fixe son empreinte. Les tests vérifient la
géométrie du modèle, pas la vérité de l'hypothèse. **17 tests ciblés**.

Prochaine expérience : poser les repères indépendants sur la maison
plutôt que sur la seule bouche, puis réserver une arête complète et
revalider conjointement la joue extérieure et la pointe du retour.
Figer les variantes avant tout contrôle séparé avec les croquis.
