# Enquête visuelle autonome : du doute à un autre rendu

Expérience de R&D, hors production. Le dossier Survey, les modèles de
référence et les mesures de la maison restent inchangés.

## Recherche sémantique sur plusieurs photos

`brickhouse.vision.functional_photo_review.pursue_functions` commence avec
toutes les images, sans dossier d'annotations. Le moteur fonctionnel existant
classe les hypothèses, puis sélectionne une question en suspens. Il revient aux
images concernées, en commençant par celles dont il a tiré le moins d'indices.
Une réponse doit proposer une observation localisée, avec l'indice du catalogue,
le numéro de photo d'origine et une zone. Un doublon n'ajoute pas de vote.
Une réponse hors périmètre est rejetée. Si une question reste sans réponse,
le moteur peut en essayer une autre dans sa limite de requêtes. Les indices
contradictoires sont conservés. Une photo invisible ou un détail supposé ne
vaut pas une observation.

Les réponses restent de source `model_proposed`. Ni une zone fournie par le
modèle ni sa propre affirmation de correspondance ne valide la géométrie.
Le simulateur du fournisseur vérifie entre autres le parcours « indéterminé
→ recherche sur une autre photo → escalier provisoire », le rejet d'un indice
hors champ et le renouvellement des questions. La performance d'un fournisseur
sur les originaux n'a pas été mesurée : aucune photo ne lui a été envoyée.

Exécution facultative après autorisation d'envoyer les images au fournisseur :
```sh
python -m brickhouse.vision.functional_photo_review \
  photo1.jpg photo2.jpg photo3.jpg photo4.jpg photo5.jpg \
  --model "$VISION_MODEL" --allow-provider-upload --output /tmp/dossier.json
```

## Expérience 3D locale, sans annotation d'objet

Deux hypothèses ont les mêmes largeur, emprise, départ et arrivée : une
rampe continue et une volée droite à marches. Le scénario de référence est
généré séparément, avec des volumes empilés, un léger bruit RGB et une
couleur d'escalier différente. Le moteur lit la silhouette dans les pixels :
il ne reçoit pas de masque ni de repère de l'escalier. Il exige des poses
orthographiques étalonnées, un fond connu et une scène V2 hypothétique avec
les dimensions déjà cohérentes. Il garde les mêmes caméras pour les variantes.

Il mesure les différences seulement là où les deux profils rivalisent.
Les zones communes servent de garde d'alignement. Deux vues doivent être
informatives et concordantes, sans vote opposé. Une vue réservée, qui n'entre
pas dans ce vote, peut refuser la substitution. Le moteur réinspecte les
cinq rendus de chaque variante et conserve les alertes et omissions du modèle.

| Vue | Avant (rampe) | Après (marches) | Décision |
| --- | ---: | ---: | --- |
| 1 | — | — | Profil non discriminant |
| 2 | 204 | 0 | Indice en faveur des marches |
| 3 | 107 | 0 | Indice en faveur des marches |
| 4 | — | — | Profil non discriminant |
| 5, réservée | 207 | 0 | Confirme les marches |

L'unité est le nombre de pixels de silhouette différents **dans la zone
discriminante**. Total 518 → 0 sur ce scénario, pas une mesure de fidélité
photographique générale. Le maillage de l'accès a réellement changé ; le
reste de la scène est identique. Pour une référence faite d'une vraie pente
synthétique, le même test conserve la rampe. Il s'abstient si la vue réservée
contredit les autres, si la pose est mal alignée ou si la volée est
géométriquement incohérente. Le volume est une enveloppe : ni appuis et
garde-corps ni matériau ne sont déduits.

```sh
python -m scripts.benchmark_stair_profile --output /tmp/boldungo-profils
python -m brickhouse.stair_profile_probe scene.json identifiant-access capture.json \
  --output /tmp/boldungo-variantes
```

Le second outil exporte les deux variantes OBJ en mètres et les images
correspondantes. Son manifeste JSON contient 3 à 8 entrées avec
`image` (chemin relatif au manifeste), `eye`, `target`, `span`,
`backdrop_rgb`, éventuellement `up`, et exactement une vue `holdout: true`.
La décision provisoire figure dans `report.json`. Le chargement de fichiers
dans cet outil et l'audit suivant utilisent le paquet facultatif
`opencv-python-headless`.

## Cinq originaux : mesure de recouvrement, pas de correction fictive

Le premier audit ne demande ni annotations ni mesures. Il cherche des points
SIFT dans toutes les paires et retient les correspondances réciproques. Une
géométrie épipolaire robuste est comparée à une homographie : un simple plan
n'est pas utilisé comme preuve 3D. Des points sur le décor restent possibles.
Il ne s'agit pas encore d'une estimation de champ, de pose ou d'échelle.

```sh
python -m pip install opencv-python-headless==5.1.0.95
python -m scripts.audit_photo_overlap frontend/benchmarks/real-house-5/0{1,2,3,4,5}-original.jpg
```

Résultat local sur les photos déjà dans le benchmark : **1 paire candidate sur
10**, vues **4 et 5** (31 correspondances réciproques, 25 compatibles avec la
géométrie épipolaire, dont 12 aussi expliquées par le modèle planaire), et
**aucune piste cohérente sur trois vues** avec ces critères. Ce test
ne prouve pas qu'il n'y a pas de recouvrement. Les grands changements de
point de vue, les zones masquées et les motifs répétés peuvent le faire
échouer. Il ne valide ni une calibration, ni une correction de l'escalier
de la maison, encore moins la cote de façade. Aucun fichier photo n'a été ajouté.

Prochain essai : matcher robuste aux changements d'angle, contrôle des points
sur le bâtiment plutôt que sur le décor, repères sur plusieurs plans et
validation de poses sur des correspondances tenues à part. La correction
visuelle de la maison ne sera admise que si une mesure indépendante s'améliore.
