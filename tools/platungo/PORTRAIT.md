# Cartographier un portrait sans coordonnées fournies

`portrait_graph.py` est une lecture auxiliaire, pas une segmentation anatomique. Il réutilise les accents compacts détectés sur le raster à haute résolution et les familles de matière de Studio. Il cherche deux accents plausibles, un aplat clair cohérent en dessous et un voisinage chaud, puis construit un repère relatif. Sans ces témoins ou si deux paires se valent, il s'abstient.

Sur le tableau de taille médiane, le diagnostic retrouve deux accents, un groupe clair sous ceux-ci, une zone chaude centrale, et des zones candidates pour les mèches sombres, le chapeau brun, les bras, le vêtement et les nuages. L'emplacement du nez reste une hypothèse sans preuve de son relief. L'algorithme ne recopie aucune position absolue de Luffy. Il ne faut toutefois pas confondre « cheveux ou ombre » avec une reconnaissance de chaque mèche, ni les grandes zones colorées avec un détouré de niveau professionnel.

Le générateur utilise déjà les accents haute résolution, les contours et les familles de matière pour protéger le contraste ou choisir des pièces différentes. La carte anatomique est une sortie d'audit séparée : ses noms ne contraignent pas le placement. Une future passe pourra relier une forme cohérente au sous-assemblage à reconstruire, sans transformer une hypothèse locale en ordre de montage.

```sh
python tools/platungo/portrait_graph.py ./sortie/analyse.json ./portrait-hypotheses.json
PYTHONPATH=tools/platungo pytest -q tools/platungo/test_portrait_graph.py
```
