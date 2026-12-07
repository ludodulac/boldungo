# Escaliers extérieurs : témoins publics et limites

L'expérience emploie cinq photographies publiques, quatre sites. Aucun
original privé, relevé du propriétaire ni modèle antérieur n'est utilisé.
Les bandes et profils sont des régions revues sur les photographies, pas une
détection complète hors contexte. Les mesures sont projetées et ne donnent
ni cote, ni pente réelle, ni profondeur de franchissement.

| Site | Contrôle | Résultat et décision |
| --- | --- | --- |
| [Sceaux, Pierre Moulon, 100_7105](https://github.com/openMVG/ImageDataset_SceauxCastle) | Volée continue visible de face, répétitions le long de trois bandes du même axe. | 4 à 7 transitions retenues selon la résolution 800/1 200 px. Ne pas prendre les transitions pour un décompte de marches. |
| [Fleckenstein, Nemracc, CC BY-SA 4.0](https://commons.wikimedia.org/wiki/File:Outside_staircase_of_Château_du_Fleckenstein_01.jpg) | Volée étroite de pierre accolée à la roche, avec autre parcours visible au-delà. | 5 à 8 transitions retenues sur le fragment visible ; l'occultation et la résolution rendent impossible le décompte global. Les voies vers la plateforme mentionnées par le photographe ne sont pas la preuve d'une bifurcation de cette volée. |
| [Fontainebleau, Neil Rickards, CC BY 2.0](https://commons.wikimedia.org/wiki/File:FontainebleauStairs.jpg) | Contre-exemple de l'escalier à double fer à cheval. Sur un profil partiel, ajuster 4 repères manuels et réserver 3 autres. | À 800 px, médiane réservée 2,36 px pour la droite et 2,34 px pour la quadratique. L'écart est négligeable face à l'incertitude du pointage : un fragment presque droit ne prouve pas une volée droite. Il faut suivre le raccord ou trouver une autre vue. |
| [Kilmahew, vue d’ensemble](https://commons.wikimedia.org/wiki/File:Kilmahew_Castle_-_SW_corner_-_geograph.org.uk_-_1594750.jpg) et [passage](https://commons.wikimedia.org/wiki/File:Kilmahew_Castle_-_short_passage_beneath_staircase_-_geograph.org.uk_-_1594755.jpg), Lairich Rig, CC BY-SA 2.0 | Les deux légendes du photographe relient l'arc au dernier tronçon de l'escalier. La vue large a de la végétation ; le gros plan expose séparément un intérieur et les jambages. | Médianes 2/255 en bas de l'ouverture, 168 et 122 aux jambages, 49 sur la face intérieure haute. L'écart photométrique propose un vide mais n'atteste ni profondeur ni franchissement. Le recoupement entre vues et la description originale justifient un volume à préserver comme hypothèse plutôt que de le combler sous prétexte d'une silhouette maçonnée. |

La caméra ne fournit aucune échelle. Les deux tailles testent la robustesse
au rééchantillonnage, pas deux vues indépendantes. Les repères réservés de
Fontainebleau sont des points disjoints du même profil photographique. Les
résultats n'imposent aucune valeur de nombre de marches, giron ou virage à la
maison reconstruite. Ils servent plutôt à maintenir plusieurs hypothèses et
à distinguer contact latéral, silhouette, parcours et vide sous l'ouvrage.

## Reproduire localement

Télécharger les quatre originaux Commons depuis les pages ci-dessus et
les nommer `fleckenstein.jpg`, `fontainebleau.jpg`, `passage.jpg` et
`kilmahew-overview.jpg`. Copier `100_7105.JPG` de la série Sceaux sous
`sceaux.jpg`. Les empreintes des fichiers utilisés sont dans
[les résultats](results.json). Les pixels et les planches de travail ne sont
pas inclus dans le dépôt.

```bash
PYTHONPATH=. python -m scripts.audit_public_masonry_modules --public-dir /tmp/bold-public-stair
PYTHONPATH=. python -m pytest -q -p no:cacheprovider tests/test_public_masonry_modules.py
```
