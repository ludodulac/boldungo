# Profondeur relative et limites entre constructions

Essai local sur les cinq photos de la maison, trois photos du [château de Sceaux](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19) (7100, 7103, 7107), et trois vues du [jeu Herz-Jesu-P8 (EPFL)](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html) (0000, 0001, 0004). Aucune cote ni transmission. Les pixels, cartes de profondeur, masques et coordonnées restent dans le dossier privé de calcul. Le dépôt ne contient que les agrégats.

## Méthode

- [Depth Anything V2 Small](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf) prédit une profondeur **inverse et relative**, pas en mètres. Contrôle : image native à 518 px, puis image horizontalement retournée à 392 px, puis retour dans son orientation initiale. La comparaison normalise chaque carte indépendamment sur ses quantiles 5 % et 95 %. Le retournement et le changement de résolution sont conjoints : ce contrôle n'attribue pas la différence à un seul facteur. Ni corrélation ni répétabilité ne mesurent la vérité 3D.
- [SegFormer-B0 ADE20K](https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512) fournit des classes, jamais une identité du bâtiment. Les indices comme ciel, route, trottoir, sol, garde-corps et escalier restent séparés de la classe « construction ».
- Une rupture candidate doit être verticale ou quasi verticale, assez longue, avoir des pixels de construction de part et d'autre, et une différence de profondeur cohérente au fil du segment et dans les deux prédictions. Le changement de chrominance est un simple témoin : ombre, occlusion ou retour du même mur restent possibles. Un second masque d'instance n'est émis que si le sondage trouve aussi une séparation par le ciel entre deux groupes de pixels bâtis. Même alors, l'appartenance à la cible n'est pas attribuée automatiquement.
- Le diagnostic postérieur évalue les deux côtés d'une rupture dans le haut de l'image, en préservant le bas (accès, terrasse, sol). Il reprend les anciennes zones larges de recherche de la maison seulement pour contrôler la couverture, pas pour proposer les segments. Ni ces zones ni le modèle ne constituent une vérité terrain au pixel.

## Résultats

Corrélations sur les pixels de construction, P1 → P5 : **0,894 ; 0,994 ; 0,799 ; 0,983 ; 0,948**. P3 est la vue la moins stable. P3 propose une rupture quasi verticale ; un découpage provisoire de sa partie haute gardant le côté droit augmente de **53,6 % à 65,3 %** la part des pixels de construction située dans la zone de recherche, en retenant **96,9 %** du support initial présent dans cette zone. C'est une option de focalisation réversible, pas une limite de propriété. Les deux ruptures détectées en P4 ne donnent pas un bon filtre de cible : le meilleur des quatre côtés ne garde que 75,7 % du support initial situé dans la zone. Aucun découpage dur n'est promu. Aucun second masque d'instance ne franchit le témoin de séparation par ciel.

Le SegFormer trouve surtout « bâtiment » sur cette maison. Il propose des pixels d'escalier en P5, mais n'a pas extrait des instances fiables de fenêtres, de portes, d'appuis ou de garde-corps. La reconnaissance détaillée doit donc utiliser d'autres indices, plutôt qu'inventer des objets à partir d'une carte de profondeur. À Sceaux, trois vues et aucune rupture qualifiée. À Herz-Jesu, trois vues, cinq ruptures ; la géométrie d'une façade d'église peut produire des ruptures sans qu'il s'agisse de bâtiments indépendants.

## Rejouer

Le script attend des modèles déjà présents localement, jamais téléchargés par le processus d'inférence, avec leurs configurations et `model.safetensors`. Les empreintes des fichiers réellement utilisés sont dans [le rapport](aggregate.json). Exemple maison :

```bash
PYTHONPATH=backend:. python -m scripts.audit_architectural_depth \
  --depth-model /tmp/depth-small --semantic-model /tmp/segformer-b0 \
  --scratch /tmp/boldungo-depth-private --reviewed-house-regions \
  --set house frontend/benchmarks/real-house-5/0{1,2,3,4,5}-original.jpg
```
