# L'ouvrage par surfaces orientées

Départ : `89f2c06`, branche expérimentale `feat/photo-reconstruction-validation`.
Architecture seule. Les cinq JPEG originaux sont vérifiés par empreinte. Les
croquis, mesures, corrections et anciennes scènes du propriétaire n'ont été ni
ouverts ni utilisés. Les photos annotées, tableaux de profondeur, poses, maillages
et comparatif avec pixels originaux ne sont pas ajoutés à Git. Les calculs ont
été faits localement ; seuls les poids et le code publics ont été téléchargés.

## Cycle 1 : reconnaître et remettre en question les orientations

Les cartes lisibles ont été produites avant les variantes 3D. Des polygones
intérieurs revus sur P3, P4 et P5 délimitent des témoins, pas des annotations de
vérité terrain. Les deux couleurs verticales n'impliquent ni identité ni contact.
Les traits inclinés désignent des arêtes, pas des plans de rampe. Les zones de
premier plan et le fond sombre sont distingués de la bouche visible. Les
propositions automatiques complètent la revue : masque grossier SegFormer déjà
calculé localement, normales DSINE stables sur trois focales, préférence pour
l'abstention et ouverture morphologique. Une orientation verticale inconnue n'est
pas classée comme pente.

- **Depth Anything V2** : relecture des cinq inférences locales déjà disponibles,
  opération sur les régions de P3–P5. Une régression affine de disparité donne
  une proposition de normale, mais la focale et surtout le décalage de
  disparité non identifiable la font varier de 7 à 31° pour les surfaces de
  l'ouvrage. Ne pas s'en servir comme calibration.
- **DSINE** : 15 inférences CPU, cinq originaux × 45/60/75° sur le grand côté,
  544 px. Variation pixel médiane 4,37–5,30° entre les deux focales extrêmes,
  90e percentile 10,18–23,28°. P4/P5 : face de la bouche vs retour 85–90°.
  Le mur principal est parallèle au **retour** (1,9–3,0°), pas à la face.
  La joue haute suit le retour (1,9–8°) ; la joue basse intérieure suit la
  face (0,9–8,3°). La première lecture couleur de la face et du retour a donc
  été corrigée. Sur P3, aucune séparation convaincante des deux zones de mur
  sélectionnées ; leur identité n'est pas résolue.
- Les normales DSINE sont en coordonnées caméra et sans position. Les
  propositions de pentes peuvent inclure des débordements de masque. Aucun
  résultat ne permet de compter les marches ou de déduire une pente réelle.

## Cycle 2 : retrouver la même surface sans confondre parallélisme et identité

Deux inférences locales VGGT à 504 px, P4/P5 (53,45 s) et P3/P4/P5 (83,95 s).
Contrôle RGB SIFT hors ajustement : 21 correspondances P4/P5 utilisables dans
chaque essai, reprojection médiane 2,50 px avec la paire et 3,48 px avec le
trio, dans le raster d'inférence. P3 ne fournit que 8 et 6 correspondances
mutuelles avec P4/P5 : pas de contrôle comparable. Les poses et profondeurs
VGGT ne sont pas indépendantes les unes des autres ; il s'agit d'une géométrie
relative et non d'une restitution métrique.

Pour chaque région, les plans sont ajustés sans une partie des cellules
image, puis projetés vers la région RVB témoin de l'autre vue. Le critère
combine normale (≤18°), écart au plan (tolérance 1,2 % de la profondeur
médiane de référence), cellules retenues et recouvrement fini des régions.
Les polygones P4/P5 sont revus indépendamment dans les images, mais les
appellations communes sont des hypothèses à contrôler.

