# Cas A — Quarters P : reconstruction directe en six étapes

**Entrées.** Cinq prises de vue de William B. Dewey pour le Historic American Buildings
Survey, dossier [HABS CA-1543-AN / Library of Congress](https://www.loc.gov/item/ca2480/),
[crédit du photographe](https://tile.loc.gov/storage-services/master/pnp/habshaer/ca/ca2400/ca2480/data/ca2480cap.pdf#page=1).
Images de [la série Wikimedia Commons](https://commons.wikimedia.org/wiki/Category:Quarters_P,_Mare_Island_Naval_Shipyard);
identifiants AN-1 à AN-5 utilisés, AN-6 réservé, avec provenance et SHA-256 dans
le manifeste du jeu d'images. Document photographique gouvernemental américain
(reproduction d'archive; [avis HABS](https://www.loc.gov/pictures/collection/hh/rights.html)).
Maison individuelle d'ancien employé, méconnue de l'opérateur. Aucun plan, aucune
cote du propriétaire ni données métriques architecturales consultés pour construire.
Une photo d'archive indépendante peut valider une forme visible, pas ses dimensions.

## Relevé visuel et passage à la maquette

Les points cardinaux sont **locaux** : sud = façade P2, nord = façade P3, ouest =
grand pan P4 et est = côté oblique P1/P5. Unités proportionnelles, pas des mètres.

| Étape | Lecture des cinq vues | Traduction et vérification visuelle |
|---|---|---|
| 1 — Volumes et toiture | P1 contient deux maisons : celle de droite est la cible. P2 et P3 montrent un petit sommet horizontal sous une pointe en retrait. P4 montre un seul grand pan principal; P5 le confirme derrière le retour de pignon. | Corps rectangulaire; les deux longs pans montent vers un faîtage longitudinal. Le cycle 1 en gable pointu ne correspond pas au sommet horizontal des pignons avant/arrière. Cycle 2 : deux demi-croupes et un corps allongé (profondeur/largeur 1,38 → 1,50; ajustement visuel, pas échelle mesurée). Le faîtage reste un peu trop visible en vue frontale selon la pose. |
| 2 — Façades et niveaux | P1/P2 donnent la ligne de haut du rez-de-chaussée et la continuité d'un léger soubassement. P3 montre une rupture vers la gauche du pignon arrière; son ombre diagonale ne prouve pas une cloison. P4 donne l'horizontale de référence sous toiture. P5 montre un ressaut local et un sol dont l'herbe masque le contact. | Enveloppe extérieure et repère de niveau à 0,61 unité, sans plancher intérieur inventé. Rendues seules, les façades initiales effacent le changement de plan arrière. Le cycle 3 rétablit un retour entre l'annexe et le volume principal, sans prétendre connaître sa profondeur. Une caméra trop basse rend visible la face inférieure de l'ancienne dalle de présentation; remontée de la caméra schématique sans retoucher les murs. |
| 3 — Ouvertures | P2 sépare une porte centrale, deux baies au RDC, et une baie de pignon flanquée de volets. P1 confirme la baie haute et la saillie vitrée côté est. P3 montre une ouverture haute et des rectangles bas, dont l'un est double. P4 suggère plusieurs baies sous la rive; certaines sont masquées. P5 ne suffit pas à compter les ouvertures de la face cachée. | Huit ouvertures du corps principal découpées par le moteur, deux châssis de pignon distincts, châssis/porte remis dans les réservations à la troisième passe. La texture seule aurait masqué leur géométrie; l'épaisseur des embrasures reste estimée. Une baie ouest intermittente demeure provisoire malgré les châssis schématiques. |
| 4 — Ouvrages | P1 montre une baie en saillie sous son petit fronton, distincte du portique. P2 montre pavillon, poteaux, seuil relevé et quelques bandes de marche; une aile basse se prolonge à droite. P3 montre l'aile en retour à gauche. P4 montre un long chien-assis dans le grand pan, avec cinq baies séparées, et non un deuxième étage complet. P5 montre un corps de service bas et un retour vertical haut. | Vrai portique ouvert (pavillon + deux poteaux + plateforme), saillie vitrée à trois faces, chien-assis indépendant, indépendance de deux masses orientales (une continuité cachée reste possible). La première lecture livrait un chien-assis court à trois panneaux et réduisait l'aile à la baie. Cycles 2 et 3 reprennent ces deux ouvrages. Largeur, retrait et chevauchement précis des annexes encore mal résolus. |
| 5 — Jonctions et vides | P1 montre le débouché de la cheminée sur un pan du toit. P2 permet de suivre le chemin du sol au seuil et l'air entre poteaux. P3/P5 distinguent volumes de service et végétation; le vide derrière eux n'est pas résolu. P4 le chien-assis ne franchit pas la grande rive. | Deux poteaux et traverse sous la toiture du portique, limite de son espace réservé, aucune paroi fictive sous l'auvent. La cheminée traverse la couverture, sans masse flottante. Son emprise exacte reste supposée. Aucune hypothèse de pièce cachée n'est validée. |
| 6 — Détails | P1/P2/P3/P5 montrent un parement de bandes fines et des encadrements clairs. P4 montre une séparation des vitrages du chien-assis. Les négatifs noir et blanc ne prouvent ni couleur ni essence du matériau. | Quelques bandes de lecture, volets et tête de cheminée; palette illustrative. L'inspection finale montre un portique visuellement trop dépouillé, un arrière qui manque d'articulation fine, et une pente de terrain non mesurée. |

Le modèle est une enveloppe **éditable**, composée d'objets nommés au lieu d'un seul
maillage fusionné. Les murs, fenêtres, volets, couvertures, marches et poteaux sont
séparables. Les versants et quelques surfaces très minces n'ont pas d'épaisseur
constructive et ne constituent pas un solide imprimable ou habitable. Les vues de
la planche sont des cadrages orthographiques indicatifs et ne doivent pas être
utilisées comme résultat du recalage indépendant des perspectives.

## Image de contrôle non utilisée dans la construction

AN-6/P6 est une photographie plus rapprochée du porche, ouverte seulement après le
gel SHA-256 du JSON du cycle 3. Elle confirme le tronçon horizontal du pignon,
le pavillon du porche, les deux montants extérieurs, l'accès axial et les changements
de niveau. Elle révèle deux panneaux latéraux à croisillons, un dessin découpé des
volets et des épaisseurs de corniche que la maquette n'a pas reproduits.
On ne l'a pas rouverte pour modifier la géométrie. Elle n'éprouve ni l'annexe
arrière, ni les proportions du plan, ni l'orientation de la caméra arrière.

## Part humaine et part logicielle

L'identité des deux maisons, le pignon écrêté, les cinq baies du chien-assis, la
géométrie en saillie de la baie et la place de l'aile basse viennent d'une lecture
visuelle directe des scans et des rendus, non d'une segmentation automatique.
Le moteur exécute les étapes, découpe les ouvertures dans les façades et produit
les objets éditables; l'extension d'expérience fournit les faces non disponibles
dans les primitives du moteur. L'origine, les relations simples d'appui, la réserve
de l'entrée et les hypothèses masquées sont explicites. Le logiciel n'infère pas
encore seul le bâtiment à partir de cinq scans.

## Vérifications d'exécution

Les six étapes sont sérialisées à chaque cycle. Les 18 JSON ont des coordonnées
finies, des indices valides et des noms uniques. Cycle final : 11 / 14 / 31 / 71 /
73 / 82 objets. Deux contrôles BVH sur la maquette finale : 9/9 rayons horizontaux
atteignent la limite de l'entrée couverte sans heurt; 9/9 rayons verticaux dans
l'emprise de la cheminée rencontrent le toit entre le pied et la tête de la souche.
Ce sont des contrôles de cohérence géométrique internes, pas des mesures
photographiques ni une certification constructive.
