# Fusion visuelle et géométrique — après b46c15c

La source entière est la scène intégrée précédente, qui contient le
module guidé par croquis. On ne la rebaptise pas reconstruction indépendante.

| Vue | Observé | Relations / masques | Limite |
|---|---|---|---|
| P1, pignon | Deux rangées de deux baies, petit jour bas, porte basse vitrée à traverse, encadrements en pierre claire, bande de pied, pignon à deux pans | La porte est au parvis, la chaussée longe son côté droit ; arbuste devant le bas droit. Une souche se détache à gauche ; masse à droite derrière la rive | Toit arrière et attribution de la seconde masse inconnus |
| P2, rue | Façade montante, petite grille de pavés de verre sous une baie haute, descente d'eau, bordure de rue, enduit en deux tons | Rue et trottoir s'élèvent vers le fond ; le poteau d'électricité est devant la limite mitoyenne et n'est pas un appui du toit | Pas de pente chiffrée, limites du rehaut d'enduit partiellement masquées |
| P3, jardin | Façade claire, baie haute, accès étroit, baie à droite derrière garde-corps, terrasse bois et poteau avec deux contrefiches | Terrasse adossée à la façade et contiguë au palier sans être le palier ; le bord et les appuis ne sont pas dans le plan du mur. Pots, arbre et bacs cachent une partie du pied | Hauteur absolue, biais exact du bois et position en profondeur du poteau non validés |
| P4, approche | Ébrasement sombre sous le linteau, deux montants, retour plein côté terrasse, garde-corps bois derrière ; enduit de la joue de la volée haute | Portail et terrasse sont des plans distincts ; des végétaux, pots et mobilier occultent l'intérieur et une partie du pied | La forme extérieure ne donne pas la profondeur jusqu'à la porte |
| P5, recul | Volée basse à joues pleines au sol ; volée haute et retour du parapet vers le palier ; même ouverture et même baie haute que P4 | Le parapet bas masque les marches et le début du virage ; la construction voisine et une haute souche restent du contexte, pas des preuves d'appartenance | Longueur réelle des volées et comptage des marches non résolus ; les 7/9 restent la référence guidée |

## Du constat à la décision

1. **Photos seules** : rectifier une façade avec quatre coins de son plan,
   tester trois placements des bords et croiser les intervalles usuels de
   références visibles. Une fenêtre revue dans trois photos n'est pas une
   nouvelle famille métrique. Intervalles conditionnels, pas statistiques.
   P1 : largeur 6,03–9,22 m ; hauteur du pied à l'égout 6,65–7,52 m.
   P3 : grand côté 6,10–9,89 m sous hypothèse de coin bas masqué, une seule
   famille. P2 : analyse de sensibilité ; le pied incliné n'est pas un bord à
   niveau. P4 et P5 corroborent l'identité de la baie et du passage, non une
   cote. Pour les marches, la hauteur usuelle serait un a priori si l'on
   pouvait compter des nez continus ; pour le garde-corps, les bases et
   sommets ne donnent pas une échelle directement transférable au mur.
   **Pas de cote du propriétaire utilisée**, pas de remise à l'échelle 3D.
2. **Profondeur locale et caméras** : voir [multivue](../multiview-architecture/).
   Cette reconstruction du portail ne part pas du modèle entier. À caméra
   figée l'abaissement provisoire du pied extérieur se transfère de P4 vers
   P5. Pas d'intégration sans enregistrement des repères dans la scène et
   contrôle du niveau. Le fond n'est pas mesuré. P2 : optimiser une pose au
   sol depuis baie haute, coin bas et rive lointaine dégrade l'ouverture
   réservée, de 52,8 à 62,8 px RMS. Rejet. P1/P3 : reprendre les poses du
   cycle précédent pour isoler les changements de forme. Sur P3, redresser
   la verticale du coin dégrade les trois repères réservés (42,1 à 47,9 px
   RMS), donc cette rotation seule est rejetée.
3. **Construction et inspection** : r0 témoin, r1 crée cinq appuis saillants
   et deux pièces de la traverse/montant de la porte, r2 compare la
   sous-face et le pied de mur, r3 reprend la répartition des baies au
   pignon à frontière extérieure fixée. Les bords de deux baies hautes
   servent à ajuster les colonnes ; les deux baies centrales, soupirail et
   porte sont réservés. L'écart horizontal RMS en points de pourcentage de
   largeur rectifiée passe de **2,43 à 1,38**, **2,51 à 0,56**, **5,79 à 1,95**,
   **2,57 à 1,24**. Ces quatre contrôles ne sont pas des vues indépendantes.
   R3 évite une translation du dormant qui laisserait un trou dans le mur :
   tous les sommets du groupe reçoivent la même transformation monotone.
   Frontières du pignon, toiture, autres murs et annexes inchangés. Les
   comparaisons conservent poses et cadrages. Ne pas déplacer poteau et
   volées sur simple écart projectif. Ombres, buissons, mobilier, voisinage
   et cheminées non identifiées ne deviennent pas des objets de la maison.

## Reproduire localement

- run_estimate.py (opencv-python/numpy), verify_revision.py, test_geometry.py
  (PYTHONPATH pointant vers ce dossier).
- street_pose.py prend integration.json (produit par le cycle pose-integration)
  et un nom de sortie pour les poses candidates. Exécuter avec PYTHONPATH=backend.
- blender -b -t 4 --python refine.py -- BASE.glb OUT CAMERA_JSON r3. r0 rend
  le témoin. JSON : poses OpenCV de pose-integration ou, par vue,
  { "look": [position, cible, focale_mm], "image_size": [largeur, hauteur] }.
- Principe de référence : [Criminisi et al., Single View Metrology](https://www.robots.ox.ac.uk/~vgg/publications/2000/Criminisi00a/).

Le Blender éditable et le GLB ne sont ni des plans d'exécution ni une
certification des appuis. Photos, montages, GLB et poses précises restent
privés. Aucune fusion, aucun déploiement.
