# Reconstruction inverse : escalier extérieur, palier et terrasse

Point de départ : `10b6bd1`. Maquette d'ouvrage de travail, non métrique, séparée de la maison entière et de LEGO. Ni dessins ni photographies privées ne sont ajoutés au dépôt. Le rapport illustré est destiné uniquement au propriétaire.

## 1. Référence guidée

Les trois documents ont été inspectés visuellement. Les faces vertes orientées vers le sud et les faces rose/orange vers l'ouest aident à lire le plan là où la perspective seule est trompeuse. Ce sont des codes de dessin, pas la couleur du bâtiment. Les ajouts bleus signalent des bacs et de la végétation, pas des murs. Le parcours modélisé sépare deux accès : l'escalier tourne du palier bas vers la volée haute le long de la maison ; l'accès depuis la cour passe sous la dalle et va vers une porte en retrait. La joue haute et le retour du palier sont pleins. La façade, la cour, les largeurs et le recul de la porte restent simplifiés. Le modèle n'est ni un relevé de cotes, ni une validation de sécurité ou de tenue mécanique.

Pour la terrasse bois : quadrilatère, pas de pan coupé. Le bord est part de l'angle de la maison et rentre légèrement vers l'ouest en allant vers le sud ; le garde-corps sud est donc plus court que l'appui contre le mur. Le poteau est placé au bout. Les renforts en Y sont visibles sur P3, mais le bras côté retour et ses points d'appui restent une hypothèse constructive. Les comptes de marches fournis séparément par le propriétaire ne sont utilisés que dans `owner-reference.json` ; les unités sont relatives.

Le premier rendu comportait une fente parasite derrière le dormant et deux surfaces superposées sur le bandeau. La vue sous terrasse et la vue rapprochée ont conduit à fermer la fente et à séparer les faces coïncidentes. En plan, la volée haute coïncide avec le mur ; la coupe sud conserve du vide devant la porte, et la coupe axiale montre le fond, pas une sortie. Les trois jeux de rendus emploient la même définition pour les caméras comparables. L'export référence contient uniquement les objets générés.

## 2. Lecture inverse des photos

| Détail | Ce que les photographies permettent de relire | Échec précédent et garde-fou |
|---|---|---|
| Orientation de la bouche | Sur P4 et P5, le jambage droit précède le coin saillant ; une face étroite de retour prolonge le relief derrière le linteau. Sur P3, les plantations masquent presque tout. | La variante jardin de l'ancien cycle inversait l'ordre. Utiliser les arêtes identifiées à hauteur comparable, pas un rectangle sombre. |
| Porte, recul, traversée | P4 montre un rectangle dans le renfoncement avec une bordure possible. Le bas est encombré ; on ne peut pas recouper l'identité et la position du fond sur P5. P1/P2 ne montrent pas l'ouvrage. | Ni contraste ni ombre ne fixent un fond. Ne pas récupérer le recul depuis le croquis dans l'essai photo ; un écran illustratif ne constitue pas un fond détecté. |
| Palier et volées | En P5 la crête de la joue haute remonte vers l'angle du palier et s'y raccorde ; P4 montre la même continuité au voisinage du linteau. Le contremur bas est plein jusqu'au sol et la végétation masque le tournant sur certaines vues. | Ne pas déplacer la volée comme un bloc séparé pour faire correspondre une silhouette : inspecter les raccords et le trajet plausible. Le contact arrière exact et les comptes de marches ne sont pas prouvés pour autant. |
| Bois et appuis | Sur P3, les deux branches de la fourche convergent sur le même poteau et montent jusqu'au dessous du tablier. P4 montre seulement une partie de l'ensemble derrière le retour ; P5 plus encore. | Un poteau projeté sous un bord n'est pas une preuve de contact avec son angle. Conserver support visible, position 3D incertaine et détail du joint inconnu séparément. |
| Bord oblique | Le retour est visible sur P3. Faire varier l'angle de vue d'une face rectangulaire suffit à produire le signe du décalage d'écran. | Ne pas traduire un angle d'image par un pan coupé ; tester plusieurs orientations de caméra et vérifier les extrémités homologues. |

