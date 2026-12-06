# Essai indépendant de photogrammétrie locale

[Résultats agrégés](sfm-house.json) · [Documentation du moteur PyCOLMAP](https://github.com/colmap/colmap/blob/main/python/README.md)

Aucune maquette ni cote propriétaire n'entre dans ce calcul. Les cinq fichiers sont décodés en local et réencodés dans un dossier temporaire sous des noms neutres ; les EXIF, chemins privés, images, positions caméra, nuages, descripteurs et coordonnées de correspondances ne sont pas inclus dans le rapport. Aucun service externe ne reçoit les photos. Le modèle optique `SIMPLE_RADIAL` est initialisé à partir du format d'image et ajusté par COLMAP par caméra, sans a priori de position.

| Essai | Graphe dès 15 correspondances vérifiées | Ajustement conservateur | Ajustement exploratoire, corrigé sur les données qui l'ont généré |
| --- | --- | --- | --- |
| Image entière, SIFT | P4–P5 ; trois photos isolées | Aucune caméra enregistrée dans un modèle | P4–P5, 70 points, résidu médian 0,237 px, parallaxe médiane 16,2° |
| Zones de recherche relues, SIFT affine/DSP et appariement guidé | P3–P5, P4–P5 ; P1 et P2 isolées | Aucune caméra enregistrée dans un modèle | P4–P5, 253 points, résidu médian 0,476 px, parallaxe médiane 18,4° |

Les zones de recherche limitent les correspondances au pourtour visible de la maison et de ses annexes, sans placer de repères artificiels. Le deuxième essai change **à la fois** la zone, la méthode de description et le guidage des correspondances ; le gain ne peut pas être attribué à un seul changement. Le guidage trouve 45 correspondances épipolaires sur P3–P5 et 276 sur P4–P5, pas 321 points d'architecture vérifiés. La qualité apparente des résidus calculés sur l'ajustement à deux vues n'est pas une erreur indépendante et ne détermine pas l'échelle.

## Contrôle P3 hors du calcul de la paire

En reconstruisant une **nouvelle référence limitée à P4–P5**, on obtient 252 points. Parmi les correspondances candidates de P3, seules **9 liaisons 2D–3D uniques et non ambiguës** correspondent à un point triangulé de cette référence. Le protocole demande au minimum 16 liaisons pour séparer données d'ajustement et points de contrôle de P3 ; aucun calage ni résidu de transfert n'est publié. La vue P3 n'a pas participé à l'ajustement géométrique de la référence. P1 et P2 ne sont toujours pas reliées. Le moteur ne confond pas cette paire locale avec une pose à cinq vues, une surface de terrasse, ou un étalon en mètres.

## Reproduire

Avec PyCOLMAP 4.2.1, OpenCV et NumPy, à la racine du dépôt :

```sh
python -m scripts.audit_independent_sfm \
  frontend/benchmarks/real-house-5/01-original.jpg \
  frontend/benchmarks/real-house-5/02-original.jpg \
  frontend/benchmarks/real-house-5/03-original.jpg \
  frontend/benchmarks/real-house-5/04-original.jpg \
  frontend/benchmarks/real-house-5/05-original.jpg \
  --house-regions --output /tmp/boldungo-sfm-house.json
python -m pytest -q tests/scene/test_audit_independent_sfm.py
```

**Suite expérimentale :** exploiter P4–P5 pour proposer des correspondances locales au passage et au pignon, mais chercher un pont de repères architecturaux indépendants vers P3 avant d'utiliser la paire comme caméra de contrôle. Tester les mêmes contrôles sur des vues présentant un chevauchement continu ; ne pas lancer une fusion dense lorsque le graphe d'images n'est pas établi.
