# Des cinq vues à une maison entière

Point de départ : `bc16fdc`. Branche `feat/photo-reconstruction-validation`.
Aucune correction propriétaire utilisée pour concevoir les nouvelles hypothèses
descendantes. L'hybride privé conserve délibérément les ouvrages déjà validés.
Aucune nouvelle photo privée, annotation privée ou cote n'est livrée dans Git.

## Comment ça marche

1. **Lecture directe de cinq vues.** Le lecteur multimodal repère d'abord le
   bâtiment principal, dessine ses orientations, décrit les hauteurs relatives,
   distingue les ouvrages annexes et les voisins, puis énumère deux assemblages
   plausibles. Il note explicitement les parties hors champ. Les identifiants
   sémantiques disent pourquoi deux baies ou rives pourraient être les mêmes ;
   ils ne donnent pas une matrice de caméra.
2. **Générateur générique.** `brickhouse.vision.building_mass` produit murs,
   toiture, vrais trous pour les ouvertures étayées et ouvrages sélectionnés.
   L'arrière hypothétique a sa propre étiquette. Les niveaux signalent des
   alignements, ils n'inventent pas l'intérieur. Les modules hors corroboration
   restent à part. Le score de cohérence n'est pas une probabilité. Chaque groupe
   de vues corrélées ne compte qu'une fois par propriété.
3. **Vérification locale.** On redresse le quadrilatère d'un mur documenté. On
   n'utilise un fragment détecté que s'il est plan, localement compatible et
   associé sans ambiguïté à un repère. On ne copie pas sa profondeur d'un
   référentiel 3D inconnu. Le générateur peut encore fonctionner si tout
   recalage multivue est rejeté.
4. **Inspection et variantes.** Première lecture des rendus, puis corrections
   visuelles (débord double du Haus am Horn, corniche du front Betsy, claustra
   ajouré du Thorpe). Un second passage teste des positions de baies. Si une
   moyenne s'améliore mais qu'un repère protégé se dégrade de plus de 1 point
   de diagonale, l'essai n'est pas retenu. Ce seuil est une garde expérimentale,
   pas une incertitude calibrée.
5. **Choix et abstention.** Les comparaisons A/B sont générées à partir des
   variantes encore compétitives, avec pièces OBJ et trois points de vue.
   Une réponse peut être exportée localement pour un rejeu volontaire ; cet
   export ne déclenche pas automatiquement de reconstruction. Un désaccord
   d'emprise ne doit pas produire une probabilité inventée.

## Résultats réels

| Maison et protocole | Ascendante historique | Descendante | Hybride |
|---|---|---|---|
| Haus am Horn | 4 référentiels locaux | quatre murs, toit plat et lanternon en retrait | trois baies : 5,35 → 1,41 % de la diagonale du cadre façade |
| Brewster | 5 référentiels locaux | long volume à deux pans, comble schématique | trois baies : 10,82 → 5,74 %, avec bas du mur partiellement masqué |
| Betsy Ross | 5 référentiels locaux | façade de brique, pignon, lucarne et auvent ; deux profondeurs restent possibles | quatre baies : 3,10 → 4,00 %. Deux baies hautes régressent : **ne pas retenir** |
| Thorpe, nouveau pavillon préfabriqué 1950 | cinq vues sans paire multivue validée | porche en retrait et carport ouvert ; les variantes pleines bouchent les vides contrôlés | deux positions latérales testées, en gardant les vides et les supports inchangés |

Les trois maisons précédentes réutilisent exactement les cinq vues de
`../functional-generalization/public_sources.json`. Les contrôles de façade ont
été relevés manuellement et ne vont pas au-delà des positions normalisées. Un
quadrilatère est fourni même dans la vue réservée aux centres ; la vue a servi
à la compréhension globale. Une amélioration n'est donc pas une validation
aveugle de la maison, de sa profondeur, du plan intérieur ni des caméras. Les
repères du Thorpe ont en plus un contrôle d'un photographe différent, sans pose
connue, et dépendent toujours d'une fraction de porche provisoire.

**Maison privée.** Comparaison réelle : fragment du passage P4/P5, deux masses
à pignon construites indépendamment, puis réintégration de l'architecture et
des ouvrages déjà validés. Trois niveaux de baies apparents ne prouvent pas
le plan intérieur. La route et le changement d'enduit sont désormais deux
contraintes indépendantes. L'essai garde demandé le noyau, déplace uniquement
le terrain rue et son raccord d'enduit, et conserve les 163 pièces des ensembles
jardin, escalier, palier et terrasse (375 des 391 signatures de pièces au total).
Écart des deux points de contrôle latéraux de la même photo : 2,00 → 0,89 %
de la hauteur sous toiture en moyenne ; un point se dégrade. Les petites
variations du contour utilisé au redressement remettent les deux pentes en lice.
Deux largeurs concurrentes n'établissent aucune dimension en mètres. Contrôles
dans les maquettes : 12/12 sondes choisies dans l'accès et 9/9 sous le bois,
inchangées. Ce ne sont que des sondes locales ; le fond et la sortie du
passage ne sont pas établis. La question d'emprise réemploie le même moteur,
sans cotes propriétaire ni nouvelle modification des ouvrages corrigés.

Les hypothèses sont des enveloppes 3D éditables avec espaces libres, pas des
relevés. La lecture visuelle et le repérage de façade sont guidés par l'assistant ;
le moteur n'a pas encore appris à produire automatiquement les quatre masses
depuis cinq RGB sans ce relais. Ne pas mélanger le succès de représentation
globale avec une validation automatique de tout le bâtiment.

## Rejouer

Depuis la racine :

```sh
PYTHONPATH=backend python docs/experiments/whole-house/compare.py \
  docs/experiments/whole-house/visual_readings.json \
  /tmp/boldungo-whole-house --fragments /chemin/vers/les/resultats/ascendants
blender -b --python-exit-code 1 \
  --python docs/experiments/whole-house/render_models.py -- /tmp/boldungo-whole-house
PYTHONPATH=backend pytest tests/test_building_mass.py tests/test_whole_house_experiment.py
```

L'option `--fragments` attend `horn/geometry.json`, `brew/geometry.json`
et `betsy/geometry.json` générés par l'expérience précédente. Sans elle, les
centres proviennent uniquement du redressement des boîtes visuellement lues.
Le relevé complémentaire n'est pas une importation forcée de nuages de points.
Les fiches de spécimen sont des annotations de l'expérience et non du code
conditionné par l'identité de la maison. `owner_mass.py` travaille sur un
fichier de mesures relatives local fourni explicitement ; le rendu hybride
utilise deux paramètres facultatifs, sans modification des réglages par défaut.

**Prochaine validation utile** : tester des vues opposées réellement réservées
et mesurer plusieurs angles et volumes qui départagent l'emprise. Relier les
candidats locaux aux quartiers du bâtiment sans effacer un passage. Ne pas
promouvoir une variante de toit ou de masse au seul score de silhouette.
