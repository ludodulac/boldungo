# Deux cas publics : construire depuis les photographies

## Jeux figés

Deux maisons non utilisées par les expériences antérieures du dépôt : [première maison Jacobs (1937)](https://commons.wikimedia.org/wiki/Category:Herbert_and_Katherine_Jacobs_First_House) et [maison de Vanna Venturi (années 1960)](https://commons.wikimedia.org/wiki/Category:Vanna_Venturi_house). Il s'agit de maisons de typologies différentes, **pas** d'échantillons représentatifs d'un parc contemporain. Les cinq mêmes JPG sans métadonnées sont transmis dans le même ordre aux méthodes. Les SHA-256, tailles, licences et crédits figurent dans `public_sources.json`. P6 est exclue des entrées modèle et de l'écriture des plans guidés : simple relecture qualitative après gel, non une nouvelle vue calibrée. La galerie Venturi contenait des petites vignettes de plans (non consultées séparément ni exploitées) ; il ne s'agit pas d'un essai humain double aveugle.

Le chemin automatique existant tourne localement : GroundingDINO avec ses quatre passages par image, puis l'inférence et l'assemblage progressifs standards dans `blind.py`, sans liste manuelle ni capteurs de profondeur. Le protocole visuel guidé (inspection directe des JPG) déclare les éléments vus et les relations inférées avec leurs sources ; ses manifestes sont générés par `public_guided.py`. Longueur de façade conventionnelle égale à 10 unités, pas aux dimensions bâties. Ne pas utiliser les coordonnées du guide comme vérité du terrain.

## Construction par lecture directe

- **Jacobs** — P1 montre le débord et la voiture à gauche sous un ouvrage ouvert ; P2–3 une façade de rue basse, presque opaque, avec des bandeaux en bois et une différence de niveaux de toiture. P4–5 montrent des vitrages répétés et la convergence de deux ailes autour du jardin. L'assemblage V1 sépare un volume en L, le carport et son appui, trois grands plans d'auvent et le massif de service. La confrontation du premier rendu aux vues d'entrée et de jardin a mis en évidence une peau extérieure trop uniforme et des baies visuellement peu différenciées. V2 détaille le bandeau sous toiture, les joints du bardage et le vitrage des baies, sans ajouter de fenêtres de rue ni supprimer le vide. L'extrémité vitrée et la profondeur de l'aile restent approximatives, le jardin est retiré de la scène. P6 confirme le décroché et un écran de brique bien visible dont le modèle sous-estime le relief.
- **Venturi** — P1 montre deux lames triangulaires séparées, une ouverture accueillant une entrée en retrait, et une ligne courbe appliquée. Les côtés P3–5 montrent des pans bas à joints métalliques, tandis que P2 révèle un élément plus haut dont l'orientation ne coïncide pas avec le triangle frontal. V1 matérialise les lames, la niche qui s'arrête sur un fond, les versants et une superstructure indépendante. Après inspection, V2 ajoute la courbe en relief (pas d'ouverture voûtée inventée), les différents vitrages et une liaison de la superstructure dont le toit semblait flotter. La superstructure est encore trop massive dans les rendus et la toiture extérieure arrière est insuffisamment observée. La très petite P6 ne permet pas de trancher ces points. Un troisième essai distinct trace les proportions projetées de P1 (environ 902 px de largeur, 145 px du pied à la rive basse, 205 px de la rive basse à la pointe d’une lame) : la hauteur relative du mur passe de 0,216 à 0,161 et la montée du pignon de 0,202 à 0,227. Le rendu paraît moins haut sous la rive et conserve 4/4 témoins. C’est une mise au point guidée sur la vue utilisée, pas un score indépendant ni une calibration. L’arrière ne s’améliore pas par cette seule opération.

## Contrôles distincts d'une similarité photographique

Quatre segments témoins par cas sont fixés sur la base de P1/P5, dans le **système relatif du guide**. Ils vérifient l'existence de la couverture et du retour de l'aile et qu'aucun remplissage ne bouche l'abri ou le coin jardin ; à Venturi le fond de niche et la masse derrière le pignon doivent être touchés, mais pas leur entrée respective. Les V1 et V2 donnent 4/4 sur chacun de ces deux tests. Un témoin qui remplit l'abri ou qui obture la fente perd le contrôle correspondant. Ne pas tester un modèle local de taille arbitraire avec les mêmes coordonnées : utiliser un repère de scène commun ou rester sur les observations. Les photos et rendus non recalés ne donnent ni erreur métrique ni preuve de la portance.

## Rejouer

Depuis la racine du dépôt, avec les dépendances habituelles et `PYTHONPATH=backend` :

```bash
EXP=docs/experiments/architectural-reasoning
python "$EXP/public_guided.py" jacobs work/jacobs/guided
python "$EXP/public_guided.py" venturi work/venturi/guided
python "$EXP/public_guided.py" venturi work/venturi/guide-v1 --initial
python "$EXP/public_controls.py" venturi work/venturi/guided/model.json
blender -b -t 2 --python-exit-code 1 --python "$EXP/public_render.py" -- work/venturi/guided/model.json
PYTHONPATH=backend:"$EXP" python -m pytest -q "$EXP/public_test.py"
```

Le rendu n'est pas une caméra ajustée sur les photos. La maquette Blender est éditable par groupes d'ouvrages, le GLB et l'OBJ sont également exportés. Les images de tiers restent soumises aux conditions de `public_sources.json` (dont partage à l'identique pour les adaptations des photos concernées).

### Sortie automatique observée

Les deux sorties de comparaison utilisent cinq vues complètes avec les invites et les quatre passes GroundingDINO du script existant, mais un raster compact `((320,480),(384,576))` pour garder la durée acceptable sur CPU. Le moteur de construction `blind.py` est inchangé. Le premier essai aux tailles par défaut a livré des comptages, pas un enregistrement complet des boîtes ; aucun rendu à pleine résolution n'est revendiqué.

| Maison | Boîtes brutes par vue | Choix automatique | Échec architectural |
|---|---:|---|---|
| Jacobs | 17 / 12 / 13 / 18 / 15 | P3, toit plat, 6 maillages, 0 ouverture exportée | Pas de jardin en L, d'abri ouvert, de bandeaux décroisés ni de différenciation des deux façades. |
| Venturi | 25 / 21 / 19 / 19 / 28 | P3, deux pans génériques, 9 maillages, 4 ouvertures exportées | Axe du pignon frontal erroné, pas de lames séparées, pas de niche modélisée ni de superstructure séparée. |

Aucun des deux essais ne dispose d'un recalage métrique. Les comptages internes de boîtes ne mesurent pas la ressemblance. Consultez `public_results.json` pour le journal de compactage, les rayons de chacun des deux guides et l'alternative de proportions Venturi. Refaire le détecteur compact : copie temporaire de `scripts/audit_architectural_objects.py` hors du dépôt avec `EDGES = ((320,480),(384,576))`, mêmes poids et `--house ... --output SUMMARY.json --private-scratch BOXES.json`. Le moteur suivant lit uniquement `BOXES.json` via `blind.py --detections BOXES.json --output OUT P1 P2 P3 P4 P5`. Ne pas prendre `SUMMARY.json` pour le fichier des coordonnées.
