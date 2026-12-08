# Sections publiques · pose connue et géométrie assemblée

Deux cas publics [EPFL](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html), **entry-P10** et **Herz-Jesu-P8**. Source : C. Strecha, W. von Hansen, L. Van Gool, P. Fua et U. Thoennessen, *On Benchmarking Camera Calibration and Multi-View Stereo for High Resolution Imagery*, CVPR 2008. Aucun fichier photo ni maillage de référence n'est redistribué ici. Ne pas traiter la disponibilité publique comme une licence commerciale. Aucune photo ni correction de la maison privée n'intervient.

1. Recalcul stéréoscopique CPU SGBM (lecture croisée gauche/droite) séparément à 760 × 507 : paires 0000/0001 et 0007/0008 pour entry-P10 ; 0002/0003 et 0006/0007 pour Herz-Jesu-P8. Les matrices de projection sont celles fournies par EPFL, aussi pour le rendu de contrôle. **Ce n'est pas une démonstration de recalage automatique.** Le code stéréo reprend les primitives de l'essai public BOLDÜNGO précédent sans importer son maillage ni utiliser le LiDAR.
2. Sélection visuelle des zones de pierre hors ouvertures, SVD sur les inliers d'un RANSAC et contrôle séparé d'un échantillon de profondeur par paire. La même orientation nominale ne suffit pas : écart angulaire, déplacement normal relatif, couverture robuste et résidu réservé doivent tous rester sous leur limite. Les deux plans locaux principaux concordent à **0,80°**, décalage normal 1,40 % de la distance d'observation relative (entry), et **0,15°**, 0,12 % (Herz). Les zones d'aile ou de joue observées de biais n'ont pas satisfait une preuve de plan : 7 points château ; échantillon contaminé église (24,3 % d'inliers et normale à 9,5° du plan principal). Elles ne justifient pas un raccord de volumes invisibles.
3. Observations visuelles transformées en repères 2D : baies, arcs, bord du balcon, portes au fond. Le modeleur exporte trumeaux, linteaux, vitrages en retrait, balcon et garde-corps, colonnes et marches ; trois porches réellement creux avec archivoltes et vantaux distincts. Deux variantes de profondeur à poses fixes : relief presque nul, puis relief déduit. La version d'inspection corrige notamment le faux ciel des tympans dans les premiers rendus des porches, relie les seuils et retire un relief décoratif spéculatif au château.
4. Le balcon du château dépasse de **7,42 %** de la largeur de la section : triangulation des deux vrais coins homologues du rail avant (résidu d'ajustement max 1,34 px). Une bande stéréo mélangeait l'arrière et le passage et prédisait le mauvais signe : rejet. Les vantaux des trois porches de l'église ont des retraits distincts : **12,53 %, 7,37 %, 12,54 %** de la largeur de la section, avec 1 510, 726 et 294 points de profondeur bruts dans les zones choisies, respectivement. Ce nombre inclut des pixels spatialement corrélés ; ce n'est pas un nombre de preuves indépendantes.
5. Contrôle avec les vues 0004/0003 (entry) et 0004/0005 (Herz) non utilisées pour fixer les repères 3D. Sur les **angles du rail** : médiane 46,23 → 2,37 px et 35,17 → 5,81 px (2 points par vue). Sur le **bas du vantail** : 23,20 → 3,65 px et 25,12 → 3,29 px (2 et 3 points). Comparaison sur les mêmes X/Z, mêmes caméras, en ne changeant que la profondeur de ces témoins. C'est l'erreur de projection de quelques repères annotés visuellement, ni l'erreur maximale du modèle ni une précision architecturale absolue. Voir [controls.json](controls.json).

Les deux sorties réouvrent dans Blender 4.3.2. **426** objets maillés château et **281** église, chacun fini, de volume strictement positif et fermé par arêtes ; il ne s'agit pas d'une preuve de non-intersection de la maquette entière. Les collections séparent les murs, les baies, les ouvrages, les limites inconnues et les caméras. Les objets distinguent une géométrie déduite des détails supposés ; les preuves observées résident dans les repères photo (pas dans un solide déclaré exact). Certaines croisées, marches et corniches restent approximatives ; éléments sculptés non reconstruits. Vue haute et perspective montrent les vides et les appuis du modèle ; les façades latérales, les toits et les intérieurs ne sont pas reconstitués. Le nombre de marches, les balustres et le fond maçonné autour des vantaux sont provisoires.

## Reproduire

Disposer des photos EPFL et de leurs matrices .png.P dans une racine dont les sous-dossiers sont entry/castle_entry_dense/urd et herz-combined. Lancer depuis ce dossier expérimental (NumPy, Pillow, OpenCV, Blender 4.x) :

```sh
export BOLDUNGO_EPFL_ROOT=/chemin/vers/les/donnees-epfl
OPENBLAS_NUM_THREADS=1 python layout.py
python check.py
for case in entry herz; do
  blender -b -t 3 --python model.py -- out "$case"
  blender -b "out/$case-refined.blend" --python verify_blend.py
done
python panel.py
python -m pytest -q test_public.py
```
