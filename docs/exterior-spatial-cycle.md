# Maison réelle : variantes 3D autour du palier et de la terrasse

Suite de `815a772`, qui avait rejeté le transfert de points par une seule
transformation 2D. Le Survey, la scène de référence et les cinq originaux
sont inchangés. Aucun résultat n'est présenté comme une cote de chantier.
[Rendus et rapport JSON](experiments/exterior-spatial/) : modèles seuls,
sans republier de photos. Les fichiers OBJ sont générés par la commande
de reproduction ci-dessous.

## 1. Tester de vraies projections en perspective

Le nouveau rendu utilise des rayons de caméra à projection perspective,
des profondeurs 3D et un tampon d'occultation. La géométrie distingue les
pans du toit, les murs, le dessous du palier, les plans de parapets, la
terrasse et les axes des poteaux et jambes de force. Même scène (et même
empreinte) pour les deux vues par variante ; les caméras comparatives
sont **indicatives**, fixes d'une variante à l'autre.

Expérience séparée de calage : sans focale EXIF, trois focales provisoires
ont été essayées sur chacune des photos 4 et 5. On ajuste la pose sur les
quatre coins de la fenêtre supérieure du mur latéral, avec les cotes
**inférées** du modèle existant. Les positions 2D sont des relevés
approximatifs, pas une calibration automatique. Ni l'extrémité de rive ni
le linteau complet du passage ne participent à cet ajustement. Les deux
orientations de coins sont examinées, les caméras situées du mauvais côté
du mur sont éliminées et seul le résidu d'ajustement à la fenêtre départage
les poses d'une même focale.

La fenêtre peut paraître bien calée (**0,7 à 3,3 px** RMS dans le repère
450 × 1000), alors que l'extrémité de rive laissée à part est décalée de
**70 à 125 px**. Les six poses sont rejetées. Les distances du linteau du
passage sont conservées comme diagnostic, **pas** comme classement
photographique des variantes : le repère de rive mêle aussi un débord et
des dimensions inconnues. Le calage d'un seul plan ne doit pas servir à
inventer la profondeur des autres.

## 2. Corriger le raccord vérifiable dans le modèle

Le domaine ArchitecturalScene et ses vérifications prennent `position.z`
pour le **dessus** du palier. Le visualiseur le prenait pour le dessous :
le palier de béton se retrouvait 18 cm plus haut que l'arrivée de l'escalier
dans la maquette. La dalle descend à présent sous son niveau de marche.
Le décalage vertical calculé dans le modèle passe de **0,18 m à 0,00 m**.
C'est une erreur de représentation corrigée, pas une différence mesurée
sur la maison. Le test WebGL vérifie le dessus et le dessous effectivement
affichés sans toucher aux coordonnées enregistrées dans la scène.

## 3. Construire, inspecter et refuser les alternatives non démontrées

- **A, palier inchangé** : marches et parapets en volumes, garde-corps
  esquissé sur les seules rives déclarées, un poteau provisoire et deux
  jambes de force sous le bord bois. À l'arrivée, le palier ne recouvre
  que **70 %** de la largeur de la volée dans cette géométrie.
- **B, palier élargi vers l'extérieur** : la variante ajoute 0,30 m
  à l'enveloppe provisoire et le recouvrement monte à **100 % dans le
  modèle**. Elle explore aussi un autre pas, une autre position de support
  et l'hypothèse orthogonale pour le plan du passage. Ce sont des degrés de
  liberté à séparer au prochain essai, pas une variante retenue par les photos.
- **Témoin négatif, passage bouché** : neuf petits rayons 3D interrogent
  le plan du passage à trois hauteurs. Le témoin les bloque tous, contrairement
  aux variantes ouvertes. Les photos 4 et 5 contredisent la fermeture.
  Ce contrôle n'établit ni la profondeur libre du passage ni sa résistance.
- La photo 3 montre un support bois et des contreventements visibles, sans
  fixer leurs cotes, leur nombre total ou les points cachés d'ancrage.
  Le pied des supports est dessiné sur un sol indicatif. Le coude des
  volées et la capacité du fragment de terrasse restent non résolus.

**Aucune variante n'est promue dans la scène de référence.** Les positions
de garde-corps, le nombre de marches, le débord proposé et la localisation
du poteau ne doivent pas être lus comme faits. Les deux angles des rendus
permettent de constater ces différences et de repérer des raccords encore
manquants ; ils ne sont pas un recalage sur les photographies.

## Reproduire et continuer

```sh
python -m pip install -e '.[dev]' opencv-python-headless
python -m scripts.benchmark_exterior_spatial --output /tmp/boldungo-exterieur
python -m pytest -q tests/test_exterior_spatial_hypotheses.py tests/test_render_inspection.py
```

Dix images de diagnostic et le rapport sont conservés dans le dépôt
et générés par cette commande avec cinq maquettes OBJ (mètres, Z vers
le haut). La prochaine expérience doit isoler le débord de la dalle de
l'emplacement du poteau, et estimer les relations de profondeur avec
des repères au sol et en hauteur appartenant à des faces distinctes,
puis garder un objet entier pour le contrôle. Aucun déploiement.
