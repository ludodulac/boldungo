# Reconstruction multimodale indépendante
     
Expérience issue de `ff58205`. Construction locale à partir de la lecture effective des cinq originaux et de l’inspection directe des rendus, sans ajustement numérique aux pixels. La scène de référence et le profil LEGO restent inchangés. Les caméras sont des rapprochements à l’œil, non calibrés.

## Quatre cycles, une seule scène par cycle

| Cycle | Lecture du rendu et conséquence |
|---|---|
| v1 | Maison + palier maçonné + terrasse dans la même scène. Sur P3, le bord droit ne se lit pas et le poteau paraît trop central ; P4/P5, les joues de la volée basse masquent l’ouverture et la volée haute paraît trop dégagée. |
| v2 | Vue jardin reprise depuis le bon côté du bord droit, terrasse décentrée et variante U. Le U crée un gros mur frontal devant le passage sur P5. Je l’écarte comme variante de présentation, pas comme impossibilité géométrique démontrée. |
| v3 | Retour à une volée basse oblique puis une haute parallèle à la façade. Réduction du voisin schématique et bouclage des rives. Le montant du palier se lit mieux, mais le pied de la volée reste trop devant l’ouverture sur P4 et P5. |
| v4 | À caméra P4/P5 identique à v3, la volée basse est décalée à gauche et le parcours ressort séparément de la bouche. P4 est plus convaincante ; sur P5 la bouche reste trop étroite dans le rendu. Le reste de la maison et les pieds des supports sont visibles sur P3 avec un cadre élargi, qui ne compte pas comme un gain de géométrie. Variante figée, **non validée**. |

La scène est un extérieur en unités relatives, pas un relevé de l’habitation. Nombre de marches, altitude des paliers, pente, cheminée et partie non documentée du voisin ne sont pas établis. Le retour de garde-corps est présent, mais le bout du platelage est encore trop franchement biseauté et trop horizontal dans le rendu P3. La vue P2 montre bien le principe de flanc, mais pas la justesse du profil de rue ni du soubassement. La profondeur du vide maçonné est provisoire.

## Une fois la v4 figée : contrôle indépendant

Voir `freeze.txt`. Les croquis du propriétaire ont été lus après ce gel et ne modifient pas la v4.

- **Retrouvé** : volées à changement de direction, joues pleines côté sol là où elles se voient, vide sous une partie du palier et terrasse bois séparée. Le poteau n’est pas centré ; ses deux renforts sont modélisés. Les bacs et le palmier ne sont ni des appuis ni des murs.
- **Écart majeur d’escalier** : dans le croquis, la volée haute et son parapet raccordent directement le mur de la maison. En v4, la volée haute est parallèle et détachée de ce mur ; il reste un intervalle injustifié. Le modèle présente aussi des ruptures / montants étroits au tournant là où le croquis dessine un parapet continu.
- **Écart de passage** : le croquis donne une porte au fond sous le palier. J’avais discerné une ouverture avec un fond masqué, sans pouvoir assumer une porte. La v4 garde une travée, sans sa porte ni le retour intérieur dessiné ; ne pas la décrire comme un passage traversant.
- **Écart de terrasse** : le dessin indique une face est légèrement en biais et place le poteau à proximité du changement de direction. La v4 donne un pan coupé marqué et un poteau décalé à droite mais distinct de ce changement. Ni les proportions du dessin ni le nombre de marches ne sont traités comme des mesures certifiées.

## Ce que les deux méthodes apportent

La lecture directe relie la rue, le pignon, le pan du jardin et les ouvrages en une scène entière ; elle différencie vite le volume plein, le vide sous le palier et les objets rapportés. Elle a toutefois proposé à tort une bonne continuité du raccord avec la maison. Le cycle algorithmique `ff58205` ne construisait pas une nouvelle maison entière : pour ses modules, il conserve mieux les arêtes indépendantes et les échecs par vue. Il a fait reculer le masque de P5 mais dégradé l’alignement d’une joue sur P4 ; pour le bois il distingue déplacement du poteau et erreur du renfort droit. Pas de score commun ni de supériorité métrique revendiquée.

## Protocole transposable

1. Lire chaque photo à taille utile sans ancienne maquette ; noter point de vue, limites du bâtiment, objets possibles, indices contraires et occultants.
2. Établir un graphe des relations avant de tracer : appui, raccord, accès, vide protégé, continuation, voisin. Séparer « observé », « hypothèse », « inconnu ».
3. Construire la volumétrie simple, puis deux variantes par relation réellement ambiguë. Préparer cinq vues et une coupe issue d’une copie de la même scène. Ne pas changer une caméra et la géométrie dans un même contrôle si l’on veut attribuer le gain à la géométrie.
4. Relire silhouettes et raccords visuellement, sans noter les objets masqués comme absents. Utiliser une vue ou une arête de contrôle hors ajustement. Réutiliser ensuite les contrôles d’appui et d’occultation du moteur existant, pour contester les hypothèses, pas les remplacer d’office.
5. Geler candidat, axes, entrées et rendus avant de lire les corrections humaines. Consigner ce que la confrontation confirme, contredit ou ne permet pas de trancher. Ne pas modifier le candidat aveugle avec ces réponses.

Ce protocole n’est pas encore un reconstructeur automatique ni validé sur une autre maison. Prochain essai indépendant : réserver un raccord de façade comme témoin, et opposer volée directement au mur / volée parallèle décollée sans utiliser le croquis comme entrée.

## Reproduction locale

Depuis ce dossier, avec Blender 4.3 :
`blender -b -t 4 --python render.py -- scene.json /chemin/de/sortie v4`.

Changer le dernier argument pour `v1`, `v2` ou `v3` pour voir les variantes. Le code rejoue les choix géométriques de l’expérience ; les itérations initiales ont aussi fait évoluer la lumière et le voisin de contexte. Les fichiers déposés ici ne contiennent ni photo, ni croquis, ni modèle guidé. Le PDF de comparaison et le GLB sont livrés séparément, en privé.
