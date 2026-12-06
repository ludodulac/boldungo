# Nouveau bâtiment : château de Sceaux

Onze photographies de Pierre Moulon, 2012, issues du [jeu officiel d’exemple openMVG](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19). Les photographies ne sont pas redistribuées ici. Elles couvrent l’avant sous des angles voisins, pas le tour entier. C’est un essai de transfert complémentaire aux photos peu recouvrantes du dernier essai drone, pas la résolution de cet échec.

## Protocole

- Neuf photos d’ajustement, deux originaux entiers réservés (7103 et 7105). Images de travail réduites de moitié, sans métadonnées. Le seul paramètre fourni est l’intrinsèque du jeu (`K.txt`), transformé avec la réduction. Ni pose, ni maquette, ni mesure propriétaire dans l’ajustement. L’échelle des coordonnées est arbitraire.
- Comparaison contrôlée entre les arêtes géométriquement vérifiées du graphe complet et un sous-graphe sélectionné **uniquement** sur le recouvrement mesuré en vues d’ajustement : forêt couvrante de poids maximal et deux fortes arêtes par vue. Pas de pont artificiel si aucun appariement n’atteint le seuil de 30. Structure et poses estimées par [PyCOLMAP](https://colmap.github.io/pycolmap/index.html) (CPU, 4.2.1).
- Localisation séparée des photos réservées sur les deux scènes figées. La pose est estimée en damier sur la moitié des cellules image ; les erreurs sont mesurées sur les cellules opposées, donc sur des pixels qui n’ont pas réglé la pose. Les ensembles de correspondances vérifiables peuvent différer d’une méthode à l’autre : ne pas lire la simple différence de médiane comme une comparaison appariée.
- Deuxième contrôle : triangulation des correspondances entre les deux seules photographies réservées, après exclusion des points reliés à des points 3D du fit. Les caméras restent les poses localisées ci-dessus. La distance de ces nouveaux points aux plans des enveloppes est un diagnostic relatif à la diagonale, pas une mesure en mètres ni une vérification d’une face arrière.
- Les maquettes fermées ne sont que des enveloppes hypothétiques. Le [maillage ouvert](external-sceaux-surface.webp) sépare les surfaces appuyées par la triangulation du reste.

## Reproduire

```sh
git clone https://github.com/openMVG/ImageDataset_SceauxCastle.git /tmp/sceaux
git -C /tmp/sceaux checkout fde7f5faba555e3c54700477c304488613346a19
PYTHONPATH=backend python -m scripts.benchmark_independent_transfer --images /tmp/sceaux/images --output /tmp/boldungo-sceaux
```

Dépendances : projet, PyCOLMAP 4.2.1, OpenCV, SciPy, Pillow. Le script régénère les OBJ, les maquettes et le rapport. Aucun téléchargement ni envoi de photo n’a lieu dans le script.

## Résultat mesuré

| Réglage | Arêtes de départ | Photos ajustées | Points reconstruits | Vues réservées localisées | Médianes des pixels non utilisés pour le calage |
| --- | ---: | ---: | ---: | ---: | --- |
| Exhaustif | 36 | 9/9 | 5 669 | 2/2 | 0,62 px et 0,69 px |
| Recouvrement guidé | 10 | 9/9 | 4 761 | 2/2 | 0,63 px et 0,75 px |

La sélection par recouvrement conserve une reconstruction connectée avec **72 % d’arêtes en moins**, mais l’exhaustif reconstruit plus de points et reste le meilleur témoin ici : les erreurs sur les vues réservées ne montrent pas de gain du filtrage. Cela ne représente pas 72 % de calcul en moins, car l’essai vérifie d’abord toutes les paires pour choisir les arêtes. Un prochain essai pourra présélectionner des paires via des descripteurs de vue et vérifier séparément que les ponts subsistent.

Sur **503 nouveaux points** issus de la paire réservée pour le graphe guidé, l’enveloppe convexe réduit l’écart médian normalisé par la diagonale de **5,68 % à 1,90 %** devant la boîte de base, et le 90e percentile de **15,50 % à 8,19 %**. La variante calée sur un seul plan de façade est moins cohérente (médiane **4,23 %** et 90e percentile **20,01 %**), une seule façade dominante n’expliquant pas tous les reliefs. La version exhaustive retrouve le même ordre de préférence entre boîte et enveloppe (3,63 % → 1,82 %), sur sa propre population de 371 points ; ces deux populations ne sont pas directement comparables. L’enveloppe gagnante sur les surfaces vues ne valide ni le derrière ni le toit caché.

[Hypothèses fermées sous trois angles](external-sceaux-shells.webp) · [10 804 triangles du maillage ouvert](external-sceaux-surface.webp) · [Mesures et empreintes des fichiers](external-sceaux-results.json).
