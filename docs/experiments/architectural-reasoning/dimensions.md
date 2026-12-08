# Diagnostiquer des dimensions contradictoires

`brickhouse.vision.dimension_hypotheses.inspect_dimensions` distingue trois
observations qui ne se remplacent pas :

1. **Indication dimensionnelle d'une famille.** Une porte identifiée, la
   hauteur d'un garde-corps et un ensemble de marches peuvent chacun fournir
   une plage plausible, donnée la longueur dans la scène. Plusieurs fenêtres
   similaires ne deviennent pas autant d'étalons indépendants. Hauteur,
   giron et pas d'une même volée sont des contraintes conjointes, y compris
   lorsque le nombre de marches est une hypothèse. Une limite réglementaire
   n'est pas une valeur typique du bâtiment observé.
2. **Proportion relative.** Deux longueurs sur une même façade, correctement
   rectifiée, peuvent rejeter une proportion sans rien dire de l'échelle
   globale. Les axes différents nécessitent une correction d'aspect et
   des plans différents ne doivent pas hériter de la rectification. Avec
   caméra vérifiée, comparer des longueurs projetées en pixels et non un
   segment image à une longueur 3D. Une photo oblique, un seuil caché ou des
   volumes à des profondeurs différentes n'expliquent pas directement un
   écart de dimensions.
3. **Sensibilité à la caméra.** Rejouer les mêmes pièces avec plusieurs
   poses plausibles et garder une vue ou des témoins à part. Si le signe
   change, ne pas promouvoir la variante sur ce contrôle. Un écart qui
   se maintient mérite une enquête géométrique ou une autre caméra,
   il ne prouve pas automatiquement la géométrie réelle.

Le diagnostic retourne les ancrages écartés et les raisons, les intervalles
par famille, les contradictions inter-familles et au sein d'un assemblage,
les mesures/contrôles à réexaminer. Il ne rend ni échelle centrale ni
autorisation de changer la géométrie. Un recouvrement ne constitue pas une
mesure. La provenance reste une déclaration de l'appelant, à conserver
et à contrôler; les données déclarées comme cotes du propriétaire n'entrent
pas dans la reconstruction.

## Relectures photographiques

- **Maison privée, anciens essais.** Rejeu de six révisions des ouvrages à
  géométrie inchangée pour chaque pose. Un premier scénario ne présente
  pas de recoupement entre la hauteur et le giron des marches. Un autre
  est cohérent en interne mais incompatible avec la plage plausible de la
  porte de rue. Deux variantes différentes s'accordent avec les trois
  familles, ce qui ne permet pas de trancher le nombre de marches.
  Les mêmes rapports extraits des photos et rendus réagissent différemment
  aux perturbations de pose: certaines améliorations visibles nominalement
  se transforment en régressions. La porte sous masquage n'est pas utilisée
  comme étalon.
- **Maison privée, dimensions des nouveaux essais.** Le scénario de volée
  courte et celui de base recoupent tous deux les intervalles des trois
  familles, alors que rehausser le garde-corps bois rend sa plage
  incompatible avec celle de la porte clairement visible. Trois causes
  possibles restent distinctes : une géométrie de garde-corps à revoir,
  une plage plausible inapplicable à cet ouvrage ou une position de
  référence à revérifier. Aucun essai n'est rescalé. Les valeurs privées et
  repères photo détaillés ne sont pas inclus dans le dépôt.
- **Vanna Venturi, façade P1.** Lecture manuelle du cadre vitré gauche
  (108 px) et du bandeau vitré droit (51 px), sur la photo publique
  gelée 960 × 640. Rectification exploratoire par les quatre coins
  du rectangle de façade extérieur : rapport vertical 2,06.
  En déplaçant verticalement chaque coin de −6 à +6 px
  (81 combinaisons), le rapport varie de 1,82 à 2,34 ; dans le premier
  croquis guidé, il est de 2,46. Mesurer à nouveau le bandeau si
  l'aspect de la façade est reproduit : la projection n'est pas vérifiée
  et la petite erreur de bord de fenêtre change le résultat. Le
  rapport renfoncement central / vitrage gauche est moins contraignant,
  1,31 dans la rectification exploratoire contre 1,37 dans le croquis.
  Le renfoncement est une bouche et pas une porte ; il ne devient pas un étalon
  de hauteur de porte. Ces comparaisons ne sont pas des évaluations
  indépendantes: la reconstruction guidée voit déjà ces photos.

## Exemple d'appel

```python
from brickhouse.vision.dimension_hypotheses import Anchor, inspect_dimensions

diagnostic = inspect_dimensions([
    Anchor("entry", "door", 1.4, (1.85, 2.2), "visible exterior opening",
           view="P1", plane="front", axis="vertical"),
    Anchor("riser", "stair", .12, (.15, .22), "candidate geometry",
           joint="flight"),
    Anchor("going", "stair", .21, (.22, .30), "candidate geometry",
           joint="flight"),
])
assert diagnostic["metrics_verified"] is False
assert diagnostic["nominal_geometry_unchanged"]
```

Valeurs d'exemple arbitraires. Ni diagnostic de conformité, ni recommandation
pour construire un escalier ou poser un garde-corps.
