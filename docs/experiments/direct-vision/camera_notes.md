# Caméras réestimées, géométries comparées

`compare_camera_hypotheses` reçoit des points 3D sémantiquement équivalents dans deux ou plusieurs hypothèses, sans optimiser leur position. Pour une même photographie, toutes les hypothèses ont les mêmes possibilités : focale dans le même ensemble fini, centre dans la même boîte, même objectif robuste (points pondérés par ouvrage), point principal au milieu de l'image, pas de distorsion ajustée. Un ancrage commun peut être mal identifié ou masqué ; ce protocole exige de le vérifier avant l'essai. Il ne rend pas les poses, les cotes ou la géométrie exactes.

Les identifiants **et les groupes** d'ajustement sont séparés des groupes réservés, y compris d'une photo à l'autre. On ne place donc pas les deux coins d'un même encadrement de fenêtre dans deux ensembles différents. Les empreintes SHA-256 sont émises séparément pour les observations de réglage, les témoins réservés et chaque hypothèse. Ce déroulé prouve la séparation procédurale du code, pas l'antériorité des choix manuels. Les témoins réservés sont cotés après gel de la meilleure pose d'ajustement de chaque couple photo/hypothèse ; ils ne règlent pas la focale. Comparaison groupée, gain minimum et absence de régression importante sur un groupe. Les centres à une limite de la boîte font lever un doute plutôt qu'élire une géométrie.

## Essai public P2 (Quarters P)

Deux petits scénarios de façade, séparés de la construction complète du cas A. Huit repères d'ajustement : deux rencontres du bord de toit avec les murs et six coins de fenêtres basses. Sept repères réservés : extrémités de la coupe du pignon, deux coins de la fenêtre haute, extrémités et sommet du toit de porche. Les repères et les valeurs relatives viennent d'une lecture manuelle de la même photo P2 ; **indépendants de l'ajustement caméra seulement**, pas une validation par une autre photo de cette géométrie. Aucun plan, aucune cote ou vérité métrique. Les points d'ajustement étant tous sur un même plan, la focale et la profondeur restent faibles : la direction générale du toit sur les cinq photos est un témoignage différent, non remplacé par ce test.

| Hypothèse | Focale retenue (px) | Ajustement RMS (px) | Coupe du pignon, réservé RMS (px) | Fenêtre haute | Porche |
|---|---:|---:|---:|---:|---:|
| Coupe large, porche profond | 700 | 0,53 | 2,89 | 3,86 | 22,09 |
| Coupe étroite, porche peu profond | 1550 | 1,04 | 10,66 | 4,41 | 6,46 |

**Pas de vainqueur.** Les témoins divergent ; le meilleur ajustement de caméra n'est pas le meilleur porche. Écart équilibré 2,43 px, en dessous des 4 px définis avant l'exécution. Toutes les focales du profil donnent des résidus d'ajustement voisins. Pour la coupe large, la focale 1550 px donne 0,535 px à l'ajustement contre 0,532 avec 700 px ; pourtant le score groupé réservé passe de 9,61 à 5,44 px et l’ordre des deux hypothèses s’inverse. Il ne faut pas utiliser cette focale post hoc : c’est un diagnostic de non-identifiabilité dans cette vue, pas une nouvelle solution.

```sh
PYTHONPATH=backend python docs/experiments/direct-vision/camera_replay.py \
  docs/experiments/direct-vision/camera_protocol.json public-pose.json
```
