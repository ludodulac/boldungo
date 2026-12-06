# Investigation récursive : repérer, mettre à l'épreuve, comparer

Départ : `ee55c3f`. Trois passages ont été exécutés sur les cinq originaux : recherche d'indices sans tracés de départ, variantes de terrasse, puis reconstruction avec parapets. Les nouvelles maquettes sont des **variantes expérimentales**. Ni la scène de référence, ni le site ne changent.

- [Terrasse : quatre cadrages avant/après](experiments/photo-investigation/recursive/comparatif-01-terrasse.webp)
- [Parapets : mêmes cadrages avant/après](experiments/photo-investigation/recursive/comparatif-02-parapets.webp)
- [Rapport complet compressé](experiments/photo-investigation/recursive/blind-recursive.json.gz), [résumé exploitable](experiments/photo-investigation/recursive/summary.json), [comparaison avec la cote, après gel](experiments/photo-investigation/recursive/post-hoc.json), [contrôles extérieurs ETH3D](experiments/photo-investigation/exterior-transfer-controls.json)

## 1. Les indices déclenchent des recherches, pas des certitudes

`run_automatic` recherche sur les cinq images entières des arêtes candidates (LSD et Canny/Hough), puis contrôle le contraste sur des pixels mis de côté. Deux bandes voisines servent de contrôles au test sur le fût ; le test des montants de terrasse compare notamment une bande au-dessus de la lisse. Ces contrôles sont internes à une image, pas des vues indépendantes. Les géométries, les classes possibles et les inconnues sont stockées séparément.

