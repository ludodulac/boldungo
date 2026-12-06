# Repères architecturaux et corrections sur la maison réelle

Point de départ : `85da22c`. Branche d'expérience uniquement. Le benchmark et
les cinq fichiers originaux restent inchangés. Aucune photo ni donnée réelle
supplémentaire ajoutée au dépôt.

## Ce que le logiciel essaie de reconnaître

`brickhouse.vision.structural_landmarks` sépare l'objet, son rôle, sa partie
visible (angle, pied, tête, jonction…), son volume/plan hôte et ses relations.
Il couvre murs, fenêtres, toiture, terrasses, escaliers, parapets et supports
dans le contrat des propositions. Exemple : un bord de parapet est une
protection, distincte de la volée qu'il borde et du palier auquel il arrive.
Deux images ne sont rapprochées que si deux **ancrages distincts** et
l'hypothèse d'hôte concordent, que leurs plans déclarés ne s'opposent pas et
que la meilleure association est unique dans les deux sens. Les objets
répétés ou les fonctions incompatibles restent non résolus. Ce n'est pas
une mesure de position. Les propositions ne sont pas injectées dans le pont
existant `scene/photo_landmarks.py`, qui exige une identité explicitement
établie. Le balayage sémantique général par modèle visuel est opt-in et a été
testé avec un fournisseur simulé. **Aucune photo n'a été envoyée à un service.**

Le détecteur exécuté localement sur les cinq images crée automatiquement
des propositions d'ouvertures sombres persistantes et borne leur géométrie.
Il en produit 8, 11, 15, 13 et 16 ; ce sont des candidats, pas des décomptes de
fenêtres. Sur la vue avant, une grille de deux rangées/deux colonnes cohérente
est retrouvée, sans boîte de fenêtre donnée en entrée. La rectification
approximative du mur **préexistante** est fournie, ainsi que l'identité des
quatre fenêtres du modèle. La détection automatique des autres familles sur
les originaux et la calibration de plusieurs images restent non validées.

## Cycles de construction, rejet et réinspection

1. **Candidat global : refusé.** La translation/variation d'échelle du groupe
   améliore la moyenne, mais fait passer le résidu du repère inférieur droit
   de 0,78 % à 1,19 % de la largeur rectifiée lorsqu'il est tenu à part.
2. **Candidat par colonne : gauche retenue, droite conservée.** Chaque fenêtre
   sert tour à tour à juger une correction apprise sur l'autre fenêtre de
   sa colonne. On déplace horizontalement les deux fenêtres de gauche du
   candidat, de 0,192 m dans le repère du modèle, sans changer dimensions,
   hauteurs, façade ou autres ouvertures. Cette distance n'est pas une cote
   terrain. RMS horizontal, sur les quatre repères avec fenêtres tenues à
   part : **2,20 % → 1,33 %** de la largeur rectifiée. Contrôle séparé avec
   les anciennes annotations de cadres, jamais utilisées pour ajuster ces
   déplacements : **2,66 % → 1,14 %**. Ce dernier contrôle partage la photo
   et le quadrilatère : aucune de ces mesures n'est une validation 3D
   indépendante par nouvelle vue. Le fichier candidat est généré à part ;
   contrôle des ouvertures dans le mur et absence de chevauchement.
3. **Réinspection côté escalier.** Les deux bandes de montée étaient déjà
   présentes mais sans représentation des bords protégés. En aperçu
   expérimental, les quatre côtés explicitement décrits comme `solid_parapet`
   apparaissent sous forme de surfaces translucides. La hauteur d'affichage
   de 0,75 m et l'épaisseur nulle sont des conventions visuelles, pas des
   mesures ou une correction du raccord. La source de la scène est exactement
   la même avant et après cet aperçu. Les deux comparaisons WebGL contrôlent
   que les positions et cibles des caméras sont identiques avant/après.

### Anomalies à garder ouvertes

- La cote de façade 9,30 m et la largeur du candidat 7,20 m restent en conflit ;
  la correction des fenêtres ne réduit pas cet écart métrique. Aucun
  redimensionnement global.
- Les volées n'ont pas encore un profil de marches ni un raccord au coude
  validés par les photos. Le rendu indique les parapets, pas leur géométrie
  mesurable. Les supports de la terrasse ne sont pas ajoutés faute de
  nombre et implantations établis.
- Le validateur de la scène source signale le fragment de terrasse bois
  déconnecté du bâtiment et de l'escalier. Le candidat conserve précisément
  la même anomalie, rapportée dans le JSON. Il ne faut pas le promouvoir
  comme une scène valide.
- Les jonctions parapet–palier et rive–poteau, visibles dans les vues
  obliques, sont prioritaires. Il faudra des points au sol et en hauteur sur
  plusieurs plans avant un vrai recalage ; un simple bord ou un motif répété
  ne suffit pas à verrouiller une pose.

## Reproduire

Dans un environnement avec les dépendances Python de test et
`opencv-python-headless` (essai avec OpenCV 5.1.0) :

```sh
python -m scripts.benchmark_real_landmarks --output /tmp/boldungo-reperes
BOLDUNGO_CHROMIUM=/chemin/chromium \
BOLDUNGO_THREE_JS_DIR=/chemin/three-0.185.0/package \
BOLDUNGO_LANDMARK_ARTIFACTS=/tmp/boldungo-comparatifs \
python -m pytest -q tests/test_structural_landmarks.py tests/frontend/test_structural_landmark_preview.py
```

Le test navigateur écrit les quatre captures et les empreintes des rendus.
Le candidat modifie une copie, pas le Survey ni la scène de référence.
