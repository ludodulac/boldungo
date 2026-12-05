# Reconstruction photo : inspection et expérimentation

## Point de départ et périmètre

La branche a été relue de `f583d4a` à `7485b13` : correction d'une cote de référence, règles de provenance dans les deux prompts, puis premiers tests déterministes (dimensions, positions d'ouverture, identifiants, montées et liaisons). Aucun code ne transforme actuellement cinq photos brutes en une scène certifiée. Deux formats restent **distincts** :

| Niveau | Moteurs existants conservés et réutilisés |
| --- | --- |
| Observations et corrections | `survey/validation.py`, `multiview_identity.py`, `roof_guard.py`, `stair_topology.py`, `correction_eligibility.py`, `correction.py`, `correction_reaudit.py`. Le Survey reste l'autorité des faits, des relations et de l'incertitude. |
| Scène architecturale v0.2 | `scene/spatial_analysis.py` (enveloppes et relations), `physical_support.py` (contacts et support), `stair_spatial.py` (volées et jonctions), `roof_geometry.py` (pentes et appuis), `fidelity_validation.py` et ses contrôles spécialisés. Le rapport les appelle sur la scène existante, sans LEGO. |
| Scene V2 expérimentale | Le validateur expérimental initial reste la base. L'inspecteur ajoute les intersections d'ouvertures, niveaux et dalles, les plateformes sans appui ou détachées du mur, la vérification des raccords d'escaliers en plan et en hauteur et le contrôle de toiture avec des pignons documentés. Les contrôles reçoivent des cotes ou hypothèses déclarées, jamais des mesures inventées. |
| LEGO en aval | Les contrôles de catalogue, emprise et support du projet (`bricks/physical_assembly.py` et `lego_geometry_engine`) ne valident pas la fidélité de la maison. Un diagnostic de préflight est corrigé sans modifier la construction LEGO. |

Un profil de sol sans altitudes est désormais traité comme une donnée inconnue, pas comme un nombre. Cela débloque la confrontation de la scène v0.2 de référence avec le Survey, sans effacer ses écarts.

## Boucle et preuves

La boucle génère une copie candidate, inspecte, propose des changements bornés, reconstruit le maillage de contrôle avec les mêmes caméras et n'accepte un changement que si le défaut ciblé disparaît et qu'aucun problème nouveau ne se manifeste. Les valeurs d'origine et les empreintes des candidats sont conservées dans le rapport. La seule règle automatique activée est pour l'instant la correction d'une **hauteur totale d'escalier déclarée dérivée** si ses deux extrémités et le produit nombre de marches × hauteur contredisent la valeur dérivée mais concordent entre eux. Rien n'est corrigé sur une valeur observée ou donnée. On ne déplace ni support, ni mur, ni pignon pour faire disparaître un défaut.

