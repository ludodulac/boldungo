# Escaliers, terrasse et terrain : examiner une construction que l’on peut parcourir

Point de départ : `e862db2`, branche `feat/photo-reconstruction-validation`.
Huit maquettes comparées (référence incluse), sans retoucher le volume principal, ses ouvertures, ni le profil LEGO. La maquette de référence n'est pas remplacée. Toutes les valeurs de reconstruction sont des rapports à une largeur de façade arbitrairement égale à 1.

## Tour 1 : la porte est ouverte, mais peut-on y arriver ?

L'ancien contrôle inspectait uniquement le joint en haut des marches : **0/25 rayons bloqués**. Le nouveau contrôle déroule un parcours avec chaque marche, chaque changement de direction et un gabarit d'encombrement. Il trouve un **contact avec le linteau par le dessous, avant l'arrivée**, dans les trois gabarits de la maquette de référence ; le plus large rencontre aussi une joue. Il s'agit d'une collision dans le modèle numérique, pas d'un constat de danger dans la vraie maison. Les six comptages de marches par paire de volées sont des essais de géométrie, pas un décompte photographique.

- Variante droite : deux gabarits sans collision de ce type, le plus large en collision ; le départ quitte aussi l'emprise du sol représenté.
- Variante L : la première construction rencontre encore le linteau. Le diagnostic déclenche un recul calculé de la volée supérieure, sans enlever de matière au linteau. La collision disparaît pour les trois gabarits ; l'auto-inspection repère alors que **le départ reculé sort de la zone de terrain modélisée**. La variante n'est donc pas retenue.
- Variante U : deux volées parallèles inverses, reliées par un palier. Le trajet modélisé n'intersecte pas les blocs du portail dans les trois gabarits ; les 15 petits passages témoins au-dessous sont préservés. Un premier U laisse le palier sans appui au-dessus d'un terrain non couvert. La variante suivante teste une bande d'appui et un prolongement de sol distinct, qui joignent nominalement le dessous du palier et le sol proposé. **La présence de ces appuis, la continuité des protections au tournant, la forme du retour et la disponibilité du terrain ne sont pas prouvées.**
- Le moteur distingue contrôle de continuité des limites au niveau des volées, contact avec le plan du mur, dégagement du parcours, et information encore manquante. Les gabarits rectangulaires ne certifient ni la portance ni la conformité du bâtiment. Pas de représentation automatique des marches balancées.

## Tour 2 : ne pas soumettre le contour de la terrasse au seul rectangle

L'essai de pan coupé modifie conjointement le platelage, son chant et le garde-corps. La surface du modèle diminue de **0,83 %**, l'appui bois témoin et la jonction nominale bois/maçonnerie sont préservés. La correspondance du chant gagne **0,31 point** sur une caméra P3 approximative, mais ne s'améliore pas sur les deux autres ; le garde-corps perd légèrement sur la première. Il n'y a pas de raison de promouvoir l'oblique. L'espace sous la terrasse est sondé séparément, sans conclure qu'il est partout libre. Le moteur générique accepte aussi des polygones concaves et les jonctions avec dénivelé.

## Tour 3 : le trait en pente dans l'image ne donne pas une pente du terrain

Une rue à changement de niveau a été rendue, mais reste en concurrence avec un terrain à niveau continu. La bordure, la peinture, le soubassement, le seuil et le poteau sont traités suivant leur rôle. Aucun n'est converti seul en mesure verticale. Les cinq images privées ont été examinées localement. Le contrôle multivue P4/P5 tient les régions cibles hors de l'estimation épipolaire et les défie à deux résolutions. À 1 440 px, **6 correspondances** passent le seuil de 1,8 px dans la région haute parapet/mur ; **0** pour la volée basse et **0** sous le palier, et **une** côté chant du bois. C'est un contrôle de points réservés dans les mêmes photos, pas une calibration ni une identité architecturale. Les anciennes indications VGGT/MASt3R de recouvrement local, les masques SegFormer, la profondeur relative et l'indice de bois du cycle antérieur orientent les questions ; elles ne permettent pas de transférer une forme 3D incertaine dans la maquette.

[Terrain sur la maison, Sceaux et Herz-Jesu-P8](experiments/spatial-terrain/README.md) : masques locaux et points stéréo, photos de contrôle disjointes. Un seul point indépendant candidat au sol pour chaque bâtiment avec la méthode éparse. Trop peu pour confirmer une rupture de niveau ; pas de diagnostic de niveau physique. [Contrôle de l'escalier de Sceaux](experiments/spatial-construction/public-sceaux-stair.json) : le parcours central droit et les bords qui s'évasent sont des hypothèses distinctes. Les largeurs haut/bas apparentes sont de 47 % et 42 % sur deux photos séparées. Les 13 et 12 groupes de lignes n'établissent pas un nombre de marches, et aucun transfert d'un contour 3D métrique n'est annoncé.

## Contrôles et comparatifs

- [1. Référence et volée droite](experiments/spatial-construction/spatial-review-1.webp)
- [2. Escalier en L, avant et après correction](experiments/spatial-construction/spatial-review-2.webp)
- [3. Escalier en U et variante de terrasse à pan coupé](experiments/spatial-construction/spatial-review-3.webp)
- [4. Terrain à niveaux et appui de palier](experiments/spatial-construction/spatial-review-4.webp)
- [Mesures réduites et empreintes des modèles](experiments/spatial-construction/results.json) · [contrôle photo P4/P5](experiments/spatial-construction/photo-witness.json)

Les perspectives et vues de dessus d'une colonne proviennent du même ensemble de triangles. Les coupes croisent les triangles aux mêmes plans, ne rebouchent pas les creux et indiquent en bleu la projection schématique du parcours. Les angles P1/P3 sont des caméras témoins approximatives, pas des projections calibrées. Aucune variante n'est prouvée visuellement meilleure dans la maison réelle. Le U avec appui reste utile comme proposition à contredire, pas comme nouveau relevé.

Pour rejouer, installer NumPy, OpenCV et Pillow dans l'environnement de benchmark. Le constructeur copie seulement les cinq originaux épinglés par empreinte dans un répertoire isolé et refuse la lecture des fichiers annexes du dossier de benchmark. Il réutilise les silhouettes et traces issues des photographies, sans lire les anciens relevés du propriétaire. Ne pas publier les photos, les cartes de profondeur ni les points des correspondances.

```bash
PYTHONPATH=backend:. python -m scripts.benchmark_spatial_construction --output /tmp/spatial-comparatifs
PYTHONPATH=backend:. python -m scripts.audit_spatial_photo_witness --output /tmp/photo-witness.json
PYTHONPATH=backend:. python -m pytest tests/test_spatial*.py
```

Suite utile : vérifier le retour bas entre P3/P5 par correspondance de contours plutôt que par points épars, et réévaluer simultanément la zone du premier appui et l'emprise du terrain. Les photos réservées doivent départager le L et le U sans réutiliser les indices qui les ont construits.
