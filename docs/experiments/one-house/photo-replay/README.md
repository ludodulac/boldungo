# Bliesgau — rejouer la compréhension sans les dessins

Le bâtiment (Roman Morschett, 2022) est désormais connu de l'équipe.
Ce test de fonctions n'est **ni aveugle au niveau de l'enquête humaine,
ni une preuve de généralisation**. Les dessins ont fourni des contre-exemples
pour définir les questions, pas les mesures du générateur de ce cycle.
Les [originaux de Rory Gardiner](https://www.archdaily.com/1019811/bliesgau-house-roman-morschett)
sont référencés par URL et empreinte, pas copiés dans les livrables.

| Erreur | Indice retrouvé | Raisonnement et contrôle réutilisable |
|---|---|---|
| Galerie surélevée par rapport au plancher haut | G13, arête du platelage près du seuil | Vérifier les extrémités d'un même contact local, pas deux lignes sur toute l'image. Le rapprochement annoté est compatible (1 px) ; le détecteur brut ne valide pas les petits segments. |
| Salon placé du mauvais côté du dénivelé | G15, trois nez et plancher au-dessus du salon | Identifier le parcours et l'ordre des surfaces avant d'estimer des hauteurs. La direction est lue à l'œil, les hauteurs sont conditionnelles à une porte unitaire et à une fourchette de contremarche. |
| Escalier monté vers le mur | G01, les nez se décalent le long de la façade | Trier les projections le long de l'axe du passage et vérifier la répétition des montées. Sur trois nez annotés, 19,25 px d'écart longitudinal et 9,25 px de hausse projetée ; **ni nombre de marches total ni dimensions vérifiés**. |
| Terrasse basse trop alignée, raccord au salon supposé | G01/G09, retour et platelage descendant ; G15, baie vers extérieur | Séparer la dalle et l'enveloppe, puis demander un témoin au seuil. Le contact précis est mal visible ; terrasse et salon sont mis à niveau **à titre d'hypothèse**. |
| Supports / soubassement mal lus | G09 tête de poteau et poutre ; G11/G12 béton sous le plancher, herbe devant le pied | Contrôler une tête de poteau localement (2 px entre points annotés) et ne pas identifier le contact enterré. Présence et retrait du fond sous galerie approximatifs. |
| Décroché de rive interprété comme changement de pente | G08/G11/G12, faîtage partiel, deux débords de longueur différente | Comparer des pentes en sections transversales recalées, jamais des diagonales en pixels de vues différentes. Ici pas de profils recalés : pente commune **par hypothèse**, test inconnu. |
| Abri trop peu reculé / fermé | G08, fond sombre, poteaux intermédiaires et espace visible à l'avant | Proposer un volume vide borné entre poteaux et paroi de fond, ne pas extruder l'ombre comme un mur. Profondeur non mesurée. |
| Terrain et rue mal positionnés | G06/G11, seuil au milieu d'un talus partiellement masqué | Séparer niveau de sol local et niveau de rue ; aucune cote commune, donc raccords non validés. |

## Expérience et résultats

1. **JPEG seuls** : 2 769 segments d'au moins 18 px sont détectés sur les
   13 vues. Ils n'identifient pas les ouvrages. Le moteur s'abstient de
   construire. Aucun plan, maquette ou fichier de calibration en entrée.
2. **JPEG + repères structurés lus à l'œil dans les JPEG** : compilation
   neuve en six états. Le fichier observations.json sépare traces et
   hypothèses morphologiques (incluant des bornes larges non probabilistes).
   Le moteur mesure les joints, contrôle la régularité des marches visibles
   et exporte la scène. Les parties restent éditables.
3. **Après gel** : post_freeze.py exige l'empreinte de la scène, puis compare
   ses faces aux [coupes du concepteur](https://www.swiss-arc.ch/de/projekt/wohnhaus-im-bliesgau/13190380#download).
   Trois comparaisons compatibles (dont l'accord bas terrasse/salon déjà
   supposé), deux inconnues, rue et terrain. Dans la coupe C1 l'écart de
   niveau salon/haut est −4,06 % de la portée de toiture dans la maquette
   et −4,32 % dans le dessin. Proximité conditionnelle aux hypothèses,
   ni mesure réelle ni validation de la reconstruction.
4. **Images** : inspection de deux cycles de rendu. Le premier laissait
   voir sous de larges zones de galerie ; le second a un soubassement
   en retrait et ferme le petit jour au raccord de la dernière marche.
   Deux vues proches sont composées à l'œil. L'essai de calage G08 sur
   six repères a atteint la borne de hauteur (7,53 px RMS d'ajustement,
   repères de toiture réservés 11,29 et 85,60 px). Il n'est pas utilisé
   comme meilleure caméra ; ni drainage, ni cote, ni profondeur validée.

### Échelle et contrôles

Le moteur n'applique pas une taille typique à une baie dont la fonction
n'est pas certaine. Le seul repère admissible est l'unité porte, une
hypothèse bornée 1,90–2,20 m. Les nez vus en perspective et la lisse sur
un plan différent ne votent pas. Pas d'intersection de deux familles sur
métrique observée, donc **pas d'échelle**. Les contrôles indépendants
incluent mauvais plan, joint éloigné, occlusion, séquence cassée, famille
dupliquée, contradiction de tailles et profil de toiture non recalé.

## Reproduire sans le plan

Les JPEGs seulement dans un dossier dédié photos/ (voir ../sources.json).
Le générateur ne charge aucun ancien modèle même dans le dépôt :

    lab=docs/experiments/one-house/photo-replay
    export PYTHONPATH=backend
    python "$lab/rebuild.py" photos /tmp/Bliesgau/Raw
    python "$lab/rebuild.py" photos /tmp/Bliesgau/Guided --photo-guide "$lab/observations.json"
    python "$lab/camera_and_render.py" /tmp/Bliesgau/Guided
    blender -b --python docs/experiments/whole-house/render_models.py -- /tmp/Bliesgau
    blender -b --python "$lab/camera_and_render.py" -- /tmp/Bliesgau/Guided
    python -m pytest -q --import-mode=prepend "$lab/test_photo_continuity.py" docs/experiments/one-house/section-review/test_section_review.py

Le contrôle des coupes est une commande distincte, jamais importée par
rebuild.py. Le constructeur est un banc expérimental, pas un service de
génération automatique d'habitations à partir des pixels.
