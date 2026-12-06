# Maison entière sans cote propriétaire

Départ : `da2be91`. Ce cycle construit un volume simple d'après les cinq photos et des références dimensionnelles générales. Il ne lit ni l'ancienne scène de la maison, ni les fichiers d'estimations déjà calculés, ni le manifeste avec la largeur communiquée pendant la phase à l'aveugle. Il réutilise des repères 2D et des identifications revus par une personne : **sans cote propriétaire ne signifie pas sans annotation**. Aucun fichier de scène de référence n'est modifié.

- [Avant / après / assisté, même cadrage](experiments/photo-investigation/maison-sans-cotes-et-assistee.webp)
- [Calcul réalisé sans cotes et contrôles](experiments/photo-investigation/blind.json)
- [Vérification après gel du résultat et essai assisté](experiments/photo-investigation/assisted.json)

## Quatre cycles d'inspection

1. **Enveloppe à partir des ouvertures.** Rectification du mur avant, cotes typiques des fenêtres et porte-fenêtre, estimation avec familles corrélées. Reproduit les résultats antérieurs : largeur **6,62 m**, hauteur au mur **6,52 m** (intervalle **5,68–6,87 m**). La portée dépend du type de fenêtre. Avec tous les nombres de vantaux inconnus, l'intervalle de largeur sur les seuls indices d'ouverture s'élargit à **4,55–7,70 m**. Le rapport inclut aussi le retrait d'une famille d'indices à la fois. Les plages sont conditionnelles, pas des probabilités.
2. **Contradiction de la silhouette.** Le rapport largeur / hauteur initial (1,02) est inférieur au rapport central tiré de la perspective (1,175). Sept hypothèses de focale centrée et des coins perturbés dans ±5 pixels donnent **1,156–1,211**. La largeur reconstruite d'après ce rapport et la hauteur inférée vaut **7,67 m [6,57–8,32]**. Le rapport révisé colle au critère qui l'a choisi, pas à une validation sur d'autres photos. Le pignon reste un profil peu saillant, non une mesure de pente ; les deux bords donnent des résultats différents. Les photos donnent 8/11/15/13/16 contours automatiques candidats, pas autant de fenêtres confirmées. La grille répétée de P1 sert de recoupement de position, pas de qualification automatique des vantaux.
3. **Objets manquants de la masse.** Ajout des ouvertures repérées, du platelage, du palier avec vide conservé et de deux volées en L simplifiées en surfaces de parcours. La photo latérale P3 sert à une hypothèse très faible sur la profondeur : **6,81 m [2,42–11,72]**, selon le bord de façade identifié, une vue presque frontale supposée et une fenêtre de type incertain. Le prototype retient le milieu catalogue comme valeur d'affichage, pas comme cote déterminée. La pente de la rue et le niveau du terrain ne sont pas reconstruits arbitrairement.
4. **Inspection de ce que l'on voit réellement.** P3 montre le garde-corps et des pièces obliques sous la terrasse ; ils manquaient dans le premier rendu complet. Une seconde passe ajoute lisse et contreventements symboliques autour du poteau clairement visible, puis vérifie la présence de ces classes dans les pixels du nouveau rendu. Cela ne valide ni le nombre réel d'éléments, ni leur hauteur, section ou fixation. Toutes les caméras restent les mêmes entre variantes et les empreintes des rendus identifient la géométrie utilisée.

## Rue, matériaux et indices hors bâtiment

- Le suivi couleur et les segments de deux vues retrouvent une bande franche en façade et un indice plus faible sur le mur droit. Le coin commun n'est pas résolu : la piste d'un même niveau de peinture reste ouverte.
- La bordure monte vers la droite en **coordonnées d'image** dans les deux photos (environ −29° et −20°). Des segments la corroborent partiellement, mais ces valeurs ne sont pas la pente réelle. La liaison métrique du trottoir au palier/à la terrasse n'est pas établie.
- Le poteau en P2 fournit environ **940 px** de longueur apparente. Cette seule longueur ne convertit rien en mètres. Même pour un support en béton identifié, le [guide Enedis](https://www.enedis.fr/media/4053/download#page=27) distingue hauteur nominale, partie enterrée et hauteur hors sol. Sans identification sûre, pied, hauteur utile et différence de profondeur par rapport au mur, le calcul s'abstient.
- Une bordure peut être abaissée ou présenter différents profils ([Cerema](https://app-nc.cerema.fr/accessibilite_standard_cnig_profils_usagers/)). La gouttière aide à suivre l'égout mais ce n'est pas une règle métrique. Pour le zinc, une [plage de pose VMZINC](https://www.vmzinc.com/fr-fr/support-et-service/principes-de-base/criteres-de-pente) est un contrôle de plausibilité sous hypothèse d'un système identifié, pas une façon de déduire la pente. Les catalogues [WIBAIE](https://www.wibaie.fr/nos-conseils/dimensions-standard-des-baies-et-fenetres) et [Préfal](https://www.prefal.fr/quelle-est-la-dimension-dune-fenetre-standard/) signalent des formats courants ainsi que du sur-mesure, pas une mesure de la menuiserie photographiée.
- Le moteur reçoit des indices et produit les conditions manquantes et des recherches techniques anonymes par famille. Les références du cycle ont été vérifiées et enregistrées ; il n'y a pas de recherche Internet autonome intégrée, aucun envoi d'image ou d'adresse. Les bâtiments voisins ne servent pas à imposer une échelle au bâtiment cible.

## Vérification séparée

La largeur de référence **9,30 m** n'est lue que dans la commande `score`, après création de `blind.json`. L'essai à l'aveugle passe d'un écart absolu **2,68 m → 1,63 m** (28,8 % → 17,6 % de 9,30 m) sur **une seule dimension** ; la cote reste **hors de l'intervalle** proposé. Pas d'affirmation de précision générale, et le rapprochement sur ce cas ne suffit pas à valider la méthode. La version assistée force la largeur à 9,30 m sans changer la hauteur ou la profondeur ; elle n'est pas indépendante sur la largeur et ne valide pas les dimensions restantes.

```sh
python -m scripts.benchmark_blind_house build --output /tmp/boldungo-blind
python -m scripts.benchmark_blind_house score --blind /tmp/boldungo-blind/blind.json --output /tmp/boldungo-assisted
python -m pytest -q tests/scene/test_photo_investigation.py tests/scene/test_investigate_street_photo.py
```

Le test relance le calcul dans un dossier ne contenant que les cinq photos et quatre fichiers 2D, sans scène source ou fichier de mesures. Les multiples vues de chaque maquette et les OBJ sont reproduits par le script. Les planches du dépôt n'ajoutent pas de photographies.

**Prochaine expérience** : disposer de deux rectangles verticaux associés à la même façade de côté et isoler la zone d'appartenance de la maison sur P3/P4. Tester la même méthode sur quelques autres bâtiments avec évaluations cachées, et réserver une vue entière à la validation. Tester un lien niveau du trottoir → soubassement sur P1/P2 avant d'ajouter un terrain en pente. Laisser le poteau hors calcul tant qu'un repère physique et sa profondeur ne sont pas établis.