Le moteur visuel compare chaque PNG et les étiquettes/profondeurs géométriques avec un rendu frais de la même scène. Il distingue occultation et absence de rendu, détecte les révisions mélangées et les images modifiées. Le rendu de contrôle est volontairement partiel (par exemple, il ne dessine pas les volées d'escalier, les garde-corps ou la structure des supports) ; ses omissions apparaissent dans le rapport, même après correction. La revue multimodale facultative reçoit les images et les mesures de rendu ; elle a été testée avec un fournisseur simulé. Ses observations sont consultatives, jamais une preuve ni une autorisation de changer une cote. Aucun appel externe n'est nécessaire pour les expériences.

### Résultats mesurés

| Bâtiment fictif | Contradictions avant → après | Inconnues restantes | Contrôle du maillage |
| --- | --- | --- | --- |
| 6 × 8 m | 1 → 0 | 8 | 5 vues concordantes, empreinte inchangée |
| 11 × 4 m | 1 → 0 | 8 | 5 vues concordantes, empreinte inchangée |
| 3,8 × 12 m | 3 → 2 | 6 | 5 vues concordantes, empreinte inchangée |

Le troisième cas conserve explicitement la plateforme flottante et le décalage entre plateforme et façade. Le test d'introduction d'une nouvelle anomalie visuelle force le rejet du candidat. Une enveloppe qui touche une autre enveloppe ne constitue pas une preuve de capacité structurelle.

Sur la **scène existante tirée de la maison de référence**, les moteurs v0.2 trouvent 7 contacts ou supports géométriques prouvés et 2 non résolus, 2 couloirs d'escalier, 1 contact d'extrémité, 1 jonction, et 1 géométrie de toit à deux pans calculable. Les 5 enveloppes axis-alignées ne se recouvrent pas en volume, ce qui ne certifie pas l'absence de toute collision. La comparaison Survey → Scene conserve 6 écarts : 1 relation certaine divergente, 1 plateforme pas réconciliée avec le Survey, 3 connexions certaines non vérifiables et 1 écart au sol non vérifiable.

La [comparaison avec les cinq originaux](architecture-photo-comparison.md) produit cinq vues non LEGO d'une scène unique : 19 maillages, 210 triangles par vue et une seule empreinte calculée sur la géométrie, malgré des points de vue différents. Les photos 3/4 montrent notamment un garde-corps qui manque au rendu et des marches représentées seulement par des volumes inclinés ; la photo 5 montre aussi le complexe escalier/palier et ne correspond pas à un arrière orthogonal. Ces écarts sont visibles, sans déduire une pente de toiture ou un déplacement chiffré sans calibration. La largeur côté modèle est de 7,20 m contre la référence séparée de 9,30 m : écart de 2,10 m, sans redimensionnement caché.

## Reproduire sans modifier le modèle source

```sh
python -m pip install -e '.[dev]'
python -m pip install -e './lego_geometry_engine[dev]'
python -m pytest -q tests/test_photo_scene_v2_validation.py tests/test_photo_scene_v2_inspection.py tests/test_render_inspection.py
PYTHONPATH=backend python scripts/benchmark_photo_inspection.py --visual-output /tmp/boldungo-synthetic-views
PYTHONPATH=backend python scripts/audit_architecture_reference.py \
  frontend/benchmarks/real-house-5/materialized-scene-v0.2.json \
  frontend/benchmarks/real-house-5/scene-source-survey-v0.1.json
python -m brickhouse.photo_scene_v2_loop scene.json --manifest manifest.json \
  --output /tmp/boldungo-loop.json --visual-output /tmp/boldungo-loop-views
```

Ouvrir la comparaison interactive en servant `frontend/` localement : instructions et test WebGL dans la [notice du comparateur](architecture-photo-comparison.md). Pas de mise en ligne.

## Prochaine mission

Avant une correction automatique de la maison : annoter des points communs identifiables (angles de façade, arêtes de toit, seuils et jonctions de paliers), vérifier les correspondances dans plusieurs photos, estimer les poses optiques et isoler les zones cachées. Mesurer ensuite des résidus sur des points qui n'ont pas servi à régler les caméras. L'écart de largeur et les deux incohérences du Survey sont les premiers candidats à instruire, pas à masquer. Évaluer toute nouvelle règle sur plusieurs bâtiments tenus à l'écart de son développement.

## Recette de la branche

- Point de départ `7485b13` : 1 806 tests réussis, 9 en échec. La recette a distingué le contrat de connexion des briques, les contrôles du visualiseur et les prérequis Chromium.
- Après modifications : **1 840 tests réussis** (dont les deux tests WebGL du comparateur), **2 anciens tests mobiles exclus** de cette exécution. Le binaire Chromium attendu par ces deux tests n'était pas disponible ; un essai borné avec le navigateur de remplacement n'a pas terminé. Ils ne sont pas déclarés validés. Le test Chromium historique BH-149 a passé avec le navigateur disponible.
- Suite autonome LEGO : **26 réussis, 2 ignorés**. Vérification JavaScript des modules modifiés et `git diff --check` : OK. `main` et la production sont inchangés.
