# Inspection fonctionnelle à partir de profondeur et d’identité

L’inspection lance des rayons bornés à travers les **maillages évalués** de Blender. Elle peut donc retrouver les identifiants que cachent les aplats d’un rendu et la première surface visible, tout en opérant sur les mêmes solides. Deux modes : un segment défini dans le plan de la maquette ou un rayon de caméra défini par pixel normalisé et intervalle de profondeur. Le second permet un contrôle image à image avec pose commune. Une pose approximative laisse ce contrôle conditionnel. Les objets masqués au rendu sont ignorés par l’adaptateur.

La référence n’est jamais déduite d’un manque de retour. Quatre états sont transmis séparément, indépendamment des collisions du modèle :
- **solide** à la portion effectivement observable ou exigée par l’hypothèse ;
- **vide** sur un intervalle testé et connu libre, pas une simple zone sombre ;
- **occulté** par un objet de premier plan, donc l’arrière n’est pas évalué ;
- **inconnu**, y compris une zone sans correspondance ni preuve de libre visibilité.

Une paroi simulée dans du vide attesté est contradictoire. Une masse simulée dans de l’inconnu est seulement à examiner. Un vitrage peut être un obstacle de circulation même si l’on voit au travers. Les sources (photo, réponse propriétaire, contrôle de maquette) ne sont pas interchangeables et plusieurs points d’une même photo ne comptent pas comme plusieurs vues. Sur une ouverture visible, le rôle de la première surface est comparé aux hypothèses ; les rôles sont des tags du moteur générateur, non une nouvelle classification RGB. Le parapet est testé à plusieurs positions et hauteurs, en coupe et en vue. Un raccord est une distance de frontière à frontière selon une direction entre deux points intérieurs, avec contrôle du sens de traversée. Une mesure de raccord ponctuelle n’est ni une attestation de sécurité ni une garantie de continuité du reste de l’ouvrage.

## Exemple d’entrée

```json
{
  "checks": [
    {
      "id": "under_deck",
      "kind": "void",
      "rays": [
        {"start": [0,0,1], "end": [2,0,1], "state": "void", "source": "coupe-A", "source_kind": "geometry"},
        {"start": [0,1,1], "end": [2,1,1], "state": "occluded", "source": "P4", "source_kind": "photo"}
      ]
    }
  ]
}
```

Pour un pixel, fournir dans le document une clé `cameras` suivant le format de `hybrid-facades/cameras.py`, puis substituer à `start` / `end` les champs `camera`, `uv` (0..1, origine en haut à gauche) et `range` (intervalle fini, distances à partir du centre). Pour un rapprochement purement visuel, prendre plusieurs vues non utilisées pour régler le changement, ne pas qualifier d’indépendants des recadrages d’une même photo. Nommer les deux objets dans l’ordre pour `joint`, nommer les catégories acceptables via `roles` pour `opening` et éventuellement `parapet` ; attribut des objets `functional_role`. Les identifiants de `mass` sont facultatifs : lorsqu’ils sont imposés, une autre pièce au premier plan empêche un diagnostic sur la masse visée.

```sh
blender -b model.blend --python-exit-code 1 \
  --python docs/experiments/functional-cycle/inspection/inspect_blender.py -- observations.json review.json
blender -b --python-exit-code 1 \
  --python docs/experiments/functional-cycle/inspection/validate_blender.py
pytest -q tests/test_functional_inspection.py
```

Le test Blender construit des solides réels (dont un transformé, un masqué et un nouveau contact), trace un pixel de caméra, puis contrôle que la variante éditée ne bouche plus le vide, que la porte a le rôle demandé, que le parapet a été prolongé et que le raccord a été rétabli. La zone occultée et le raccord dont l’ancre n’est pas intérieure restent explicitement indécidables.

## Comparaison des trois maquettes

Les mêmes sondes sont passées dans les trois maillages avec le même cadrage. Les réponses du propriétaire fixent les attentes lors de cette **évaluation**, et non la construction de la variante autonome. Les preuves locales ne forcent pas les zones adjacentes à être pleines ou vides.

| Contrôle | 31645e1 | Autonome | Assistée |
| --- | ---: | ---: | ---: |
| Échantillons du vantail gauche simple | 0/4 | 4/4 | 4/4 |
| Échantillons de la porte-fenêtre droite | 0/4 | 4 indéterminés | 4/4 |
| Parapet intérieur de la volée basse | 0/3 | 3/3 | 3/3 |
| Maçonnerie sous la volée haute jusqu’au sol | 0/12 | 0/12 | 12/12 |
| Contact local joue haute / sol | 0/1 | 0/1 | 1/1 |
| Contact haut entre garde-corps et palier | 1/1 | 1/1 | 1/1 |
| Impacts sur la masse voisine hors-sujet | 6 | 0 | 0 |
| Dégagement testé sous le platelage (coupe) | 15/15 | 15/15 | 15/15 |
| Dégagement au niveau du bois (photo P3 conditionnelle) | 6/8 | 6/8 | 6/8 |

Deux rayons conditionnels P3 rasent une joue du palier béton dans les trois versions : la pose ou l’association de pixels reste à reprendre. Une zone masquée, une zone inconnue au bord du bois et les trois sondes du fond de l’ouverture sous le **béton** ne sont pas déclarées vides. Enlever une fermeture supposée ne prouve ni la profondeur réelle ni une sortie. Les tests de porte comparent les rôles reconstruits et donnés en référence ; les quatre impacts ne sont pas quatre identifications indépendantes. Les cotes, poses et images privées ne sont pas incluses. Voir les [agrégats](house-aggregate.json).
