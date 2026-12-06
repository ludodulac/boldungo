# BOLDÜNGO : reconstruction hybride par groupes de photographies

Base `398828c`, branche expérimentale `feat/photo-reconstruction-validation`. Ni cote du propriétaire en entrée, ni envoi des photos vers un service d'inférence, ni modification de la scène canonique ou du profil LEGO. Seuls des résultats agrégés et des rendus de polygones de couleur neutre sont conservés dans Git. Les tableaux de profondeur, poses, photos, superpositions, labels et correspondances individuelles restent hors du dépôt.

[Comparatif maison entière, quatre angles](experiments/hybrid-massing/hybrid-massing.webp) · [Surfaces d'origine par groupe](experiments/hybrid-groups/local-planes.webp) · [Assemblage local testé](experiments/hybrid-groups/assembled-tested.webp) · [Comparatif de deux bâtiments publics](experiments/hybrid-public/public-hybrid-comparatif.webp)

## Cycle 1 : isoler les facteurs

Douze configurations VGGT sur CPU : le noyau `{P4/P5,P3/P4/P5} × {252,504} × {plein,recadrage classique}`, deux variantes sémantiques ciblées à 252, puis P3/P4 et P3/P5 isolées à 252. Les correspondances de contrôle sont fixées avant comparaison : 22 SIFT indépendantes de VGGT sur P4/P5, plus des correspondances MASt3R de cellules réservées sur les trois paires. C'est un contrôle par autre méthode sur les mêmes images, pas de nouvelles prises de vue. Les erreurs sont exprimées en pourcentage du grand côté de la photo d'origine, y compris en cas de recadrage. Les statistiques comparatives utilisent les mêmes points, et une perte du champ est comptabilisée séparément.

- **Résolution, à groupe et cadrage fixés** : P4/P5 passe de **8,10 % à 0,52 %** dans le sens P4→P5 et de **10,74 % à 0,73 %** en sens inverse, sur les mêmes 22 contrôles natifs. Pour P3/P4/P5 en plein cadre, P3→P4 passe de **19,54 % à 2,29 %** sur 165 correspondances réservées MASt3R. P3→P5 passe de **14,72 % à 1,59 %** (105 correspondances).
- **Composition, à 504 et cadrage constant** : pour le détail commun P4/P5, la paire entière garde une meilleure précision que le trio (**0,52 % contre 0,75 %** P4→P5). Le trio apporte en échange la vue P3. À 252, isoler P3/P5 ne change pas cette paire en bon point de départ (19,86 % en avant et 9,27 % en inverse).
- **Recadrage** : les cadrages automatiques aident certaines comparaisons à 252, mais à 504 le recadrage classique de la paire dégrade le contrôle natif dans les deux sens (**0,52 % → 0,59 %** et **0,73 % → 0,83 %**). Sur le trio à 504, certains liens s'améliorent, d'autres baissent. Le recadrage sémantique le plus serré enlève 25 des 307 repères MASt3R P4/P5. Aucune recette de recadrage automatique n'est imposée partout.

[Mesures par direction et contrôles communs](experiments/hybrid-groups/photo-group-factorial.json) · [Propositions classiques](experiments/hybrid-groups/classical-crops.json) · [Propositions sémantiques](experiments/hybrid-groups/semantic-crops.json)

## Cycle 2 : d'un nuage à des surfaces et raccords

Les propositions [maison / sol / environnement](experiments/hybrid-subject/README.md) sont calculées localement. Le ciel ne devient pas de la géométrie ; le sol et les alentours sont gardés dans une banque séparée. En contrôle indépendant après interprétation, le masque sémantique améliore la part de sujet située dans les zones larges attendues sur les cinq photos, mais P3 contient encore la maison voisine. Ce n'est pas une segmentation d'instance certifiée. La version sémantique propose sur P4 et P5 un cadre de **83,8 % / 75,6 %** de l'image, gardant une partie du sol (**45,4 % / 39,5 %** de la classe sol estimée).

Les points de profondeur qui se retrouvent dans une autre vue à tolérance relative définie alimentent des polygones bornés, ajustés sur des cellules distinctes des contrôles. Les sujets et le contexte restent séparés. Le groupe P4/P5 à 504 donne **trois candidats de pans verticaux et un candidat de terrain** avec points de réserve dans les deux vues, plus un pan incliné de rôle indéterminé. Un candidat de pan n'est pas une façade étiquetée ; aucune mesure de marche, preuve de garde-corps, d'ouverture ou d'appui, ou altitude commune n'est déduite d'un contour convexe. L'orientation verticale vient d'un repère caméra approximatif, pas d'un niveau d'arpentage.

À **504 et plein cadre**, la paire P4/P5 et le trio P3/P4/P5 s'alignent **localement** par similitude (rotation, translation, échelle commune). Calage sur P4 contrôlé exclusivement sur P5 : **2,82 %** d'erreur médiane, et **1,67 %** au contrôle inverse, en fraction de l'étendue locale. Ce ne sont pas des vues inconnues des deux modèles. Les deux autres couples de configurations étudiés échouent aux seuils de raccord. L'essai de ne transférer qu'un pan de mur vers P3, avec la seconde photo d'ancrage et des cellules réservées comme contrôle, manque de liens spatialement étalés ; il ne valide pas davantage un assemblage complet.

**L'assemblage est construit puis contesté.** Trois supports similaires du couple sont regroupés sans remplir l'espace ; un mur parallèle se recouvre presque complètement avec le mur proposé par le trio mais est décalé, il reste en variante séparée. Un sixième pan borné est ajouté à titre d'essai. Il n'augmente pas la couverture des rayons MASt3R testés et dégrade au pire de **0,13 point de pourcentage** l'erreur médiane directionnelle sur les rayons communs. Il n'est donc pas retenu comme meilleure géométrie, même si les deux repères s'alignent. Ce résultat sépare le raccord des repères de la qualité des éléments que l'on propose de raccorder.

[Rapport de surfaces, contrôles et hypothèses non retenues](experiments/hybrid-groups/surfaces-aggregate.json)

## Cycle 3 : améliorer la maison entière sans prétendre au calage complet

La [variante de grand volume](experiments/hybrid-massing/README.md) reprend une hypothèse indépendante de façade P1 : réduire la hauteur du haut du bâtiment, **pas** rétrécir le platelage ou modifier le palier pour gagner un score. L'intersection de silhouette sur P1 passe de **88,2 % à 93,5 %**. C'est la vue qui guide cette variante. Parmi trois projections approximatives fixées de P3, deux sont inchangées et la troisième progresse de 0,12 point. L'annexe a le même fingerprint géométrique et l'essai nominal d'accès reste à 0/25 rayons bloqués. Les grands volumes ne sont pas validés en mètres et les photos P1/P2 ne sont toujours pas reliées de façon sûre au repère du jardin. Le relief de rue est une représentation schématique distincte avec une limite de terrain inconnue. Pas de nouveau nombre de marches, de support ou de profondeur de terrasse inventés pour combler les manques. Vue LEGO inchangée.

## Transfert à d'autres bâtiments

Deux bâtiments publics traités avec des groupes de vues cohérents, dans un repère commun calibré ou fourni. Contrôles sur des points stéréo issus de deux autres photos : à **Sceaux**, 372 contrôles, **71 % de triangles en moins** que le maillage libre ; à **Herz-Jesu-P8**, 69 contrôles, **77 % de triangles en moins**. Les surfaces bornées sont plus proches des contrôles que la boîte, mais leur erreur médiane est supérieure à celle du maillage stéréo libre. Ces résultats justifient un mode architectural compact, pas un remplacement automatique du maillage ni une fermeture à 360°. [Protocole, mesures et sources](experiments/hybrid-public/README.md).

## Rejouer et poursuivre

Les scripts `freeze_hybrid_reference`, `benchmark_hybrid_groups`, `benchmark_hybrid_architecture`, `benchmark_hybrid_massing` et `benchmark_hybrid_external` acceptent `--help`. Les checkpoints officiels et leurs révisions restent épinglés dans les scripts existants VGGT/MASt3R ; SegFormer fonctionne à partir de poids locaux vérifiables. Utiliser un dossier temporaire **hors de Git** pour les coordonnées, le cache et les superpositions ; ne jamais y pointer un dépôt distant.

Exemple de reprise, après avoir préparé localement les poids et checkouts épinglés :

```sh
export PYTHONPATH=backend:.
PHOTOS=frontend/benchmarks/real-house-5
RUN=/tmp/boldungo-hybrid-run
mkdir -p "$RUN/labels"
python -m scripts.freeze_hybrid_reference --upstream "$MAST_REPO" --checkpoint "$MAST_CKPT" --photos "$PHOTOS" --scratch "$RUN"
python -m scripts.benchmark_hybrid_groups --photos "$PHOTOS" --upstream "$VGGT_REPO" --weights "$VGGT_CKPT" --mode full --out "$RUN"
python -m scripts.benchmark_hybrid_groups --photos "$PHOTOS" --upstream "$VGGT_REPO" --weights "$VGGT_CKPT" --mode automatic --out "$RUN"
python -m scripts.benchmark_hybrid_groups --photos "$PHOTOS" --upstream "$VGGT_REPO" --weights "$VGGT_CKPT" --mode full --edge 252 --group 34 --group 35 --out "$RUN"
python -m scripts.benchmark_hybrid_groups --photos "$PHOTOS" --mode score --mast-local-npz "$RUN/sealed-mast.npz" --out "$RUN"
```

La modalité sémantique reprend les labels produits par `load_local_ade20k(Path(...))` de `brickhouse.vision.hybrid_subject` sur les images de `native_image`, enregistrés hors Git sous `house-p1-labels.npy` à `house-p5-labels.npy`. Lancer ensuite la même matrice avec `--mode semantic --edge 252 --labels "$RUN/labels"`, puis recalculer `--mode score`. Pour les surfaces, donner les options `--run` pour `p45-504-full`, `p345-504-full`, `p345-504-automatic`, plus `--labels` et les mêmes `--mast-local-npz`.

Prochaine expérience : tester séparément des lots de correspondances attribués à un même mur ou au nez du platelage, améliorer la séparation de la maison voisine en P3 et chercher un raccord P1/P2 par des jonctions de pignon et d'angle, sans modifier ce qui fonctionne côté jardin. Utiliser une vue entière réservée dès qu'un groupe cohérent suffisamment grand le permet.

Suite élargie : **2 027 tests réussis**, avec les deux contrôles historiques mobiles exclus comme au cycle précédent. **25 tests ciblés** ont été rejoués après les derniers garde-fous sur les sorties, l'assemblage et la persistance des bras de l'expérience.
