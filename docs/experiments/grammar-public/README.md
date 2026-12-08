# Transfert : grammaire sur trois maisons photographiées

**Ce que cet essai démontre.** Trois enveloppes architecturales complètes et éditables, même si certaines façades arrière sont hypothétiques et l'intérieur n'est pas reconstitué. Les maquettes sont de nouvelles interprétations, pas des enveloppes dérivées de celles du cycle précédent. Les pièces ne sont pas un maillage photogrammétrique : murs par trumeaux, linteaux et allèges, insertions distinctes, toits, dalles, protections et contexte.

**Ce qu'il ne démontre pas.** Les trois maquettes ont été construites par interprétation visuelle de trois photos par cas. La quatrième photo sert à un contrôle qualitatif et est parfois prise d'un angle trop différent pour comparer pixel à pixel. Les poses des rendus sont illustratives. Les directions et jonctions 2D proposées par le code ne sont ni des plans 3D ni des éléments architecturaux reconnus et confirmés. Tous les nombres des modèles sont en unités relatives, sans mesure du bâtiment. Pas de certification constructive.

## Procédure et résultat

- Observer trois photos publiques, séparer matière, ombres, occultations et géométrie plausible. Construire une première version puis une seconde après inspection sous les mêmes poses. Conserver un plan de section, une coupe transversale et deux nouvelles perspectives.
- L'extraction reçoit uniquement les pixels (ni tracés, ni polygones, ni découpage par œuvre). LSD filtre les segments courts, regroupe les axes 2D non orientés par longueur et propose des jonctions uniquement lorsque deux extrémités se touchent dans la tolérance. Ne pas confondre les lignes d'une clôture, d'un arbre ou d'une façade voisine avec celles de l'ouvrage cible.
- Contrôles de sensibilité : photo brute, égalisation locale, découpage central systématique. Une direction à moins de 5° de la verticale figure dans les trois traitements sur les **12 photos**. C'est une stabilité de direction locale, pas une preuve d'identité ; la sélection des 12 photos a été faite manuellement.
- SIFT réciproque, rapport .75 et séparation déterministe des points avant l'ajustement d'une homographie. Sur **18 paires**, 16 n'atteignent pas 10 correspondances ; les 2 restantes (19, 14 correspondances) ont **0/5 et 0/4** points réservés à moins de 3 px (médianes **185 et 740 px**). Aucun calage multivue n'est retenu. Une homogénéité des directions ne remplace pas l'identité ni la profondeur. L'homographie n'a servi ni à construire ni à corriger les maisons. Le code teste toutes les paires, y compris les photos de contrôle, en tant que diagnostic séparé.
- Le moteur générique reçoit des témoins géométriques bornés choisis dans les pièces du modèle et détecte compatibilités et écarts locaux, pas la conformité réelle des ouvrages. Une emprise de façade porteuse d'une ouverture est un témoin et ne doit pas reboucher le trou dans le modèle.

| Cas | Observation, interprétation et changement visible | Défauts restants |
|---|---|---|
| Red House | Deux ailes maçonnées perpendiculaires et toits non coplanaires. Le creux du jardin est distinct du petit ouvrage de jardin et de la végétation. L'arc de droite reste un vrai vide de façade ; les trumeaux et retours du volume central remplacent un grand aplat sombre. 72 pièces fermées individuellement. | Pointe du pignon et masses de toit encore grossières, réduction d'échelle non calibrée ; aucun fond ni trajet prouvé derrière l'arc. La vue réservée montre un autre côté de la maison, ce qui expose précisément la façade aveugle supposée du modèle. |
| Gropius House | La photo de détail confirme une montée hélicoïdale, pas une volée plane. Le rendu corrigé ouvre le seuil haut au lieu de dessiner une fausse porte basse, raccorde le palier haut, ajoute une protection hélicoïdale et incline l'auvent. 92 pièces fermées individuellement. | 12 marches sont une hypothèse ; sens, angle, section, descente du terrain et profondeur de l'auvent non mesurés. Verre translucide et garde-corps simplifiés. Le modèle expose plus largement l'escalier que la vue réservée. |
| Maison Schröder | Il faut séparer la façade de briques mitoyenne et les objets au premier plan des surfaces de la maison. Les plans de toiture et l'acrotère ne sont plus un couvercle unique ; le balcon reste surélevé et le volume bas en retrait. 52 pièces fermées individuellement. | Disposition du balcon approximative, garde-corps non validé, arrière et épaisseurs supposés. La vue réservée permet de voir que la hauteur de la plaque blanche et la taille de l'ouverture basse restent approximatives. Le voisin n'est pas modélisé. |

« Fermées individuellement » signifie uniquement solides de composant avec volume signé positif et deux faces d'orientation opposée par arête, pas un bâtiment booléen total sans intersections. La coupe du sol n'est donc pas une coupe géotechnique. La comparaison ne privilégie pas le score de silhouette : géométrie identifiée, orientation, support et conservation du vide sont séparés ; la ressemblance n'est évaluée ici que qualitativement.

## Reproduire

Depuis la racine du dépôt, avec NumPy, Pillow, OpenCV, Pytest et police DejaVu :

```sh
python docs/experiments/grammar-public/download.py /tmp/boldungo-public-photos
PYTHONPATH=backend python docs/experiments/grammar-public/run.py /tmp/boldungo-public-photos /tmp/boldungo-public-results
PYTHONPATH=backend python -m pytest -q docs/experiments/grammar-public/test_grammar_public.py
```

Le script compare aussi les empreintes des JPEG aux entrées effectivement analysées, car les miniatures et encodeurs distants peuvent varier. Les fichiers photo et leur licence sont documentés dans [photos.json](photos.json). Les montages contiennent des copies redimensionnées et, dans les panneaux d'indices, annotées. La photo d'origine conserve sa licence indiquée ; l'adaptation annotée est fournie sous la même licence. Les données originales du propriétaire ne sont utilisées nulle part dans cet essai.

La dernière boucle repère puis corrige deux écarts locaux contenus dans la maquette : le bas du toit avancé de Red House était à 0,05 unité du sommet de son mur et le parapet Schröder tombait juste au-delà du bord toléré de la dalle. Après alignement du modèle, ces deux contrôles et les deux relations du seuil haut Gropius passent comme **compatibles dans le modèle uniquement**. Cela ne valide ni une portée, ni la géométrie réelle. Les axes courts dans [results.json](results.json) sont stockés sous la forme `[degrés, part de longueur, nombre de segments]`. Douze tests ciblés réussissent.