- **Poteau, P2.** Deux bords sur environ 455 px. Un motif interne se répète : corrélation 0,533 sur la partie de l'image non utilisée pour l'ajustement, contre 0,199 sans tenir compte de la largeur projetée. Les bandes voisines obtiennent −0,058 et −0,103. Cela privilégie un fût structuré à un tube uniforme, sans certifier le modèle. La pose, le pied au sol et la relation de profondeur avec la façade restent à retrouver. Le [guide Enedis](https://www.enedis.fr/media/4053/download#page=27) distingue hauteur nominale, implantation et hauteur hors sol. Le logiciel peut comparer cinq profils à hauteur nominale donnée, mais aucune hauteur de ce poteau n'a été choisie.
- **Trottoir, peinture et terrain.** P1 donne des arêtes de bordure compatibles avec deux bords ; P2 n'apporte pas de second profil reconnu. La limite de couleur concurrence de simples changements de matériau, des lisses ou des ombres. Le [Cerema](https://app-nc.cerema.fr/accessibilite_standard_cnig_profils_usagers/) documente les profils et les abaissements. Ni le coin commun de la bande, ni le contact rue–façade, ni des niveaux différents sous palier/terrasse ne sont établis. La pente apparente n'est pas une pente du terrain.
- **Gouttière.** P2 propose un raccord près de l'extrémité de l'égout et d'une verticale (écarts d'environ 5,7 et 0,4 px aux extrémités détectées). Le cadrage masque le haut ; les angles de maçonnerie d'autres vues peuvent aussi déclencher ce test. Les [profils VMZINC](https://www.vmzinc.com/fr-fr/evacuations-d-eaux-pluviales/gamme-de-gouttieres-vmzinc) ouvrent des pistes concurrentes. Le développé de la feuille n'est pas le diamètre ni la dimension à prendre sur cette photo.
- **Ouvertures et éléments constructifs.** Un cadre candidat déclenche des vérifications sur l'hôte, les bords, le vitrage et les vantaux. Un bord horizontal déclenche un contrôle des répétitions et de la liaison à la structure. P3 est la seule vue où le test retient un motif de lisse et de montants sous le trait : 432 px contre 544 px pour l'arête de toit candidate, soit **79 % de portée apparente**. Cela ne mesure pas le bois ni le platelage. Le [guide FCBA diffusé par Fibois Bretagne](https://www.fiboisbretagne.fr/guide-de-conception-et-de-realisation-des-terrasses-en-bois/) aide à distinguer platelage et structure. Aucun espacement normalisé de montants n'a été supposé.

Le moteur enchaîne les questions entre familles (poteau → contact au sol → terrain → rattachement à la façade, par exemple), fixe un budget et garde les hypothèses concurrentes. À cette étape, la recherche documentaire **sélectionne automatiquement des sources primaires dans un catalogue local** ; elle ne lance pas de recherche Internet libre. Aucun original n'a été envoyé à un service externe.

## 2. La terrasse est trop petite dans l'image, pas nécessairement en mètres

P3 fournit des contours 2D relus : enveloppe visible du garde-corps et de la terrasse, zone de comparaison, murs, ligne de toit et ouverture supérieure. Les candidats sont comparés aux pixels réellement visibles du rendu sous trois positions de caméra approximatives, figées avant le classement. Les limites de la façade calent le cadrage, pas la terrasse. Ce n'est pas une calibration photographique ; les coins voisins et la végétation restent partiellement masqués.

1. L'inspection détecte que l'enveloppe projetée de la terrasse occupe **15,3 %** de la zone bâtie évaluée, contre **24,5 %** sur P3 (caméra médiane). Le contrôle volontairement raccourci tombe à **6,1 %** et est signalé, sans connaître aucune cote.
2. Le meilleur essai conserve le plancher, rétablit le retour latéral de la lisse, densifie les montants à titre symbolique et augmente la hauteur du garde-corps. Le recouvrement médian de l'enveloppe sur trois positions passe de **0,678 à 0,809** ; sa part projetée atteint **19,0 %**, encore trop faible sur le cadrage médian. Les autres scores comparables ne se dégradent pas au-delà de la tolérance ; la silhouette générale, les positions des fenêtres et la géométrie des murs/toit ne changent pas. Les échecs (platelage plus haut, lisse plus basse, retraits et déports, petite terrasse témoin) restent dans le rapport.
3. P5, hors ajustement de la terrasse, montre les deux rives maçonnées du départ de l'escalier. La variante ajoute deux parapets schématiques effectivement visibles dans les rendus latéral et arrière. Elle ne modifie ni le haut de l'escalier ni la géométrie de la terrasse. **Anomalies non résolues :** direction de la volée décalée d'environ 39° dans le cadrage approximatif de P3, recouvrement faible de la toiture, mur arrière incomplet, profondeur, niveaux et détails des marches inconnus. La projection de P5 n'est pas suffisamment établie pour une validation indépendante de la géométrie. Le contrôle automatique retourne `insufficient`. Aucun essai n'est promu.

Le prototype distingue la silhouette, les proportions, l'enveloppe de terrasse, l'interface mur–toiture, les ouvertures correspondantes et le sens des volées. La zone évaluée est explicite et une comparaison non établie renvoie « inconnue ». Les PNG et OBJ par variante sont régénérables ; les quatre cadrages utilisent une seule scène par variante et partagent les mêmes caméras. Les deux planches versionnées recadrent chaque paire de façon identique ; pas de nouvelles photos d'origine dans Git.

## 3. Échelle et transfert

La fusion refuse de compter comme deux règles indépendantes les estimations d'une même famille, d'un même objet, d'une même source, d'une même chaîne ou d'hypothèses communes. Des intervalles incompatibles ne sont pas moyennés. Les tests exercent l'accord et le conflit de familles différentes.

Sur la maison réelle, seule la chaîne **ouvertures + proportions P1** fournit toujours une estimation conditionnelle. La largeur reste **7,67 m [6,57–8,32]** ; les pistes poteau, bordure, gouttière et platelage restent à qualifier. Une fois le rapport à l'aveugle figé et son SHA-256 enregistré, la commande séparée révèle **9,30 m**, hors de l'intervalle, soit **1,63 m d'écart**. Les autres dimensions ne sont pas évaluées par cette cote.

L'essai de transfert utilise neuf vignettes prises individuellement dans trois aperçus officiels [ETH3D](https://www.eth3d.net/datasets) (facade, courtyard, terrace), sans modifier les seuils. Il donne 41 paires verticales et 87 paires de structure candidates, mais aucune répétition qualifiée de fût ou de garde-corps. Les lignes seules sont trop peu spécifiques. Ce contrôle à faible résolution ne permet ni d'estimer la sensibilité, ni de dire que le logiciel a reconstruit ces bâtiments en 3D. Aucune vignette tierce n'a été ajoutée au dépôt.

## Reproduire et continuer

Avec Python 3.12, les dépendances du projet, OpenCV et Pillow :

```sh
PYTHONPATH=backend python -m scripts.benchmark_recursive_house build --output /tmp/boldungo-recursive
PYTHONPATH=backend python -m scripts.benchmark_recursive_house score --frozen /tmp/boldungo-recursive/blind-recursive.json --output /tmp/boldungo-post-hoc.json
python -m pytest -q tests/scene/test_benchmark_recursive_house.py tests/scene/test_investigate_street_photo.py tests/scene/test_recursive_photo_inquiry.py tests/test_photo_render_comparison.py
```

**Prochaine expérience mesurable :** geler complètement P5, établir la géométrie du mur latéral et de la descente en utilisant P2–P4, puis projeter en P5 trois points non utilisés (retour de lisse, pied de support, sommet du parapet). Avant toute estimation de largeur à partir de la rue, résoudre le coin et le chemin métrique vers le mur. Utiliser ensuite plusieurs vues pleine résolution d'un autre bâtiment, conserver au moins une vue hors ajustement et utiliser les références métriques seulement à l'évaluation.