| Surface P4/P5 | Normales des deux plans | Part des sondes 3D cibles dans la tolérance (aller / retour) | Interprétation |
| --- | ---: | ---: | --- |
| Face maçonnée de la bouche | 5,3° | 93 % / 100 % | passe aussi dans le trio |
| Retour de la bouche | 0,8° | 99 % / 100 % | hypothèse locale ; échoue dans le trio malgré 3° |
| Joue basse intérieure | 4,6° | 99 % / 100 % | passe aussi dans le trio |
| Joue haute | 20,4° | 97 % / 3 % | recouvrement nul entre les régions : ne pas joindre |
| Faux appariement face ↔ joue basse | 6,7° (aller) | 0 % / 0 % | orientation proche, mais décalage ×19–21 tolérances |

P5 montre la face maçonnée basse au contact visuel du terrain sur un segment.
Les plans sont quasi perpendiculaires (89°) et compatibles localement avec ce
trait ; ce n'est pas une preuve de contact partout ni du rôle porteur. Le
prolongement vers la maison, les raccords et la continuité derrière le
parapet restent inconnus. La végétation et la joue peuvent cacher le mur ; ne
pas prendre les pixels manquants pour un vide géométrique.

## Cycle 3 : provoquer et corriger des erreurs, sans promotion de la variante

- **Bouche fermée ou en retrait.** Contre-test d'un panneau au nu de la
  façade : 482/531 sondes réservées P4 et 312/337 P5 sont plus loin que le panneau
  (≈91/93 %), après exclusion de la zone sombre ambiguë. Un fond provisoire
  réduit l'erreur, mais la même hypothèse testée depuis l'autre vue laisse un
  grand nombre de points en contradiction ou sans visibilité commune.
  L'hypothèse ouverte ne présume pas un passage traversant ; être en retrait,
  être occulté et être une porte sont trois affirmations distinctes.
- **Angle des deux faces.** Ancrer le retour en P5 puis réserver le trait RGB
  P4 ramène l'erreur médiane de 13,1 à 4,9 px sur l'image de 900 px et garde
  98 % des sondes du retour dans la tolérance (94 % avant). Mais P4 → P5
  dégrade le trait (2,4 → 4,8 px) et fait chuter les sondes du retour de 97 %
  à 0 %. Avec P3 ajouté, le sens P5 → P4 passe de 21,8 à 14,6 px. Aucun
  recollement global ne passe les deux sens.
- **Reconstruction locale.** Trois variantes sont dessinées à partir des
  plans et limites RGB, avec les murs voisins : bouche libre et fond inconnu,
  renfoncement avec fond hypothétique, et contre-test du panneau plein.
  Perspectives, plans, coupe traversant l'ouverture et reprojections P4/P5
  inspectent la même scène par variante. Certains pans restent détachés et
  les reprojections sont des superpositions de recherche, pas des images
  occultées physiquement. La géométrie des marches n'est pas inventée. Aucune
  variante n'a été inscrite dans le modèle de référence.

## Terrasse en bois

Un essai indépendant compare les bandes du garde-corps et de la rive, et
garde la ligne de sous-face hors de l'ajustement. Sur quatre traitements de
P3, elle est prédite à **0,05–0,57°** du trait annoté par une famille
d'arêtes de retour, contre **9,91–10,57°** en prolongeant la direction de
façade. Sa position de départ est donnée par l'image, donc seul l'angle est
testé. DSINE sépare les deux petites zones de rive de 31–44° suivant la
focale. Aucune de ces valeurs ne mesure l'angle en plan. P3/P4 n'ont pas donné
de confirmation commune de la rive (VGGT normales distantes de 42°).
Trois plans provisoires (90°, 76°, 70°) ont été rendus, sans choisir le pan
coupé réel.

P3 : un bras du Y rejoint l'image du poteau à moins de 1,7 px ; l'autre
reste à environ 13 px. P4 : 7,7–10,9 px pour bras/poteau et 16,8–17,2 px
pour bras/sous-face. Le poteau inspecté n'est pas imposé au centre, et sa
position 3D par rapport au coin n'a pas été confirmée. P5 cache le raccord
bois/maçonnerie : on ne prolonge ni ne coupe la rambarde sur ce seul indice.

## Rejouer localement

