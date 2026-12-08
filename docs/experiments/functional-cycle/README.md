# Lire les fonctions avant de remplir les volumes

Cycle expérimental depuis `31645e1`. Les fichiers 3D privés, photos, extraits, cartes de profondeur et réponses de la maison ne sont pas dans Git. Nouvelle exécution locale sans cotes du propriétaire. La reconstruction dite autonome **ne consomme que le dossier photographique**, mais la formulation de certaines hypothèses et régions reste guidée par lecture visuelle ; il ne s'agit pas d'une chaîne pixels → maquette entièrement automatique. La maison avait déjà été étudiée : ce n'est pas un test prospectif aveugle sur un bâtiment inconnu.

## Pourquoi les erreurs arrivaient

| Défaut de 31645e1 | Cause | Règle transférable |
|---|---|---|
| Terrasse à pan coupé | Un coude apparent du garde-corps est devenu un sommet de platelage. | Garder deux topologies distinctes ; le bord droit unique se relie directement au mur, tandis qu'un chanfrein ajoute un segment. |
| Porte gauche à deux battants et allège à droite | La même fabrication de baie posait un montant central partout. La base du panneau pouvait rester au-dessus du seuil. | Un accès relie le seuil et la surface d'arrivée. Il ne faut pas affirmer l'allège d'une fenêtre derrière un garde-corps. La porte à un vantail, la porte-fenêtre et la fenêtre produisent des pièces différentes, pas seulement des noms. |
| Bloc voisin géant près de l'escalier | La masse de contexte n'était pas conditionnée à l'appartenance à l'ouvrage. | Un volume hors périmètre, masqué ou inconnu n'est pas une fermeture à construire. Garder la preuve distincte de l'objet de maquette. |
| Risque de boucher un espace ouvert | Une hypothèse de retour plein sous le béton pouvait prendre l'absence de vue pour une preuve. Les sondes courtes testaient seulement la bouche. | Définir les quatre états `solid`, `void`, `occluded`, `unknown`, ainsi que l'intervalle exact testé. Ne pas ajouter de fond aux zones non vues. L'espace sous le bois était déjà libre sur les sondes contrôlées ; cette propriété est préservée. |
| Parapets incomplets et joue haute flottante | L'escalier avait des marches puis une bande inclinée modélisée séparément. Aucun contrôle ne vérifiait le lien au repos ou au sol. | Construire les joues selon les faces visibles, proposer des variantes sur la hauteur du soubassement, vérifier le contact au niveau des marches **et** une voie séparée vers le passage. |
| Poteau trop en retrait | Le poteau était paramétré en fraction fixe de la longueur de façade. | Placer le poteau relativement à l'angle extérieur proposé ; recalculer la poutre et les renforts pour qu'ils aient des contacts. Ne pas prétendre avoir calculé les charges. |

## Expérience sur la maison

- **État photo seule gelé** : P3 montre deux ouvertures dont le seuil est partiellement caché ; un vantail simple à gauche est plausible, la droite reste non tranchée. Le Y est visible, pas son recul exact par rapport au coin. P5 montre deux côtés du départ de la volée basse ; l'étendue de la maçonnerie sous la volée haute est moins lisible. Les trois façades locales et l'orientation à angle droit viennent du cycle précédent ; le rapprochement avec P4/P5 reste conditionnel aux caméras. On conserve une hypothèse de pan coupé en plan et on écarte la masse du voisin ; on ne reconstruit pas un mur au fond du passage masqué.
- **État assisté** : les réponses s'appliquent à une copie de cet état. La porte gauche est confirmée sans modification de sa géométrie ; le seuil de droite devient celui d'une porte-fenêtre. Le bord unique, le poteau vers l'angle et la continuité/descente des joues sont reconstruits. Les limites exactes des pièces, la teinte, les pentes et l'échelle demeurent des hypothèses.
- **Mesure de portée** : sur neuf collections de géométrie, seules façade jardin, escalier et terrasse diffèrent (empreintes triées de sommets transformés et de faces). Les **232** pièces des six autres collections sont identiques, même si le prototype régénère une scène complète en batch. Les maquettes rouvrent sur Blender et passent le contrôle local des pièces fermées : **395** éléments autonome, **387** assistée. Le retour des deux parapets ne prétend pas établir la conformité. Le poteau s'approche du coin : rapport de sa distance au coin normalisée par sa profondeur de terrasse **0,47 → 0,17**, pas une distance réelle.
- **Auto-inspection** : [sondes et résultats](inspection/README.md). C'est un contrôle des premiers objets et profondeurs réellement visibles par un rayon du modèle, comparés à une observation de photo, une réponse ou un témoin géométrique déclaré. Une contradiction est proposée à l'inspection, non réparée en silence. Pour P3, 6/8 rayons conditionnels dégagent le volume et 2/8 touchent le bord du béton dans les trois versions : limite de cadrage/association. Les contrôles ne prouvent pas la forme du fond du passage, l'existence d'une sortie ou l'absence de toute collision.
- **Protocole avant/après** : comparer l'ancien modèle, la version photo seule et la version assistée aux mêmes vues. Le fond non identifiable n'est activé dans aucune nouvelle variante ; les vues gardent des caméras approximatives. Le rapport privé présente la maison entière, les coupes, les vues P4/P5 et le plan de terrasse.

