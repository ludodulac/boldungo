# Expérience fonctionnelle sur cinq photos existantes

Ce n’est **pas une extraction automatique** ni une confirmation du bâtiment.
J’ai annoté directement les JPEG déjà présents dans
`frontend/benchmarks/real-house-5` (et non les rendus du modèle), puis fourni
les annotations au moteur générique. Les empreintes des cinq originaux sont
vérifiées contre le manifeste. Le Survey historique est utile aux identifiants
des objets, mais ses mesures, confirmations humaines et corrections ne sont
pas entrées dans le classement. Le JSON ne contient ni métrique réelle ni photo
dupliquée. Les régions normalisées sont des repères de lecture approximatifs,
pas des points de calibration.

- [Fixture annotée](../tests/fixtures/real-house-5-functional-evidence.json) :
  cinq objets, vingt-cinq évaluations de visibilité, treize indices. Seulement
  trois entrent au classement comme observations directes. Six sont des
  interprétations non votantes et quatre sont explicitement inconnus.
- [Test reproductible](../tests/test_real_house_functional_evidence.py) :
  `pytest -q tests/test_real_house_functional_evidence.py`.

| Objet | Forme directement visible | Fonction ou raccord à ne pas déduire |
| --- | --- | --- |
| Grande ouverture basse avant | P1 : panneaux vitrés dans un cadre et contact apparent avec l’accès extérieur. | Un seuil visible d’un seul côté ne prouve pas une traversée utilisable. On ne voit ni la continuité intérieure, ni l’ouverture du vantail. |
| Baie quadrillée basse droite | P2 : réseau régulier de carreaux carrés en renfoncement. | Un quadrillage n’est pas à lui seul un matériau, un ouvrant ou une grille de ventilation. Le fond n’est pas observable. |
| Escalier latéral, ensemble | P4 : plusieurs surfaces de marches visibles au départ. P5 : deux lignes de parapet non colinéaires. | Les marches soutiennent provisoirement la fonction d’escalier (et non de rampe continue pour cet ensemble). Une surface intermédiaire est plausible mais son profil et ses jonctions ne sont pas établis. La hauteur de montée et le nombre total de marches restent inconnus. |
| Surface maçonnée et vide couvert | P4 : joue maçonnée droite jusqu’au-dessous apparent de la plateforme, avec grande baie ouverte sous celle-ci. P5 : parapet approchant la partie haute. | Ni l’usage du vide, ni l’usage exact de la plateforme, ni l’appui derrière la joue ne sont démontrés. Proximité du parapet ≠ trajet praticable ni raccord exact. |
| Structure extérieure à lames bois | P3 : garde-corps et rive horizontale, P4 : portion de poteau et pièces obliques. | Un élément porteur apparent ne tranche pas entre les usages terrasse/balcon/palier ; la liaison au mur et la capacité portante ne sont pas visibles. P5 n’est pas une preuve d’absence de la structure. |

Les deux types d’information les plus utiles ensuite sont (1) une vue continue
des accès à partir du premier appui jusqu’aux seuils réels, particulièrement
autour du coude de l’escalier et de la partie haute du vide couvert, et (2) une
vue de l’arrière ou de l’intérieur de chaque baie litigieuse, sans interpréter
un cadrage manquant comme l’absence d’un élément. Aucun barème ne peut se
substituer à ces informations.
