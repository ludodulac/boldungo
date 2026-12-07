# Deux bâtiments ordinaires : essai 3D de surfaces éditables

Source nouvelle : [Drone Building Scans, Matt1up](https://huggingface.co/datasets/Matt1up/drone-building-scans), CC BY 4.0, deux bâtiments commerciaux. Seulement cinq RGB rééchantillonnées par tentative, sans métadonnées EXIF/GPS, sans poses, repères métriques, nuages ou maillages fournis. Le journal donne les noms originaux exacts. La sélection manuelle de groupes de prises proches et de la catégorie approximative de capture (vue de niveau ou nadir) ne constitue pas de reconnaissance autonome. Elle intervient après l'échec sur des groupes couvrant des angles éloignés.

## Méthode

1. COLMAP/SIFT estime un modèle à focale partagée à partir des 5 images et ignore le sixième fichier pour l'ajustement.
2. La sixième vue sert à la comparaison : on retrouve ses correspondances 2D–3D et on ajuste sa pose sur deux tiers de celles-ci. Le tiers restant donne une erreur de reprojection. C'est un contrôle de points homologues, pas de cotes.
3. On réutilise la stéréo RGB du précédent cycle pour ajouter des échantillons de profondeur à la région déjà soutenue par SfM. Les surfaces sont extraites par consensus plan robuste, avec un contour convexe provisoire et l'orientation caméra comme indice de verticalité. Le plan du sol doit être compatible avec l'orientation attendue; le plus grand plan n'est plus automatiquement déclaré sol. Un modèle à polygones nommés, séparables et éditables au format OBJ est produit.
4. Les projections de murs sont auditées sur une silhouette annotée **uniquement** dans la vue réservée. Cette région ne sert ni à reconstruire les surfaces, ni à régler leur orientation. Les ouvertures sont incluses dans l'enveloppe projetée : le test ne prouve pas qu'elles soient closes. Le script rend aussi une nouvelle perspective du même modèle, sans utiliser les pixels de la vue réservée comme texture.

## Résultats finaux

| Modèle | Caméras enregistrées (5 d’entrée) | Erreur médiane / points réservés | Surfaces nommées | IoU de l’enveloppe de mur dans la vue réservée |
| --- | ---: | ---: | ---: | ---: |
| Toit plat, flat-roof | 5 | 1,04 px / 61 | 4 | 0,761 |
| Bardeaux, shingle-roof | 4 | 0,72 px / 70 | 5 | 0,659 |

La maquette A sparse de l'usine rapprochait 5 poses, mais prenait une grande face dressée pour le sol; les maquettes finales ajoutent une preuve de verticalité approximative et la profondeur stéréo. Les deux maquettes montrent maintenant effectivement le sol et une façade; la version bardeaux déborde à droite et sous la façade (précision de silhouette 68 %). Les fenêtres n'ont pas encore été découpées. Une nappe inclinée près du toit reste non classée, et aucune toiture complète, épaisseur de mur ou face arrière n'est revendiquée. Un autre jeu d'images nadir du bâtiment à bardeaux a enregistré 5/5 et donné un résidu réservé de 0,79 px, mais n'a pas produit de meilleure maquette architecturale de façade. De nombreuses répétitions et de larges changements de point de vue ont empêché le recalage de plusieurs autres jeux de 5 images.

Les mesures d'IoU sont des superpositions de surface apparente sur ces deux vues, pas des preuves métriques ou de complétude. L'enveloppe convexe n'est pas le joint réellement observé, peut relier deux zones sans preuve et ne dessine aucun vide. Une maquette complète et cohérente à partir de cinq vues disjointes reste à établir. Rien n'est ajouté au jeu ou à la maison privée pour compenser une erreur de caméra.

## Exécuter

Télécharger les six fichiers dont les chemins source figurent sous source_images dans [results.json](results.json), les redimensionner en 1500 px de large et sauver en JPEG sans EXIF sous les indices .jpg correspondants. Dépendances : pycolmap 4.2, OpenCV, NumPy, SciPy, Pillow. Depuis la racine :

```bash
experiment=docs/experiments/semantic-public
stereo=docs/experiments/public-building-reconstruction/reconstruct.py
python "$experiment/experiment.py" /photos/flat-roof /tmp/flat --capture level \
    --fit 033.jpg 034.jpg 035.jpg 036.jpg 037.jpg --held 038.jpg --stereo-module "$stereo"
python "$experiment/assess.py" /photos/flat-roof /tmp/flat/result.json "$stereo"
python "$experiment/experiment.py" /photos/shingle-roof /tmp/shingle --capture level \
    --fit 279.jpg 280.jpg 282.jpg 283.jpg 285.jpg --held 284.jpg --stereo-module "$stereo"
python "$experiment/assess.py" /photos/shingle-roof /tmp/shingle/result.json "$stereo"
python -m pytest -q "$experiment/test_experiment.py"
```

Deux contrôles synthétiques ciblés réussis (rôles séparables/OBJ et une façade isolée ne devient pas le sol). Les captures, maillages et rendus ne sont pas inclus dans le commit.
