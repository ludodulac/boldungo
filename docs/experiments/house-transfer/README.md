# Transfert : trois vraies maisons, trois familles constructives

Trois maisons résidentielles documentées par [Wikimedia Commons](https://commons.wikimedia.org/), non utilisées dans les cycles précédents. Ce ne sont pas trois maisons modernes ordinaires : le corpus est patrimonial et ne permet pas de généraliser aux maisons peu photographiées. [Crédits et fichiers exacts](photos.json). Les maquettes sont de véritables assemblages 3D éditables, pas des extrusions d'une silhouette ni des photomontages. Chaque terme « observé » qualifie un indice ou une présence dans les photos, jamais une cote mesurée; les dimensions sont relatives et les parties éloignées restent hypothétiques.

| Maison | Indices dans les vues de construction | Objets 3D éditables | À ne pas valider |
| --- | --- | ---: | --- |
| [Anne Hathaway's Cottage](https://commons.wikimedia.org/wiki/Category:Anne_Hathaway%27s_Cottage) | Deux corps à chaume de niveaux différents, pignon visible, soubassement de pierre et trois cheminées | 24 | Couverture trop basse dans la vue réservée, décrochement de rive et profondeur non vérifiés. |
| [Maison de naissance de Hemingway](https://commons.wikimedia.org/wiki/Category:Ernest_Hemingway_birthplace_in_Oak_Park,_Illinois) | Pignon en retour, tourelle ronde à toit conique, porche porté, palier et escalier | 26 | Caméra grossière; pente des toits, partie arrière et jonction tourelle/porche non certifiées. |
| [Maison Farnsworth](https://commons.wikimedia.org/wiki/Category:Exterior_of_Farnsworth_House) | Plateformes minces à deux hauteurs, façade vitrée, poteaux, vide sous la dalle et marches | 36 | L'occupation des vitrages ne s'assimile pas à un masque opaque; détails du service, positions des poteaux et des escaliers non mesurés. |

## Expérience et indépendance

La présence et l'organisation des composants ont été interprétées manuellement à partir de 3 à 6 vues publiques par maison. On n'a pas recalé les appareils de ces vues entre eux : les proportions et la fermeture restent des hypothèses indiquées dans le modèle. Les ouvertures d'enveloppe sont signalées par des objets indépendants, non par des trous ni par une certification d'espace intérieur. Une autre photo par maison est réservée au contrôle; sa pose approximative est ajustée uniquement aux repères listés dans camera_fit. La géométrie des candidats n'est pas ajustée à ses masques; les comparaisons emploient exactement la même caméra pour les deux versions. Les masques et les points sous la dalle du fichier trials.json sont des annotations de contrôle. Aucun traitement automatique des photos ni vérité de structure cachée. Les maquettes proposées sont marginalement hyperparamètres fixes plutôt que des reconstructions photogrammétriques.

Le monobloc et le modèle par objets ont été comparés sur cinq hypothèses fixes de focale; la focale de l'illustration minimise l'erreur sur les repères de caméra, pas l'IoU. La même direction d'écart est retrouvée sur les cinq. L'IoU est le recouvrement d'un masque de la photographie réservée et d'un rendu dans ce repère; ce n'est pas une précision 3D. Ne pas comparer directement les IoU de maisons, les cibles étant de nature différente.

| Maison | Écart RMS du calage dans l'image (px) | Comparaison réservée : monobloc → objets |
| --- | ---: | --- |
| Chaume | 7,5 | IoU couverture principale 0,564 → 0,478. Le pré-modèle plat couvre mieux par débordement; la toiture en pente est plus plausible mais trop basse. Ne pas la homologuer comme correction. |
| Hemingway | 28,2 | IoU contour toits 0,510 → 0,539. On retrouve pignon et tourelle, mais l'angle demeure trop peu précis pour appeler ce gain une validation. |
| Farnsworth | 2,4 | IoU d'occupation simplifiée 0,902 → 0,717. Le monobloc pourtant mieux noté remplit le vide sous la dalle : 0/8 points de vide préservés, contre 8/8 pour la maquette à plateformes. |

**Enseignement :** l'indice local de vide doit être évalué séparément d'un score de silhouette. Une silhouette d'ensemble avantage souvent une simple boîte. À l'inverse, une construction fonctionnellement plus plausible peut encore être visuellement incorrecte. Les trois objets ne sont pas à substituer à d'autres références du projet comme modèles validés.

Le contrôle topologique du cycle [complete-public](../complete-public/README.md) est réutilisé sur chacun des 86 solides : composant individuellement fermé, orienté, connexe avec volume positif. Ce n'est pas un contrôle de connectivité de l'ensemble, de collision croisée, de résistance ni de conformité. Trois tests dédiés passent (familles architecturales, point libre sous la dalle, hauteur des marches au raccord des plateformes).

## Reproduire

Depuis la racine, le script requiert NumPy, Pillow et OpenCV. Télécharger les photos de contrôle depuis photos.json sous les indices locaux des dossiers thatch, gable et glass-selected, puis :

```bash
exp=docs/experiments/house-transfer
python "$exp/run.py" /photos /tmp/transfer
python -m pytest -q "$exp/test_house.py"
```

Le script produit les jeux d'images projetés, un nouvel angle, un OBJ et ses matériaux par modèle. Il lit le même test géométrique que le cycle des enveloppes publiques. Les photos et fichiers OBJ ne sont pas dans le dépôt. Les illustrations dérivées des trois vues réservées conservent chacune les mentions et licences de Wayland Smith (CC BY-SA 2.0), Padraic Ryan et Victor Grigas (CC BY-SA 3.0).
