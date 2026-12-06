# Jonctions fonctionnelles et pignon de la maison réelle

Suite du commit `4ab51ae`. Expérience sans fusion dans main, sans déploiement
et sans modification des photos ni de la scène de référence.

## 1. Chercher : du trait à l'hypothèse architecturale

Le détecteur de segments conserve les **deux segments qui expliquent chaque
intersection**, ainsi que le point mesuré. Les croisements sans raccord à
une extrémité sont rejetés, et le rapprochement de points proches ne perd
pas les différentes paires. Le chargement accepte les deux formats de
sortie OpenCV 4/5. Un angle minimal plus faible est exploré parce qu'un
faîtage peu incliné peut donner un sommet visuellement ouvert.

Les cinq originaux vérifiés par empreinte ont produit 30, 16, 25, 13 et 12
jonctions candidates. Ces points comprennent du bruit ; ils ne sont pas un
décompte de jonctions architecturales. Le banc réel fournit des **zones
approximatives et rôles prévus**, relus sur les images, sans donner le
point précis. L'algorithme recherche ce point et vérifie l'orientation
des deux bras. Par exemple, un angle de baie, une extrémité de rive et un
support peuvent tous ressembler à un L : le volume hôte, le plan et les
relations déterminent la fonction envisagée. Les deux bras du faîtage
doivent partir de part et d'autre du sommet et descendre en image.

## 2. Réinspecter : les deux coins d'une même fenêtre

La première sélection trouvait huit points sur neuf. Dans la vue 4, les
deux intersections près du coin supérieur de la baie étaient trop proches
en score. La seconde passe retrouve le coin en imposant **le même segment
de linteau que l'autre coin**, déjà repéré dans cette vue. Elle retient
le couple compatible, alors que le point concurrent est plus près de la
zone de recherche. C'est l'exemple concret où une relation architecturale
améliore la sélection par rapport à la distance seule.

Après cette reprise, le moteur sémantique existant propose trois
correspondances entre les vues 4 et 5 : les deux coins hauts de la même
fenêtre et l'extrémité de la rive au-dessus du mur. Elles sont
**plausibles** et du voisinage du même plan, pas des points indépendants
de calibration. Aucun résultat n'est converti en piste 3D certifiée ;
l'identité des jonctions sous la terrasse reste non résolue.

## 3. Tenter une correction de pente, puis la refuser

En vue 1, le faîtage et ses deux raccords au mur sont repérés. Le test
extrapole la rectification de façade préexistante et compare les deux
pentes séparément, sans utiliser un pan dans le calcul de l'autre.
Ordres de grandeur : **16,5° et 8,0°**, écart **8,5°**, au-delà du
seuil fermé de 4°. Ce n'est pas la preuve d'une toiture asymétrique :
le débord, les profondeurs des arêtes et la rectification approximative
peuvent expliquer une partie de l'écart. On conserve donc les **17°
déjà inférés**. Il n'y a ni nouveau réglage de la largeur (écart 7,20 m
contre 9,30 m), ni redimensionnement.

## 4. Construire, inspecter et corriger le raccord visible

La façade réelle monte sous les deux pans, mais le rendu historique
arrêtait le mur sous le triangle du pignon. En mode expérimental
`roofJunction=1`, le visualiseur ajoute les deux faces triangulaires
et synchronise la logique de débord avec la géométrie Python existante :
la pente passe par le haut des murs et le bord extérieur du toit
descend avec le débord. Une première inspection a montré que le triangle
arrière transparaissait dans la façade, à cause de l'opacité héritée.
Seuls les murs hôtes du nouveau raccord sont rendus opaques dans cet aperçu.
La scène source est inchangée. Aucun nouveau détail de cheminée, de
support ou d'escalier n'est inventé.

Le test WebGL compare de face et de biais, à position et cible identiques.
Il vérifie les empreintes des sources et des géométries, les deux triangles
supplémentaires et l'égalité numérique avec les trois altitudes de la
géométrie de toit côté Python. Cela valide le raccord **dans le modèle**,
pas la pente réelle ni ses dimensions terrain.

## Reproduire et poursuivre

```sh
python -m scripts.benchmark_functional_junctions --output /tmp/boldungo-jonctions.json
BOLDUNGO_CHROMIUM=/chemin/chromium \
BOLDUNGO_THREE_JS_DIR=/chemin/three-0.185.0/package \
BOLDUNGO_LANDMARK_ARTIFACTS=/tmp/boldungo-rendus \
python -m pytest -q tests/test_functional_junctions.py tests/frontend/test_structural_landmark_preview.py
python -m http.server 8000 --directory frontend
```

Ouvrir ensuite
`http://localhost:8000/architecture-photo-comparison.html?roofJunction=1`
pour l'aperçu ; retirer le paramètre pour le modèle historique. Le banc
local a utilisé OpenCV 5.1.0, l'export des rendus utilise Chromium et
Three.js locaux. Aucun service d'analyse externe n'a reçu de photo.

Suite utile : reconnaître les points **sur deux plans ou plus** dans
les vues latérales, notamment sur la joue du palier et sur la terrasse
bois (rive, attaches et pieds de poteaux). Garder un objet complet hors
ajustement, puis réinspecter son écart. La géométrie du coude de
l'escalier et le fragment de terrasse déconnecté restent ouverts.
