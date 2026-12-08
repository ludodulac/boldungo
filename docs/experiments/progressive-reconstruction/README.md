# Reconstruction architecturale progressive

Point de départ : `b7da9f6`. Le moteur suit un raisonnement en six passes. Il
distingue la lecture des photos, les modèles calculés et la comparaison de
leurs rendus. Il ne traite pas la simple cohérence d’un volume comme une
preuve que celui-ci figure sur les photos.

| Niveau | Question visuelle | Résultat et limites |
|---|---|---|
| 1 — corps et toit | Où est le bâtiment principal, et quels volumes dominent ? | Enveloppes relatives concurrentes. Les formes non vues restent supposées. |
| 2 — façades, niveaux et proportions | Quelles vues se retrouvent, et par quels coins, alignements ou motifs ? | Une mémoire locale, un graphe d’orientations hypothétiques et des relations justifiées. Pas de pose déduite d’un descripteur. Un alignement de baies n’est pas un plancher mesuré. |
| 3 — baies | Quel élément reçoit la lumière, lequel sert réellement à entrer ? | Ouvertures dans l’enveloppe à partir de la zone hôte ; le frontal approximatif n’est pas un redressement. Les encadrements ne créent pas de seuil de porte. |
| 4 — ouvrages | Quels assemblages font le porche, l’escalier, le palier, la terrasse ? | Réutilise les variantes et contraintes de la grammaire. Le cas inédit construit les hypothèses reconnues ; il n’invente pas la partie cachée. |
| 5 — raccords et vides | Y a-t-il soutien, masquage, passage, niche ou contradiction ? | Des témoins rendus et des relations géométriques bornées. Si le calage n’est pas établi, le score photo reste inconnu. |
| 6 — détails et matériaux | Quel détail récurrent rend l’ouvrage lisible ? | Maillages distincts de boiseries, appuis, volets, bardage et auvents. Pas de remplissage automatique derrière les masques. |

Le journal enregistre la provenance et le niveau de chaque inspection. Une
contradiction qualifiée doit ramener au premier niveau réellement affecté,
sans déplacer les maillages dont les géométries sont verrouillées. Lorsque
les variantes pertinentes se valent, le moteur prépare un choix entre deux
géométries avec abstention. Une famille de dimension usuelle ne suffit pas
pour déterminer l’échelle ; les familles qui se contredisent restent
visibles. Les critères usuels de dimension ne sont pas des prescriptions.

## Expériences

**Freiwald, nouveau bâtiment sans inventaire préparé.** Cinq RGB publics,
deux vues de contrôle jamais fournies au premier calcul. Le choix du sujet
et des vues est humain. DINO local, assemblage MapAnything Apache local et
relecture SIFT donnent deux paires sur dix, trois îlots, aucun calage global.
Le moteur propose huit enveloppes, utilise P1 comme face pilote, y place cinq
baies approximatives (quatre fenêtres et une porte), puis produit une tourelle,
un porche non fermé, une baie saillante et une cheminée. Il inscrit deux
questions concurrentes sur le toit et l’emprise, et ne fournit pas d’échelle
métrique : seule la famille porte est disponible. La solution plate figure
en tête à égalité, pas parce qu’elle est validée ; la photographie montre une
composition de toiture et un fronton que l’automatisation ne retrouve pas.

Le témoin sans tourelle, introduit exprès, est rejeté au niveau 4 par des
observations convergentes et relance au niveau 1 ; ce n’est pas une
reconstruction correcte de la tourelle. Le contrôle de visibilité rend
ensuite les maillages et vérifie que l’ouvrage est visible dans plusieurs
angles nominaux. La relecture directe du premier rendu a détecté une
cheminée flottante. Un calcul d’appui sur le toit reconstruit ramène le vide
local sous son centre de 0,961 à 0 unité relative ; les douze autres
maillages ne changent pas. La correction est géométrique et réutilisable,
son déclenchement dans ce premier essai était guidé. La variante plus
détaillée avec fronton est explicitement postérieure au test aveugle ; elle
utilise la vue P7 et ne doit pas compter comme résultat automatique.

**Thorpe, contrôle connu.** La photo P4 montre de la lumière entre les
piliers du carport. Dans la démonstration, on replace une zone de test
finie en repère du modèle, sans prétendre connaître la profondeur physique.
Le contrôle sur les rendus de visibilité obtient 0/9 pour le témoin plein
et 9/9 pour le modèle ouvert. Retour du niveau 5 au niveau 4, puis ajout
des auvents au niveau 6. Sur la maquette Thorpe complète, six pièces
d'auvent supplémentaires préservent les 18 sondes du porche et du carport.

**Autres cas connus.** Haus am Horn : 33 pièces d'encadrement et petits bois.
Brewster : 57 éléments de fenêtre et 63 segments de bardage coupés autour des
baies. Betsy : 52 éléments isolés comprenant volets et croisillons, sans
utiliser le placement hybride précédemment rejeté. Profils guidés par la
lecture des photos ; pas une reconnaissance automatique du détail.

**Maison privée.** Quatre nouveaux essais par géométrie à caméras inchangées.
Deux variantes agressives perdent deux sondes d’approche. La variante de
compromis explore profondeur de terrasse +5,8 %, largeur de la première volée
+5,5 %, profondeur du palier −5,6 %, longueur le long de l’égout −1,1 %, et
les raccords de l’appui en Y (toujours près du coin). Elle garde les rôles
des portes, la continuité d’escalier, le bord légèrement oblique et les sondes
locales précédentes. Une perturbation de caméra renverse les petits gains,
donc la variante est séparée ; elle ne remplace pas la référence. Les
familles porte, garde-corps et contremarche ne convergent pas de façon
stricte ; aucun rescalage réel. Pas de cotes propriétaires dans la construction.
Tous les contrôles décrivent des maquettes, pas la sécurité réelle.

## Rejouer

Le moteur : `PYTHONPATH=backend python -m brickhouse.vision.progressive_architecture MANIFEST OUT`.
Les détecteurs sont des entrées explicites de `blind.py` :
```sh
PYTHONPATH=backend python docs/experiments/progressive-reconstruction/blind.py \
  --detections DETECTIONS.json --extra EXTRA.json --depth MAP.npz --output OUT \
  P1.jpg P2.jpg P3.jpg P4.jpg P5.jpg
```
`--detail-model` exécute la seconde liste générique de détection avec
GroundingDINO local. Aucun modèle distant n’est nécessaire au rejeu de
manifestes existants. `blind_render.py` lit les phases et variantes.
`render_gate.py` rejoue le contrôle borné à partir du cas public généré par
`whole-house/thorpe/specimens.py`. `visibility_review.py` inspecte les
pixels d’étiquettes sur les rendus visibles et ne prétend pas afficher
l’erreur métrique d’une caméra inconnue. `facade_detail.py` ajoute des
pièces d’après `detail_profiles.json`. `owner.py` vérifie les contraintes
à partir de résultats du constructeur, sans incorporer d’images ou
d’observations privées. Les cinq sources et les deux réserves de Freiwald
sont décrites dans `freiwald_sources.json`.

**Prochain test déterminant :** détecter automatiquement la jonction d’un
fronton avec le toit, la retrouver sous deux perspectives réellement
distinctes, et en faire une alternative contrôlée sans annotation.
