# Brame-Bennett (Braeme), HABS LA-40

Photos Richard Koch, Historic American Buildings Survey / Library of Congress, domaine public fédéral américain. [Sources individuelles et crédits](https://commons.wikimedia.org/wiki/Category:Brame-Bennett_House). P1–P5 : deux frontales, latérale et arrière plus un détail de porche. Photographies prises en 1935–1940 ; une différence entre deux années ne signifie pas automatiquement une erreur de maquette. La réserve P6 était un détail, non une sixième vue large ; son JPG a été téléchargé après écriture de l'empreinte du modèle.

| Étape | Observation dominante | Passage au modèle et correction après inspection |
|---|---|---|
| 1 — Volume et toit | P1/P2 fronton, P3 eave longue, P4 pignon arrière, P5 joint entre rive et fronton | Axes relatifs, pente et deux versants. La première couverture indépendante faisait une rupture visible en vue trois quarts. P5 conduit à prolonger le toit et à remonter la vraie limite du mur. |
| 2 — Façades et niveaux | P1/P2 rue/jardin/seuil, P3 galerie et aile plus basse, P4 pieds masqués, P5 soffite | Plateau d'entrée distinct du sol, socle, niveau des ouvrages. P3 donne l'orientation de l'aile : le porche est à droite sur la photo ; l'aile a été replacée sans inverser la disposition de P2. Pas de plancher intérieur déduit. |
| 3 — Baies | P1 fenêtres masquées partiellement, P2 porte et imposte, P3 baies basses, P4 vitres en série, P5 baies au fond | Quatre ouvertures individuelles visibles sous le porche, éventail au-dessus, cadres révisés. Le premier rendu ressemblait à une façade symétrique sans retrait ni imposte. Pas de miroir sur le côté caché. |
| 4 — Ouvrages | P1/P2 files de supports, P3 deux petits pignons et une zone à claire-voie, P4 auvent, P5 fûts ronds alignés | Plancher, poutre, plafond, axes et chapiteaux éditables, couverture commune ; deux ailes plus basses avec pignons et garde-corps. La première aile révisée paraissait pleine ; séparer les parties ajourées et prolonger raisonnablement le volume bas. Deux positions de fûts masquées restent hypothétiques. |
| 5 — Raccordements | P1/P2 marche du jardin distincte ; P3/P5 vide latéral du porche ; P4 réunion arrière mal visible | Laisser la galerie et son côté ouverts. Isoler déplacement rue/jardin et entrée. Deux éléments bas à l'arrière, inversés lors de l'inspection puis remis dans l'ordre « vitrage à gauche, petit auvent au centre ». Ne pas fusionner le pignon éloigné sans preuve. |
| 6 — Détails | P1/P3 souches, P2 divisions radiales, P3 claire-voie, P4 végétation, P5 bande de corniche | Stacks en contact avec le toit, meneaux et corniche. Révision du bandeau de toit latéral pour fermer une mince brèche de rive, sans boucher la galerie. Aucun arbre ou clôture à titre de géométrie architecturale. |

Le fichier `brame.py` garde les 30 observations P1–P5 par niveau et les provenances des maillages. Les composés passent de 38 à 107, puis 132 objets éditables ; ce nombre ne mesure pas la ressemblance. Plans extérieurs, structure des charpentes, nombre des fûts occultés et raccord arrière inconnu. Les photos de contrôle ne valident pas des dimensions.

P6 montre une porte à persiennes, un auvent d'entrée porté par des **consoles de façade** et une sous-face ornée. Ni ces consoles ni cette porte n'ont été retrouvées. Le détail n'est pas attribué d'autorité à l'auvent central de P4 : les coordonnées correspondantes ne sont pas prouvées. Le modèle gelé n'a pas été retouché à partir de la réserve.

## Expérience de proportions après la première inspection
P2/P3 : deux paires de fenêtres pour ajuster, trois familles réservées par vue. Pas de caméra initiale héritée de l'ancienne géométrie. Un premier jeu latéral réutilisait des baies trop rapprochées visuellement ; erreur moyenne d'ajustement autour de 22 px. Après correction des instructions de l'aile et reprise des deux ouvertures réellement observables, l'ajustement latéral descend à 13,9–14,3 px selon l'hypothèse ; les réserves sont conservées. Les caméras collent assez aux baies ajustées mais pas aux autres ouvrages.

| Géométrie | Résidu réservé par famille P2 | Résidu réservé par famille P3 |
|---|---:|---:|
| Compacte | 56,21 px | 286,91 px |
| Intermédiaire | 72,42 px | 227,91 px |
| Profonde | 94,24 px | 123,54 px |

Les erreurs latérales restent trop grandes pour trancher. Les repères ajustés sont coplanaires dans chaque vue, obliquité et focale ne sont pas établies. Le meilleur rendu métrique P3 est trop plongeant ; P2 élargit le portique au-delà des bords photographiés. Les vues de présentation ne sont pas des recalages validés.

## Rejouer
1. Écrire les noms P1–P5 depuis `brame-sources.json` et vérifier leurs empreintes.
2. `PYTHONPATH=backend python docs/experiments/direct-vision-next/brame.py DOSSIER`.
3. `blender -b -t 2 --python-exit-code 1 --python docs/experiments/direct-vision-next/brame_render.py -- DOSSIER reviewed 1 2 3 4 5 6` ; premières étapes pour `first` et `revised` sur la même règle.
4. Appeler `brame_camera.py`, puis `brame_fitted.py` pour voir exactement les hypothèses comparées.
