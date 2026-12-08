# Comparer les hypothèses en 3D, hors ligne

L'analyse fournit les identifiants, les hypothèses, leur ordre et les zones à
regarder. Une miniature représente chaque hypothèse reconnue sans reprendre les
anciennes questions préparées pour une maison. Elle conserve les autres valeurs
architecturales reconnues du même ouvrage lorsqu'elles sont disponibles ; les
dimensions, matériaux et éléments de contexte illustratifs ne constituent pas
une mesure. Aucun score n'est présenté comme une probabilité.

Les perspectives, vues de dessus et vues de face projettent les mêmes faces que
les OBJ (objets distincts, Z vertical ; import Blender : avant Y, haut Z). La
solution occultée montre l'obstacle indépendamment du volume supposé, sans
remplir ce dernier. Le bâtiment voisin est un objet distinct. Une option non
prise en charge peut être choisie sans aperçu, elle ne produit pas de volume
inventé. Ces aperçus ne remplacent ni l'inspection de la reconstruction où
l'ouvrage devra être réinséré, ni un contrôle constructif.

```bash
PYTHONPATH=backend python -m brickhouse.vision.evidence_questions entree.json > rapport.json
python docs/experiments/functional-generalization/variants.py rapport.json miniatures/
# Ouvrir miniatures/index.html ; conserver les OBJ dans le même dossier.
PYTHONPATH=backend python -m brickhouse.vision.evidence_questions entree.json \
  --answers reponses-boldungo.json > apres-reponses.json
```

Le navigateur ne conserve rien sur un serveur. « Je ne sais pas » enregistre un
`null` et ne modifie pas la maquette. Par défaut, la page contient un repère
schématique localisant l'objet dans la photo. L'option
`--photos fichiers-locaux.json` remplace ce repère par l'extrait ciblé : le JSON
associe l'identifiant de vue à un fichier d'image local (ex.
`{"V01": "façade.jpg"}`, chemins relatifs à la carte). **Si les entrées sont
privées, la fiche HTML l'est aussi**. Ni la commande, ni la fiche ne
transmettent de données ; ne pas versionner une fiche contenant des photos
privées.

Vérifications : 12 tests ciblés incluant rejeu, absence de solidification du
masque, bornes du palier et topologie des pièces. Un jeu de vérification des
trois familles ouverture/escalier/volume a généré 10 OBJ tous ouverts dans
Blender (4 à 25 objets distincts par fichier) ; la fiche locale a été essayée
dans Chromium à 360 × 740 (tactile émulé) et à 1200 × 840. Les trois angles
répondent, le JSON téléchargé a été réinjecté dans le moteur, et aucune requête
HTTP externe n'a été émise. Ce contrôle de l'interface ne représente pas un
test de reconnaissance sur des bâtiments inconnus.
