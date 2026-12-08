# Contrôle public : portique et porche

Deux secteurs bâtis publics de [l’EPFL](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html), **entry-P10** et **Herz-Jesu-P8** (Strecha et al., CVPR 2008). Les façades et leurs poses hybrides sont celles du benchmark `hybrid-public-assembly` (caméras officielles fournies). Pas de revendication de bâtiment entier, de reconnaissance autonome ou de licence commerciale du jeu de données.

- Les vues d’analyse 0000 / 0007 (entry) et 0002 / 0006 (Herz) montrent des indices différents : seuil atteignable entre les colonnes pour le portique, arc devant des vantaux et emmarchement qui traverse le premier plan pour le porche. La lumière basse ne constitue pas un indice de maçonnerie. Le moteur conserve initialement `unknown`; une abstention ne change rien.
- Les deux choix sont proposés par le questionnaire générique. L’expérimentateur rejoue le choix « espace libre jusqu’à la porte » d’après ces vues ; il n’y a pas de vrai propriétaire consulté. Le formulaire ne modifie que l’objet local. Les colonnes, vantaux et murs existants restent en place. Le modèle « rempli » est un contrôle négatif volontaire (une boîte un peu devant la limite), **pas** le comportement normal du moteur lorsque l’observation est inconnue. La variante résolue supprime uniquement cette fausse fermeture.
- L’inspecteur géométrique est exécuté sur les deux scènes Blender : 9/9 rayons de courte portée bloqués par chaque fermeture inventée ; 9/9 dégagés dans les scènes corrigées. Les emprises testées s’arrêtent avant le vrai vantail ; un rayon distinct au-delà de celui-ci reste **inconnu** dans les quatre scènes. Les objets sont toujours éditables individuellement.
- Contrôle dans deux vues réservées par cas : 0004 et 0003 pour entry, 0004 et 0005 pour Herz. Les coordonnées projetées sont filtrées par une région de porte marquée directement sur l’image, sans ajuster l’objet pour les faire rentrer. Entry conserve **6/9 par vue**, car trois points débordent à droite ; Herz conserve **9/9 par vue**. Dans ces sous-ensembles, **0→12** rayons château et **0→18** église atteignent la vraie porte modélisée après retrait du bloc. Cela montre un effet local consistant, pas une précision de pose ni une mesure absolue de profondeur. Les deux photos par cas ne jouent pas le rôle de capteurs de profondeur indépendants. La paroi intérieure et les détails ouvrants ne sont pas connus.

## Reproduire

Depuis la racine du dépôt, disposer des entrées EPFL conformément au benchmark public précédent. La commande `layout.py` produit le plan et les photos redimensionnées en local ; le replay n’ajuste pas les caméras. Ne pas redistribuer les photos dans le dépôt.

```sh
ROOT="$PWD"
E="$ROOT/docs/experiments/functional-cycle/public-assemblies"
OUT=/tmp/boldungo-public-functional
D="$ROOT/docs/experiments/hybrid-public-assembly"
export BOLDUNGO_EPFL_ROOT=/chemin/donnees-epfl
export PYTHONPATH="$ROOT/backend"
python - "$D" "$OUT" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from layout import derive
for case in ("entry","herz"):
    derive(case,Path(sys.argv[2]))
PY
python "$E/questions.py" "$OUT"
for case in entry herz; do
  blender -b -t 3 --python-use-system-env --python-exit-code 1 --python "$E/replay.py" -- \
    "$OUT" "$case" "$D/model.py" "$ROOT/docs/experiments/functional-cycle/inspection/inspect_blender.py"
done
python "$E/held.py" "$OUT" "$OUT/rapport.json"
python "$E/panels.py" "$OUT"
python -m unittest discover -s "$E" -p 'test*.py'
```
