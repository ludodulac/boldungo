# Grammaire architecturale et reconstruction indépendante · cycle baf0732

Le code réutilisable vit dans `backend/brickhouse/vision/architectural_grammar.py`. Il propose quinze variantes, huit familles, avec rôles, fonctions, hypothèses dimensionnelles, relations et contraintes. Il réutilise `assembly_relations`, `solid_void` et leurs témoins géométriques bornés. Les bandes dimensionnelles sont larges, contextuelles, non normatives, et ne fixent pas l’échelle. Le catalogue n’est pas encore un générateur complet de géométrie à partir de pixels.

## Nouvelle scène de la maison

La géométrie de `reconstruct.py` est construite à neuf : aucune réutilisation de maillages ni lecture des corrections/croquis/cotes du propriétaire. La scène précédente sert ensuite de comparatif ; seules son orientation nominale et ses caméras sont réutilisées pour cadrer les rendus comparés, pas pour déterminer les relations. Les valeurs sont des unités de modèle, pas des mètres acquis. Six collections éditables : enveloppe et baies, toiture, dalle et vides, circulation, terrasse, sol.

- P1 : lecture visuelle de deux rangées de fenêtres et d’un niveau bas distinct. Cadres, retraits et vitrages séparés des pans pleins. P2 : fenêtre haute, grille basse traitée comme translucide plutôt que comme accès, bordure de rue qui remonte en projection ; la pente choisie et la propriété des souches ne sont pas prouvées. Mur non documenté fermé provisoirement, intérieur omis.
- P3 : bois présumé, séparation de la dalle enduite, rive épaisse, lisses, poteau excentré et deux renforts ; pied occulté. Deux contours de platelage sont construits. P4/P5 : enduit continu sur la joue basse et sur le retour près de la terrasse ; bords visibles du vide, fond et accès voisin incertains. Pots, végétation et stockage ne sont pas assimilés à du bâti.
- Round 1 : deux configurations latérales, en L et en U, et une baie frontale. Avec le même échantillonnage latéral, les marches du U interceptent 4 des 12 rayons qui restent libres dans le L. Le L latéral ne révèle pas assez bien le vide en P4 et ses échantillons d’approche ne sont libres que sur 3/9 rayons. La baie frontale est trop large depuis P3.
- Round 2 : retour épais et départs de voiles décalés, sans ajouter de « mesh d’ouverture » ; variante avec volée basse oblique et pan coupé. En P5 cette volée expose trop les marches et affaiblit la grande joue continue.
- Round 3 : volée redressée, contour bois simplifié, parapet raccordé. Dans la scène, 9 rayons d’approche sur 9 sont libres suivant l’axe proposé, 12 rayons sur 12 parcourent les 2 premières unités. Les quatre raccords de niveaux du L et les trois contacts du chemin d’appui bois sont compatibles localement. Ce n’est ni un contrôle complet des circulations, ni une validation photographique, ni une preuve de sortie de l’autre côté. Aucune hypothèse n’écrase `baf0732`.

| Axe | Lecture indépendante (pas de score moyen) |
| --- | --- |
| Aspect global | L avec retour plus lisible que les nouveaux L latéral/U en P4 ; P1 cadrée trop serrée, jardin différent. |
| Proportions | Plusieurs bandes usuelles s’accordent entre elles ; grande incertitude sur échelle, pénétration sous dalle et pente. |
| Identité | Escalier, terrasse bois et palier identifiés par lecture humaine des vues ; matériaux visibles seulement apparents. |
| Orientation | U affaiblit la continuité projetée ; direction exacte de l’entrée dépend trop du calage résiduel. |
| Relations | Raccords locaux au sol/palier/dalle, poteau-poutre-platelage, pas d’audit structural. |
| Vides | Bay construite par disposition des voiles et de la dalle, rayons libres dans le L ; fond/issue réels inconnus. |
| Construction | Pièces éditables ; continuité géométrique locale distincte de capacité portante et des normes. |
| Multivue | P4/P5 aident à exclure des interprétations, pas de validation métrique ; comparaisons P1–P5 au cadrage hérité, non réajusté à chaque variante. |

`results.json` conserve les résultats agrégés sans photos, coordonnées des rayons ni calibrage. Le veto U sur le vide compare uniquement le test latéral et ne chiffre ni les jugements visuels ni les axes restés inconnus. Un contrôle logiciel réussi n’est pas une preuve photographique.

## Automatisation et transfert

`measure.py` exécute les règles d’assemblage, l’écran de proportions et la comparaison par axes. Sur les cinq photos originales en local, sans repères manuels, les outils de vision existants font ressortir 486 segments et 91 jonctions (comptes de propositions, avec faux positifs). Directions candidates, pas poses mesurées. Le lien entre propositions 2D et identité architecturale reste guidé.

Trois nouvelles maisons publiques et douze vues dans [l’essai de transfert](../grammar-public/README.md). Capsules distinctes : détection de traits et appariements vérifiés localement, reconstruction guidée des volumes, contrôle visuel par photo de réserve, et limites. Pas de « cinq photos → 3D automatique » annoncé.

## Reproduction locale

```sh
# Utiliser un fichier local de caméras (même convention que volume-cycle/render_cycle.py,
# contenant p1..p5, entier et plan). Éviter de publier poses, photos ou relevés privés.
for v in l-side l-front u-side l-return l-final; do
  blender -b -t 4 --python docs/experiments/grammar-cycle/reconstruct.py -- cameras.json "/tmp/grammar/$v" "$v"
done
PYTHONPATH=backend python docs/experiments/grammar-cycle/measure.py /tmp/grammar /tmp/results.json
PYTHONPATH=backend python -m pytest -q tests/test_architectural_grammar.py docs/experiments/grammar-cycle/test_grammar_cycle.py
```

`measure.py --photos` prend cinq fichiers locaux dans l’ordre P1–P5 et `--overlay` permet d’enregistrer les annotations uniquement en local. PDF privé et ZIP éditable livrés séparément. Priorité suivante : lier les mêmes surfaces entre deux vues avec des témoins distincts, puis valider le calage à l’aide de repères conservés hors ajustement. Éviter d’optimiser un contour tant que la profondeur de l’accès et le retour ne sont pas distingués.