## Questionnement

[Questionnaire local](questionnaire/README.md) : le moteur reçoit des hypothèses issues de la lecture des photos et de la grammaire des objets. Il compare le changement réellement induit par les choix, réduit la liste à trois questions par défaut et peut générer un libellé à partir du type d'incertitude. À la maison, les trois priorités étaient sortie à droite, continuité du parapet et emplacement du Y. La couleur du bois, de faible impact, est filtrée. Le propriétaire répond à des zones ciblées illustrées par extrait photo ou schéma, ou reporte sans promesse de résolution. On garde le journal des réponses par propriété et on calcule les dépendances à reconstruire. L'HTML autonome ne communique pas sur le réseau et exporte un JSON ; il n'importe pas seul des photos ni ne lance Blender dans le navigateur.

## Réplications et calcul multivue

- [Essais publics](public-assemblies/README.md) : entry-P10 et Herz-Jesu-P8. Comparaison à caméras fournies sur photos réservées, avec remplissage faux **introduit volontairement** comme témoin. Enlever le bouchon par la réponse d'un observateur libère 9/9 rayons de circulation sur chaque maquette. Aucun intérieur inconnu n'est reconstruit sur cette base.
- [MapAnything Apache](mapanything/README.md) a été exécuté gratuitement sur CPU, d’abord sur Herz-Jesu-P8 (1,90 px médians sur 467 correspondances distinctes), puis sur P4/P5 en réseau bloqué (4,37 px sur 29 repères). VGGT de recherche donnait 1,52 px avec un autre cadrage interne. Le candidat commercial est reproductible, mais ne remplace pas VGGT sur cette paire et ne lève pas les ambiguïtés fonctionnelles.
- Les signaux locaux hérités de VGGT 504, SAM guidé, MoGe-2 et MASt3R orientent la lecture des faces ; ils ne changent pas le constat de non-fermeture 3D de P3 vers les détails. Les réponses ne sont pas transmises aux estimateurs d'image.

## Reproduire

Depuis la racine du dépôt. Les quatre premiers arguments proviennent d'un dossier local : plan hybride de départ, état photographique gelé, hypothèses et réponses. L'en-tête `functional_state` active la nouvelle géométrie dans l'adaptateur ; retirer cet en-tête conserve l'expérience antérieure.

```sh
export PYTHONPATH=backend
D=docs/experiments/functional-cycle
B=docs/experiments/hybrid-facades
python "$D/replay.py" PLAN.json ETAT.json HYPOTHESES.json REPONSES.json RUN
blender -b -t 3 --python-exit-code 1 --python "$B/build.py" -- RUN/autonomous_plan.json CAMERAS.json AUTO hybride
blender -b -t 3 --python-exit-code 1 --python "$B/build.py" -- RUN/assisted_plan.json CAMERAS.json ASSISTE hybride
blender -b ASSISTE/BOLDUNGO.blend --python-exit-code 1 --python "$D/mesh_manifest.py" -- MANIFESTE.json
python -m pytest --import-mode=prepend -q tests/test_functional_architecture.py tests/test_architectural_questions.py tests/test_functional_inspection.py
```

**Suite expérimentale :** proposer leurs propres zones d'ambiguïté à partir du désaccord de deux estimateurs, tester des observations nouvelles non fournies au modèle et rattacher les questions à un recalcul local par collection plutôt qu'à la régénération du batch complet.