## 3. Méthode transférable et essais

`backend/brickhouse/vision/inverse_evidence.py` fusionne les indices associés à un assemblage. Les recadrages d'une même vue ne constituent pas une confirmation ; une projection, une zone sombre ou un objet rapporté ne vote pas. Deux vues tracées peuvent soutenir une relation locale, sans prouver dimensions ou résistance. Si les témoins se contredisent, l'algorithme le signale. L'agrégation des poses conserve l'enveloppe des solutions admissibles et sépare stabilité d'orientation de stabilité dimensionnelle. La détection et l'association des témoins ne sont pas automatisées dans ce cycle.

**Expérience sur maison connue** avec entrées photo uniquement (pas aveugle). A matérialise des décisions antérieures : talon du bois rectangulaire, Y absent, volée séparée du mur. B aligne la volée modèle sur le mur et montre le Y, sans dessiner la porte ni appliquer le biais ni la position du poteau de la référence. Un fond neutre évite de montrer artificiellement une sortie. Les comptes 6/8 sont des gabarits, pas des observations confirmées.

P3 : l'axe du poteau se lit vers **71 %** de l'intervalle projeté de la lisse sud (fourchette conservatrice **59–85 %**). Caméra illustrative identique : A **68 %**, B **80 %**, référence guidée **98 %**. A est numériquement plus proche sur cet indice ; B récupère la fourche lisible, sans gagner sur toutes les mesures. Le conflit de la référence avec P3 peut venir de la perspective, du recul du poteau par rapport au bord et/ou de nos proportions provisoires. Ne pas déplacer l'appui de la référence contre la consigne du propriétaire pour optimiser un seul repère. Les trois variantes reproduisent l'ordre du jambage et du coin en P4/P5. L'essai ne départage pas le rectangle et le léger biais à lui seul. Aucun des essais sur cette maison n'est une validation indépendante.

**Contrôles nouveaux, autres ouvrages** : [Ludlow Castle](https://commons.wikimedia.org/wiki/File:Arch_in_Castle_wall_-_geograph.org.uk_-_1246997.jpg) (chemin continu et arrière-plan), [Donaghmore](https://commons.wikimedia.org/wiki/File:Blind_doorway_and_memorial_stone.jpg) (pierres qui ferment la forme d'une porte), [Green Tree Tavern, NPS](https://npgallery.nps.gov/AssetDetail/3931cc51-f3bc-4733-8c95-6c091c13159e) (emboîtement et chevilles). Les trois diagnostics locaux attendus sortent comme provisoires parce que chaque contrôle n'a qu'une vue. Enlever à tour de rôle un des deux témoins décisifs ramène les six essais à « inconnu ». Annotations contrôlées manuellement : ne teste ni la détection automatique ni la reconstruction entière de ces bâtiments.

## Reproduire

Depuis la racine du dépôt, avec Blender et l'environnement Python du projet :

```sh
D=docs/experiments/inverse-reconstruction
blender -b -t 4 --python "$D/render.py" -- "$D/owner-reference.json" /tmp/reference glb
blender -b -t 4 --python "$D/render.py" -- "$D/photos-a.json" /tmp/photo-a
blender -b -t 4 --python "$D/render.py" -- "$D/photos-b.json" /tmp/photo-b
PYTHONPATH=backend python "$D/evaluate.py" /tmp/reference /tmp/photo-a /tmp/photo-b
PYTHONPATH=backend python "$D/check-public.py"
PYTHONPATH=backend python -m pytest -q tests/test_inverse_evidence.py tests/test_solid_void.py
```

Suite utile : vérifier plusieurs poses P3 en réservant d'autres lignes que le bord de terrasse, et recouper l'axe du poteau avec un témoin géométrique de seconde vue avant de réduire le domaine des géométries.
