# Reconstruction architecturale non LEGO : comparaison à cinq vues

Cette expérience rend la **scène candidate préexistante** `materialized-scene-v0.2.json`
avec le visualiseur ArchitecturalScene v0.2. Elle ne relance pas une IA à partir
des images et ne produit pas une géométrie certifiée. Changez de photo pour
choisir une autre caméra indicative, ou faites tourner la scène pour
examiner ses raccordements. Il n'y a pas de superposition pixel à pixel :
aucune des cinq poses optiques n'est calibrée.

## Ouvrir

Au niveau du dépôt :

```sh
python -m http.server 8000 --directory frontend
```

Ouvrir `http://localhost:8000/architecture-photo-comparison.html`.
Le navigateur doit permettre WebGL et accéder à Three.js 0.185.0 (le visualiseur
existant l'importe via jsDelivr). Choisir une des cinq photos, puis lire
les mesures, les notes et les omissions sous les images. Pour comparer une
autre maison, servir un manifeste de même forme et le sélectionner avec le
paramètre `?manifest=...`. Les photos et la scène sont chargées depuis la même
origine et vérifiées avant affichage. Les orientations sont des **indices**
explicitement appariés aux photos, pas des déductions de leur numéro.

## Résultat expérimental

Les cinq fichiers originaux ont des SHA-256 qui correspondent exactement aux
alias du jeu `scene-v2-test` (avant, droite, deux vues gauche, arrière). Dans
Chromium 158 avec rendu logiciel, les cinq caméras ont produit cinq images
distinctes, à partir de la **même empreinte de scène source** et de la
**même empreinte calculée sur les triangles et transformations du maillage**.
Chaque rendu contenait 19 maillages architecturaux et 210 triangles.
Égalité des empreintes signifie identité de la géométrie rendue, pas
fidélité à la maison. Les deux substitutions d’octets (image et scène) ont
été rejetées. Mise en page à deux colonnes sur ordinateur, superposée à
390 px. Coordonnées de caméra et empreintes des captures :
[`architecture-photo-comparison-report.json`](../frontend/benchmarks/real-house-5/architecture-photo-comparison-report.json).
Les empreintes PNG ne sont pas un oracle inter-navigateurs (pilote, résolution
et antialiasing peuvent les faire varier).

| Nature de l'information | Résultat et limite |
| --- | --- |
| Observations visibles | Les vues montrent les ouvertures principales, une rue en pente et le complexe latéral escalier/palier/terrasse. La photo n'établit pas à elle seule une connexion structurale ni une dimension. |
| Mesure externe | 9,30 m de façade, référence du manifeste `scene-v2-test`, distincte du dossier photos seul. |
| Mesure sur le modèle | Largeur du volume principal dans le JSON : 7,20 m. Écart absolu mesuré au référentiel séparé : **2,10 m (22,6 %)**. Le visualiseur n'a pas redimensionné le modèle. |
| Hypothèses du candidat | Les cotes du volume et la pente de toit de 17° sont inférées, non mesurées. Les volées d'escalier sont des bandes orientées dans ce visualiseur, pas des marches réellement modélisées. |
| Inconnues et limites | Le terrain latéral est qualitativement en pente ; ses altitudes restent inconnues, matérialisées seulement par un repère. Une cheminée, une zone de visibilité et trois relations restent dans le JSON, mais ne sont pas dessinées. Les profils de garde-corps, la structure détaillée des paliers et la coupe de l'escalier ne sont pas validés. |
| Comparaison quantitative restant à faire | Calibrer les caméras ou poser des correspondances photo–modèle contrôlées. Seulement alors, mesurer des résidus (silhouette ou points 2D) avec les zones occluses exclues. |

## Reproduire les captures WebGL

Installer les dépendances de test `pip install -e '.[dev]'`, puis disposer de
Chromium (`playwright install chromium` ou variable `BOLDUNGO_CHROMIUM`).
Le test peut servir Three.js localement, sans dépendre du CDN durant le test :

```sh
THREE_TMP="$(mktemp -d)"
(cd "$THREE_TMP" && npm pack three@0.185.0 && tar -xzf three-0.185.0.tgz)
BOLDUNGO_THREE_JS_DIR="$THREE_TMP/package" \
BOLDUNGO_COMPARISON_ARTIFACTS=/tmp/boldungo-comparaison \
pytest -q tests/frontend/test_architecture_photo_comparison.py
```

Le test écrit les cinq captures de maillage `view-*.png`, les cinq
comparaisons photo/rendu `comparison-*.png` et le rapport `report.json`.
Sans Three.js local, seul le test WebGL est ignoré ; les empreintes des
fichiers du dépôt et leurs appariements restent testés.
