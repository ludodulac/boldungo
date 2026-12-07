# Contexte constructif : pente, rail et chant du platelage

Contrôle exécuté sur les cinq originaux épinglés, hors réseau. Les petites
zones de recherche viennent de l'image, pas d'un croquis du propriétaire.
Les segments d'image, les masques de segmentation et les photos ne sont pas
exportés ; [les agrégats](aggregate.json) permettent d'examiner les résultats.

## Rue : une hypothèse de perspective testée, pas une pente mesurée

P2 : deux têtes d'ouverture localement soutenues proposent le point de fuite
d'une direction de façade supposée horizontale. Les deux traces de rive du
toit, absentes de cet ajustement, donnent des écarts de 2,51° et 3,62°. Les deux
fragments candidats de bordure trouvés par LSD et le masque SegFormer déjà
calculé, également réservés, ratent cette direction de 14,61° et 19,08°.
En remplaçant l'ouverture haute par une trace de rive, les écarts de bordure
restent entre 12,70° et 17,80°. Le contrôle négatif qui ne prend que des
hauteurs hautes ne prédit pas la tête de l'ouverture basse (écart 59,70°) :
un point de fuite juste à l'œil n'est pas automatiquement valable. Les rives
ont moins de soutien local que les têtes d'ouverture ; ce sont des tests de
sensibilité.

Une bordure horizontale **parallèle à cette façade** explique donc moins bien
P2 qu'une direction distincte. Mais cette autre direction peut être une pente,
une divergence en plan, une courbure locale ou un autre bord. P1 voit
également un bord dans son image, sans lien géométrique démontré avec P2.
P3–P5 ne donnent pas de comparaison de niveaux avec cette rue. Aucun angle
physique ni changement de niveau n'est établi.

## Terrasse : un retour visible, un angle réel indéterminé

Dans P3, la direction du rail change de 30,09° (couloir d'analyse 9 pixels
de demi-largeur) et le chant, non utilisé par l'ajustement du rail, change de
28,76°. À 12 pixels de demi-largeur : 29,71° et 28,98° ; les quatre traces
passent le contrôle local dans ces deux essais. À 7 pixels, le virage apparent
reste proche mais au moins une trace n'atteint pas le seuil de soutien.
Le raccord entre les deux sommets projetés est à 3,47° puis 1,61° de la
direction médiane de trois montants adjacents, suivis séparément. Cela
renforce la lecture d'un retour cohérent du rail et du chant, sans établir
une verticale du monde ni mesurer l'angle du platelage.

Rail et chant sont un contrôle sur d'autres pixels de la **même** photo, pas
deux observations 3D indépendantes. Les flancs visibles dans P4/P5 n'offrent
pas le contrôle du raccord lui-même. Une terrasse rectangulaire en perspective
et un retour véritablement oblique peuvent produire le même virage apparent ;
on préserve les deux hypothèses sans imposer de platelage tronqué ni de nouvelle
différence de niveau. Le test synthétique matérialise cette ambiguïté sous
deux projections planes distinctes.

## Rejouer

NumPy, Pillow et OpenCV. Fournir l'artefact local P2 contenant
`semantic_labels` issu de `audit_architectural_depth`, au format natif, sans
le copier dans le dépôt. La séquence valide les cinq photos avant l'expérience.

```bash
PYTHONPATH=backend:. python -m scripts.audit_constructive_context \
  --depth-dir /chemin/prive/vers/les/masques --output /tmp/contexte.json
python -m pytest -q -p no:cacheprovider tests/test_constructive_context.py
```
