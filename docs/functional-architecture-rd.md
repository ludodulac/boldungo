# Raisonnement architectural fonctionnel : première boucle contrôlée

## Ce qui a changé

Le catalogue générique couvre trois familles, dix usages concurrents et vingt-quatre indices. Il réutilise les questions de Survey, la visibilité par photo du workspace multivue, et, à titre facultatif, les priors statistiques français déjà présents. Un prior n'est jamais une mesure. Les contrôles fonctionnels déclinent la géométrie existante en relations concrètes : un seuil accessible, l'origine et l'arrivée d'un escalier, la jonction d'une volée, l'accès à une surface portée, etc. Les moteurs anciens ne sont ni remplacés ni contournés.

Pour chaque objet documenté, le moteur :

1. Garde des alternatives explicites, par exemple fenêtre, coffret, ventilation et porte pour un même rectangle.
2. Exige une évaluation de visibilité par photographie. Seuls les indices déclarés directement observés et visibles votent ; la même caractéristique vue trois fois ne pèse pas trois fois. Une occlusion, une vue manquante ou une inférence n'élimine aucun rôle.
3. Distingue les indices contradictoires et sélectionne, si le classement le permet, une hypothèse **provisoire** ; une égalité ou une absence d'indice donne un résultat indéterminé, jamais une fenêtre par défaut. Les scores ne sont pas des probabilités.
4. Retourne les relations et mesures à établir, des questions classées par impact puis réparties entre les objets et les vérifications de la scène, chacune « satisfaite dans le modèle », « contredite » ou « inconnue ». Un contact mur/dalle ne prouve pas qu'un mur reprend la charge. L'ancien Survey n'est pas réécrit.
5. Conserve les mêmes indices et rôles pendant la reconstruction et bloque une réparation si elle crée un nouveau défaut. Avec un dossier fonctionnel, la seule réparation automatique autorisée est encore le calcul d'une montée totale **déjà déclarée dérivée** pour un objet que les indices soutiennent comme escalier. Elle n'est pas appliquée à une rampe plausible, à un cas non résolu ni au résultat brut du fournisseur multimodal.

Les prompts des deux fournisseurs photo reçoivent les mêmes règles et le catalogue, sans autre appel automatique ni modification de leur schéma existant. Le point d'entrée explicite `vision.functional_photo_review.investigate_functions` peut aussi obtenir, avec un client configuré et des images dont l'envoi est autorisé, un dossier de propositions à passer en revue. Dans cette expérience, le fournisseur a été **simulé**. Aucun original n'a été transmis à une API externe. Les annotations réelles ont été établies par inspection directe des cinq fichiers.

## Expériences et limites

- **Dix cas synthétiques discriminants** : les mêmes types de contours conduisent à quatre rôles possibles pour une baie, trois pour une circulation, et à des usages distincts de terrasse, balcon ou palier quand l'accès ou le porte-à-faux est effectivement documenté. Un appui isolé laisse la terrasse, le balcon et le palier à égalité. Les tests font aussi varier l'occultation et la répétition des indices.
- **Réparation contrôlée** : une montée fictive incohérente de 1,37 m est ramenée à 1 m quand les extrémités, marches et rôle concordent. Les mêmes données numériques ne changent pas si la fonction est une rampe, inconnue, ou issue d'une proposition visuelle non revue. Les contraintes de départ et de protection latérale non renseignées restent ouvertes.
- **Cinq originales, cinq objets candidats annotés** : 25 évaluations de visibilité, 13 indices, dont 3 observés, 6 inférés et 4 inconnus. Le moteur retient l'escalier à titre provisoire, pas les deux baies ni les deux plateformes. Sur la scène existante, les liens Survey → Scene identifient deux volées, une jonction avec changement de direction et un contact modélisé avec le palier maçonné. Le nombre de marches, le vrai profil du palier au virage, la continuité des protections et la métrique photo ne sont pas certifiés. Voir [le protocole et les observations](real-house-5-functional-evidence.md).
- Le modèle v0.2 réel est inspecté seulement en lecture, via ses propres relations explicites : pas de conversion destructive en V2. La reconstruction photo brute, la calibration et la correction géométrique des surfaces manquantes ne sont pas revendiquées. Pas de calcul de structure ni de contrôle réglementaire.

## Reproduire sur la branche

```sh
python -m pip install -e '.[dev]'
python -m pytest -q tests/test_functional*.py tests/test_real_house_functional_evidence.py
PYTHONPATH=backend python scripts/audit_architecture_reference.py \
  frontend/benchmarks/real-house-5/materialized-scene-v0.2.json \
  frontend/benchmarks/real-house-5/scene-source-survey-v0.1.json \
  --functional-evidence tests/fixtures/real-house-5-functional-evidence.json
python -m brickhouse.photo_scene_v2_loop scene.json --manifest manifest.json \
  --functional-evidence dossier.json --output /tmp/scene-fonctionnelle.json \
  --visual-output /tmp/scene-fonctionnelle-vues
```

Le dossier exige la provenance `curated`, `synthetic` ou `model_proposed`. Sa structure s'appuie sur le [dossier de référence](../tests/fixtures/real-house-5-functional-evidence.json) ; le nombre de photos est configurable. Une famille hors catalogue est déclarée inconnue. Trous de couverture prioritaires : toiture et pignon, poteaux et murs porteurs, rampes dessinées réellement, et variantes de visée pour différencier une baie obturée d'une grille. La prochaine expérience doit annoter des jonctions communes et comparer des hypothèses contre des vues qui n'ont pas servi à les choisir, en conservant la calibration comme prérequis des corrections métriques.

Aucune fusion ni aucun déploiement.

## Vérification de la branche

- Suite de régression de la version intégrée : **1 877 tests réussis**, deux anciens tests mobiles exclus comme lors de la recette précédente. La comparaison WebGL des cinq photos a été exécutée.
- Après l'ajustement du choix des questions (répartition entre objets à impact égal) : **79 tests ciblés réussis**, incluant raisonnement, lecture canonique, vision et boucle V2.
- Exécution du CLI V2 avec contrôles d'image : cinq vues cohérentes dans chacun des deux essais, en conservant la même empreinte du maillage de contrôle. Cas escalier : 1,37 → 1 m, correction acceptée. Cas rampe : valeur conservée à 1,37 m, correction refusée. Le proxy de contrôle ne dessine pas toutes les volées : ce résultat vérifie l'absence de régression dans ce qu'il représente, pas la fidélité des marches.