Depuis la racine (Python, NumPy, OpenCV, Pillow, Matplotlib, PyTorch CPU,
geffnet 1.0.2 pour DSINE), définir `PYTHONPATH=backend:.`. Copier
uniquement les cinq JPEG vérifiés dans un dossier de travail privé `$PHOTOS`.
Écrire toutes les sorties dans `$OUT` hors de Git. Les commandes d’inférence
requièrent les poids déjà téléchargés, sans réseau durant l'inférence :

```sh
python scripts/benchmark_oriented_surfaces.py --photos "$PHOTOS" --out "$OUT" \
  --depth-anything "$LOCAL_DAV2_ARRAYS"
python scripts/audit_surface_normals_dsine.py --upstream "$DSINE_SRC" \
  --checkpoint "$DSINE_PT" --out "$OUT/dsine" --regions --images "$PHOTOS"/0?-original.jpg
python scripts/label_surface_orientations.py --normals "$OUT/dsine" \
  --semantics "$LOCAL_DAV2_ARRAYS" --photos "$PHOTOS" --out "$OUT"
python scripts/audit_vggt_cpu.py --upstream "$VGGT_SRC" --weights "$VGGT_PT" \
  --edge 504 --audit-edge 1536 --output "$OUT/vggt45.json" \
  --private-arrays "$OUT/vggt45.npz" "$PHOTOS"/04-original.jpg "$PHOTOS"/05-original.jpg
python scripts/audit_oriented_surface_relations.py --arrays "$OUT/vggt45.npz" \
  --views 4 5 --out "$OUT/relations45.json"
python scripts/render_oriented_assembly.py --arrays "$OUT/vggt45.npz" \
  --photos "$PHOTOS" --out "$OUT"
python scripts/benchmark_surface_timber.py --output "$OUT/timber.json" \
  --private-board "$OUT/terrasse-surfaces.jpg"
```

Pour le trio, ajouter P3 en première entrée et utiliser `--views 3 4 5`.
DSINE : source `ef0c2afa32b4dd19cb8ca4567c652802cd92591c`, poids
SHA-256 `629472c66ea9ec83bab6ba7c957ad7d983bb9c91063a54ad74ff5b8229cbf22f`.
Le script VGGT vérifie lui-même les empreintes des poids et de la source.

Tests : **2 143 réussis, 4 ignorés**, suite existante exécutée à l'exception
des deux historiques mobiles `test_lego_progress_mobile.py` et
`test_visionneuse2_mobile.py`. Parmi eux, 10 nouveaux tests : plan relatif,
cellules réservées, orientation sans identité, occultation, abstention et
tests bois. Les résultats incluent des essais sur les vraies photographies,
pas uniquement des fixtures synthétiques.

### Références et prochaine étape
- [DSINE : normales de surface tenant compte de la perspective](https://openaccess.thecvf.com/content/CVPR2024/papers/Bae_Rethinking_Inductive_Biases_for_Surface_Normal_Estimation_CVPR_2024_paper.pdf).
- [VGGT : caméras, profondeur et unprojection](https://github.com/facebookresearch/vggt).
- [Depth Anything V2 : profondeur relative et limites de l'échelle](https://depth-anything-v2.github.io/).
- [PlaneRCNN : segmentation planaire par régions](https://openaccess.thecvf.com/content_CVPR_2019/papers/Liu_PlaneRCNN_3D_Plane_Detection_and_Reconstruction_From_a_Single_Image_CVPR_2019_paper.pdf),
  piste étudiée mais non exécutée ici ; modèle surtout évalué en intérieur.
- [Continuité perceptive et occultation](https://pubmed.ncbi.nlm.nih.gov/9797923/) :
  une jonction en T est un indice, pas une preuve de continuité.

Prochaine expérience : réserver un trait de raccord maçonné complet, ajuster
la pose P4/P5 par des repères de façade indépendants et comparer l'effet sur
les contacts, pas seulement la bouche. Tester ensuite si une vue supplémentaire
ancre la terrasse sans dégrader le portail. Figer les variantes avant
d'évaluer séparément avec les croquis du propriétaire.
