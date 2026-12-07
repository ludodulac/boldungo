# Caméras et raccordement à la maison entière

Cycle depuis `711964d`. Les sources des photos, le fichier original des croquis, les superpositions et les artefacts 3D privés ne sont pas ajoutés au dépôt. L'essai sur cette maison reste informé par les cycles précédents ; aucun ajustement métrique de la maison n'est revendiqué.

## 1. Maquette de référence, inspectée

Import du GLB figé et rendu sous huit directions, complété par le plan et les coupes précédentes. Les cycles relisent le même GLB : le premier modèle n'est pas réécrit. Contrôles dans Blender sur les maillages réellement embarqués : 7 et 9 marches (comptage provenant de la référence guidée, pas retrouvé automatiquement), aucun écart de boîte englobante sur quatre groupes (joue haute/bandeau, joue basse/retour, poteau/platelage, volée/dalle). Un rayon horizontal suivant la bouche touche bien la porte en retrait ; une incidence depuis le sud touche au contraire le jambage plein. Ces contrôles ne prouvent pas la résistance, la garde au corps, les cotes, ni les parties cachées. Le retour des renforts en Y et la profondeur de la porte restent des hypothèses de la référence.

## 2. Cadrer sans déplacer l'ouvrage

- [Essai sur le module figé et indices automatiques](../camera-refinement/README.md) : optimiser pose et focale sur la façade simplifiée puis contrôler des points différents. Choisir sans vérifier le côté d'observation amenait parfois la caméra derrière le mauvais pan. Le filtre de côté et les directions détectées automatiquement ont réduit les erreurs de cette stratégie, mais P3/P4/P5 locaux n'ont pas donné de recalage fiable. Les ancres d'un mur simplifié ne doivent pas être prises pour un relevé.
- Deuxième essai sur la maison assemblée et bloquée. P1 : quatre angles de chacune des fenêtres hautes et trois points du toit ; fenêtre du milieu et porte basse réservées. P3 : fenêtre haute, rive et coin de façade ; bord du tablier, tête du poteau et autre fenêtre réservés. Matrices testées dans le même GLB pour chaque comparaison. Recherche libre, puis placement dans une enveloppe plausible de prise de vue au sol et roulis limité. Les bornes d'appareil sont des hypothèses explicites, pas des cotes du propriétaire. La photo P2 et les vues rapprochées restent à un cadrage illustratif.

| Scène / vue | RMS réservé : départ → libre → contraint | Contrôle visuel |
|---|---:|---|
| Maison assemblée, P1 (495 px de large) | 75,1 → 85,6 → 48,3 px | Le libre choisit une caméra à 18 unités et fait voir le dessus du toit. Le contraint place le haut plus près, mais accentue le trapèze du bas : pas retenu comme calibration fiable. |
| Maison assemblée, P3 (710 px de large) | 123,2 → 22,8 → 42,1 px | Le libre réduit davantage le score, mais montre trop le pignon droit. Le contraint montre moins de ce pignon, à hauteur de cour. Le poteau et la lisse restent décalés. Usage : comparaison, pas certification. |

La porte la plus sombre n'est pas pour autant l'entrée : croiser le retour du jambage et son ordre d'occlusion sur P4/P5. Un bandeau blanc se poursuivant jusqu'au palier est une indication de continuité, contrairement à un feuillage qui en coupe le profil. Pour le bois, suivre les deux bras du Y jusqu'au même poteau ; n'en déduire ni la position exacte du poteau en profondeur, ni le biais du retour par une seule projection. Les lignes du toit et de la rue appartiennent à des plans différents : un effet de fuite peut donner l'apparence d'une pente ou d'un pan coupé. Détecter un segment, définir à quel élément il appartient, et vérifier son impact sur des repères réservés sont trois étapes séparées.

## 3. Monter, contrôler et corriger

Point de départ maison entière : v4 de l'ancien essai multimodal, conservé dans le dépôt. On ne garde qu'une annexe, et les éléments de façade dessinés pour le contexte de la référence isolée sont écartés. Nouvelle annexe importée par **translation + échelle uniforme**, fixées à partir des seuils et du coin, pas optimisées sur les images.

- Montage A : viser uniquement le coin est. Le centre de l'accès haut manque celui de la porte d'environ **0,43 unité** du modèle.
- Montage B : reprendre le raccord du coin ET du centre de la porte en explorant un hôte **5,9 % plus court**. L'annexe conserve sa géométrie interne et sa même échelle ; les hauteurs sont reprises sans changer d'unité relative. Le centre du seuil se raccorde, avec **0,02 unité** de différence verticale. Cela vérifie un assemblage numérique, pas la longueur réelle de la maison. Les deux jambages de la porte ne sont pas annoncés comme mesurés.
- Le passage d'un faux pan coupé à un seul bord oblique, le raccord de l'escalier et la position guidée du poteau sont visibles dans le rendu entier. Côté rue, la baie basse reprend la lecture en pavés de verre et un trottoir continu suit le profil provisoire. Une première bande de chaussée laissait une plaque suspendue ; la correction ferme maintenant son soubassement. Le toit à deux pans et les ouvertures principales restent hérités ; l'appartenance de la souche et la pente réelle ne sont pas résolues. Le volume mitoyen n'est qu'un contexte.

La [reconstruction publique](../public-building-reconstruction/README.md) produit deux maillages de relief sans repères manuels avec des poses EPFL fournies ; elle ne ferme pas la toiture et l'arrière. Poses EPFL et calibration maison ne sont pas le même test.

## Reproduire

Depuis la racine (Blender, Python du projet, et outils optionnels OpenCV/SciPy) :

```sh
E=docs/experiments
D=$E/pose-integration
blender -b -t 4 --python "$E/multimodal-blind/render.py" -- "$E/multimodal-blind/scene.json" /tmp/base v4
blender -b -t 4 --python "$E/inverse-reconstruction/render.py" -- "$E/inverse-reconstruction/owner-reference.json" /tmp/ref glb
blender -b -t 4 --python "$D/orbit.py" -- /tmp/ref/reference.glb /tmp/orbit
blender -b -t 4 --python "$D/integrate.py" -- /tmp/base/maison.glb /tmp/ref/reference.glb /tmp/east east
blender -b -t 4 --python "$D/integrate.py" -- /tmp/base/maison.glb /tmp/ref/reference.glb /tmp/seams seams
python "$D/check.py" /tmp/east/integration.json /tmp/seams/integration.json
# PHOTOS_LOCAL : 01-original.jpg à 495 × 1100, p3.jpg à 710 × 320, en privé.
PYTHONPATH=backend python "$D/body_pose.py" /tmp/seams/integration.json "$PHOTOS_LOCAL" /tmp/body
blender -b -t 4 --python "$D/render-pose.py" -- /tmp/seams/maison-integree.glb /tmp/body/body-poses.json /tmp/review
```

Suite : passer de segments candidats à des repères identifiés automatiquement, introduire une contrainte multivue sur un même groupe d'arêtes sans absorber leur erreur dans la géométrie, puis ajouter une seconde prise de contrôle qui voit le tablier sans masquer le pied du poteau.
