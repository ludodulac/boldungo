# Reconstruire sans reprendre l'ancienne maquette

Départ : `ee4c4b3`. Six géométries neuves et un transfert entre méthodes ont été produits à partir des cinq originaux, **sans cote propriétaire et sans charger la maquette antérieure**. Le calcul principal utilise des repères 2D explicitement relus : indépendant de l'ancienne scène ne signifie pas entièrement automatique. La commande de comparaison, distincte, recrée ensuite l'ancienne variante retenue comme témoin. Une empreinte SHA-256 identifie l'ensemble des géométries avant cette comparaison. Les maquettes sont comparées en fractions de largeur de la façade avant, jamais en mètres.

[Ancienne maquette, variante visuelle et constructive, quatre angles](experiments/independent-reconstruction/maison-variantes-independantes.webp) · [Comparatif des grands volumes et du transfert](experiments/independent-reconstruction/maison-grands-volumes.webp) · [Résultats résumés](experiments/independent-reconstruction/summary.json) · [Variantes figées](experiments/independent-reconstruction/frozen-fresh.json.gz) · [Comparaison détaillée](experiments/independent-reconstruction/comparison.json.gz)

## 1. Deux lectures architecturales partent des photos

- La lecture **visuelle** privilégie le profil apparent : profondeur de **0,77 largeur de façade**, départ d'escalier diagonal et terrain de référence simple.
- La lecture **constructive** propose un volume plus profond (**1,00 largeur**), distingue la volée basse, le retour et le palier, et raccorde maçonnerie et terrasse en bois avec une transition de terrain locale. Les marches figurent un chemin de montée, pas un nombre ni des hauteurs déterminés.
- Les deux reconstruisent le platelage et son retour, le passage sous le palier, le poteau visible, les ouvertures rue et jardin et une souche avant provisoire. Deux ouvertures du jardin dont le bas est masqué sont prolongées jusqu'au niveau supposé du platelage, sans les nommer « porte » ou « fenêtre » quand le seuil reste invisible. Une autre masse de cheminée proche de la jonction arrière est dessinée dans une seule variante, avec rattachement au toit indéterminé. Les vues ne démontrent ni l'altitude relative réelle rue/jardin ni l'identité des deux souches. Aucune hypothèse de cheminée, de drain ou de fondation ne doit être lue comme une conclusion sur l'ouvrage réel.

## 2. Les enveloppes géométriques ne dépendent pas de cette lecture

Le deuxième moteur extrait des cadres de façade relus en P1–P3, explore plusieurs interprétations des coins bas masqués et des focales, puis croise l'élévation du pignon et le profil latéral. Il génère quatre enveloppes ; leur profondeur centrale est **0,86 à 0,95 largeur**. La fermeture arrière est une hypothèse géométrique minimale, pas l'observation d'un mur arrière complet ; les appuis et les terrasses ne sont pas déduits d'une silhouette.

La grande fenêtre latérale met les méthodes en désaccord : P3 et P4 la placent différemment dans leur cadre mural. Une variante fixe le déplacement d'après P3 et P4, puis le confronte à **P5, non utilisée pour ce réglage**. Erreur médiane du centre sous cinq cadrages hypothétiques : **34,7 px** pour l'ancienne fenêtre témoin, **39,1 px** en prenant P3 seule, **24,9 px** avec le rapprochement P3/P4. C'est une amélioration de position projetée dans ce test, non un calage de toute la maison. Les deux variantes architecturales emploient par ailleurs P5 pour les formes voisines : P5 n'est pas leur test indépendant de scène entière.

## 3. Comparer les désaccords et éprouver un transfert

L'arbitre garde séparément la profondeur de l'enveloppe, la hauteur de l'égout, le débord de la terrasse, le niveau de terrain et le sens des volées. Il signale les **contradictions entre hypothèses** sans les confondre avec des mesures contradictoires. Le recouvrement des sources est explicite : deux lectures de P3 n'équivalent pas à deux observations indépendantes. Les plages d'incertitude dues aux coins masqués et aux focales peuvent rester compatibles même si les candidats centraux sont différents.

