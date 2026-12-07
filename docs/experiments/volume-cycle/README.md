# Volumes et parties cachées, après 16c5a82

On distingue trois objets : la maquette entière de départ, les essais de
proportions sur cette maquette et les variantes indépendantes du portail.
La maquette héritée intègre le module guidé du cycle antérieur. Aucun
croquis/cote du propriétaire n'a été relu ni employé pour les nouveaux essais.
Pas de fusion, pas de déploiement, pas de transfert de photos privées.

## Lecture visuelle avant les mesures

- P1 : pignon au faîtage bas, deux rangées de baies et petite baie de pied.
  Les verticales du dernier modèle fuient davantage que dans l'original :
  élargir le mur améliore le rapport apparent mais ne calibre pas la caméra.
- P2 : les motifs répétés des pavés de verre forment une surface. Un cadre
  noir au ras du sol n'établit donc pas l'existence d'un passage. Cette
  vue seule n'établit ni l'épaisseur ni la continuité d'un volume derrière.
- P3 : le garde-corps masque le bas des baies, les végétaux et les pots
  cachent une partie des appuis. La terrasse est devant la façade :
  son bord projeté ne coïncide pas avec celui du mur en profondeur.
- P4/P5 : la bouche, l'intrados, la joue qui tourne et l'espace intérieur
  partiellement visible rendent le scénario de surface plaquée moins
  plausible. La lumière et l'ombre ne résolvent ni la profondeur du
  retour caché, ni l'identité de la forme noire au fond. Le pied du mur
  et le mobilier peuvent occulter ce qu'on croit être un second plan.
  Aucun débouché arrière commun n'a été identifié.

## Chaîne générique

brickhouse.vision.volume_evidence réutilise les CellBox et Mouth existants.
Il teste des rayons ou témoins de surfaces finis, sépare la direction de
contact de la normale, et demande des sources distinctes et un écart de
direction avant de lier le retour, le fond ou une sortie. Un rayon arrêté
par un avant-plan n'est pas une mesure du volume caché. Deux normales
de même plan à signes opposés ne font pas un angle architectural.
Le diagnostic ne transforme jamais l'ombre ni l'absence de retour en
espace libre. Il ne valide pas un parcours complet ni la structure.
Entrées visuelles et identités sont encore annotées dans cet essai :
l'objectif « cinq photos sans intervention » n'est pas atteint.

## Cycles effectués

1. **Portail :** croiser deux vues en conservant sept hypothèses de focale
   de l'étude multivue. Angles de visée sur la bouche 7,19–15,24° selon
   la pose. Recherche de points réciproques SIFT dans la partie intérieure
   commune avant et après amélioration locale du contraste : zéro dans
   les deux essais. Ce résultat négatif ne prouve ni le mur ni le vide.
   Niches courte et profonde, fermeture près de l'entrée et zone sans
   fond modélisé sont des modèles comparés et éditables, pas des
   observations. Le rayon au centre rencontre des profondeurs de scénario
   différentes ; l'absence de collision dans le quatrième n'est pas une
   preuve de sortie.
2. **Proportions :** élargir le pignon en baissant l'égout et en réduisant
   la saillie des annexes, puis essayer un corps plus haut et plus étroit
   et des annexes plus profondes. Appliquer ensemble les profils de
   hauteur aux étages visibles, fenêtres, portes, marches et garde-corps,
   gardant les coutures communes. L'essai large donne un rapport
   hauteur/largeur du pignon plus proche de la photo, mais écrase la
   façade jardin ; l'essai haut rétablit celle-ci puis allonge le pignon.
   Les deux sont rendus sous les mêmes poses, analysés en plan et en
   coupe et livrés séparément. Ni l'un ni l'autre ne remplace la
   maquette principale. Les bandes visuelles numériques sont des
   hypothèses déclarées, pas des contrôles métriques indépendants.
   human_scale.py croise aussi des plages larges de porte, fenêtre,
   hauteur de marche et garde-corps. Les trois variantes rentrent dans
   au moins une échelle commune : ce filtre ne les départage pas et ne
   transforme pas les pièces héritées en mesures indépendantes.
3. **Vérification :** rouvrir les OBJ/GLB locaux, vérifier l'ordre des
   niveaux, la conservation des contacts par transformation commune,
   et les refus explicites de certification de profondeur. Les deux
   reconstructions 3D supplémentaires de la maison concernent des
   alternatives complètes, pas seulement des réglages de caméra.

Le PDF privé inclut les images et les coupes, qui sont des copies
d'inspection. Les modèles restent non coupés. La coupe ne constitue
ni un plan d'intérieur ni un plan d'exécution.

## Transfert

Voir [trois maisons publiques inédites pour le test](../house-transfer/).
Les profils architecturaux sont guidés manuellement : ailes et chaume,
tourelle et porche, terrasse et maison vitrée surélevées. Le score de
silhouette globale peut favoriser un bloc plein. Vérifier séparément les
espaces libres réservés (huit témoins sous la dalle vitrée), et conserver
les erreurs de toiture et d'arrière hors des faits observés.

## Reproduire localement

- python alternatives.py ; PYTHONPATH=backend python classify_cases.py.
- python probe_interval.py P4 P5 TEMOINS_PRIVÉS.json. Réutilise les
  repères de l'étude multivue, non publiés.
- blender -b --python render_cycle.py -- PRIOR.glb CAMÉRAS.json DEST base
  (ou wide/tall) ; blender -b --python portal_alternatives.py -- DEST.
- Test ciblé : tests/test_volume_evidence.py, tests/test_solid_void.py,
  puis test_volume_cycle.py avec PYTHONPATH de ce dossier.