Un essai combine les découvertes : le profil géométrique **0,91** donne une autre profondeur à la variante constructive, et ses contacts sont transportés ensemble, sans recaler la caméra. La transformation ne démontre ni l'orientation de l'escalier ni la profondeur du platelage. Dans trois projections fixes de P3, la silhouette médiane est d'environ **86,5 %** pour l'ancien modèle, **90,1 %** pour le constructif et **87,0 %** pour le transfert. À l'inverse, le constructif est moins proche dans la projection P1 (**88,3 % contre 94,5 %**), et la variante visuelle est comparable en P1 mais en retrait au jardin. Le contrôle de fascia est évalué séparément du garde-corps. La pose de P2/P4/P5 n'est pas suffisamment établie pour généraliser ces scores. Aucun gagnant global n'est promu.

Le diagnostic vérifie aussi les contacts géométriques nominaux de chaque modèle (poteau–platelage, pied–sol local, arrivée–palier, pied de souche–toit). Il utilise de véritables triangles et un seuil exprimé en fraction de largeur, pas un calcul statique ou une garantie de conformité. Pour l'escalier, le centre du dernier bord rejoint le palier dans les nouvelles maquettes, mais un côté reste à environ **0,036 largeur de façade** de la surface du palier dans le modèle constructif. Ce défaut géométrique est conservé dans le bilan, pas masqué par un raccord fictif. Il ne mesure pas un écart réel sur la maison.

## 4. Réutiliser la photogrammétrie et rechercher au-delà du catalogue

[PyCOLMAP](https://colmap.github.io/pycolmap/index.html) a tourné **localement** sur les cinq photos. L'ajustement guidé par des zones de bâtiment relues obtient **253 points sur P4–P5**. Dans l'essai de transfert indépendant, seules **9 liaisons P3** rejoignent un point réellement triangulé dans la paire figée, sous le seuil de 16. Aucun calage commun ni raccord du nuage à la maquette n'est établi. [Protocole et résultats chiffrés](experiments/independent-reconstruction/sfm-method.md).

La [recherche documentaire](experiments/independent-reconstruction/documentary.md) s'appuie sur des sources publiques : architecture du platelage et de ses appuis, terrain, sorties de toit, limites des silhouettes, et méthodes d'appariement 3D apprises. Les originaux privés n'ont pas servi de requêtes et n'ont pas été envoyés à un service externe. Les modèles DUSt3R/MASt3R/VGGT ont été étudiés comme compléments possibles ; ils **n'ont pas été exécutés** dans ce cycle.

## 5. Nouveau bâtiment : château de Sceaux

Sur les [photos publiques d'openMVG](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19), deux méthodes réestiment les poses des **9 vues d'ajustement** à partir des images (intrinsèques fournies, ni poses ni géométrie fournies), puis localisent séparément les **2 vues réservées**. Passer de 36 à 10 liens de recouvrement conserve les 9 caméras connectées, sans améliorer la précision sur les pixels réservés. Sur **503 points nouveaux** du contrôle, une enveloppe convexe réduit l'écart médian aux plans de **5,68 % à 1,90 %** de la diagonale par rapport à une boîte. Le maillage ouvert des surfaces vues et les fermetures hypothétiques sont livrés séparément ; l'arrière n'est pas observé. [Expérience et comparatifs de Sceaux](experiments/independent-reconstruction/external-sceaux.md).

## Reproduire et continuer

```sh
PYTHONPATH=backend python -m scripts.benchmark_independent_house build --output /tmp/house-fresh
PYTHONPATH=backend python -m scripts.benchmark_independent_house compare --frozen /tmp/house-fresh/frozen-fresh.json --output /tmp/house-comparison
python -m pytest -q tests/scene/test_benchmark_independent_house.py tests/scene/test_reconstruct_photo_hull.py tests/scene/test_reconstruct_constructive_house.py tests/scene/test_independent_evidence.py
```

OpenCV, Pillow et les dépendances du projet sont nécessaires ; PyCOLMAP et SciPy servent aux expériences photogrammétriques. Les OBJ et les vues PNG sont régénérables ; il n'y a pas de nouveaux originaux dans le dépôt. La branche expérimentale est seule modifiée.

**Prochaine expérience mesurable :** geler les vues de contrôle avant l'exécution, chercher des liaisons qui relient des **points 3D existants**, et non simplement des traits similaires, de P3 à la paire P4/P5. Sur jeu public, exécuter localement un moteur d'appariements appris et le comparer à PyCOLMAP au même seuil ; n'accepter un transfert maison que s'il généralise à des repères de toit, de palier et de sol dans une vue réservée. Si les rapports de profondeur et de niveau restent incompatibles, garder les volumes concurrents.
