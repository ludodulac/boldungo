# Détection de composants architecturaux et indices d'apparence

[GroundingDINO tiny officiel](https://huggingface.co/IDEA-Research/grounding-dino-tiny/tree/a2bb814dd30d776dcf7e30523b00659f4f141c71), poids safetensors locaux vérifiés par SHA-256. Deux formulations de chacune des 15 catégories, essayées aux mêmes deux résolutions. Les 4 passes par photo sont toutes traitées sur CPU ; pas d'annotation d'entrée, de cote propriétaire ni d'appel à un service d'inférence.

Les boîtes sur une image sont proposées pour bâtiment, mur, fenêtre, porte, toiture, rive, parapet, marches, palier, garde-corps, platelage bois, poteau, renfort diagonal, trottoir et terrain. Le post-traitement garde les phrases exactement reconnues (une phrase partiellement décodée n'est pas assimilée à la classe) et regroupe les réponses qui portent le même nom et dont l'intersection sur union est d'au moins 0,40. Le score reste celui du modèle local, **pas** une probabilité de correspondance. « Double stabilité » signifie qu'il existe des propositions sous les deux formulations **et** sous les deux tailles ; ce n'est pas quatre contrôles indépendants. Les formulations peuvent se concurrencer : les désaccords ne démontrent ni présence ni absence. Pas de vérité de référence exhaustive sur les boîtes.

Descripteurs locaux supplémentaires : rapport largeur/hauteur **dans le plan image**, fraction de couleur chaude et tendance horizontale/verticale/inclinée des segments détectés. Une couleur chaude sur un candidat poteau/garde-corps/platelage peut suggérer le bois **ou** une autre surface peinte/teintée. Une zone claire, peu saturée, sur mur/palier peut être un enduit, une peinture, du béton nu ou de la pierre. C'est un témoin d'apparence, pas un classifieur de matériaux ni une dimension. L'ombre, les occultations, les bordures et la perspective peuvent changer ces descripteurs.

[Rapport JSON agrégé](aggregate.json) ; aucune boîte, extrait privé ni coordonnée individuelle n'est dans le rapport. Les deux bâtiments publics de contrôle sont les [vues du château de Sceaux, Pierre Moulon/openMVG](https://github.com/openMVG/ImageDataset_SceauxCastle/tree/fde7f5faba555e3c54700477c304488613346a19) (7100 et 7103) et [Herz-Jesu-P8, CVLab EPFL](https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html) (0000 et 0003). Ces deux sites n'établissent pas une généralisation à toutes les architectures.

## Rejouer

Préparer le checkpoint officiel dans un dossier local (fichiers du processeur/tokeniseur, configuration et `model.safetensors`), Python avec PyTorch CPU, Transformers 4.57, OpenCV/Pillow/NumPy. Fournir les chemins locaux dans l'ordre souhaité :

```sh
python -m scripts.audit_architectural_objects \
  --model "$DINO_SNAPSHOT" \
  --house frontend/benchmarks/real-house-5/0[1-5]-original.jpg \
  --sceaux "$SCEAUX"/images/100_7100.JPG "$SCEAUX"/images/100_7103.JPG \
  --herz "$HERZ"/0000.png "$HERZ"/0003.png \
  --output /tmp/boldungo-objects-aggregate.json
```

`--private-scratch` est facultatif. Il enregistre des **boîtes privées locales** en dehors de Git seulement, pour raccordement avec d'autres modules. Ne pas publier ce fichier. Le script ne télécharge rien pendant l'inférence.

## Vérification visuelle sur la maison

- P1 : quatre boîtes stables couvrent bien les ouvertures hautes. Les trois boîtes « porte » correspondent aux battants/ensemble d'une seule porte à deux vantaux, et non à trois entrées. Le petit ouvrant du bas, à gauche, échappe à cette sélection stable.
- P2 : le candidat « porte » en partie basse indique un ouvrant mais n'établit pas l'accès ; une fenêtre touche le bord au voisinage d'une paroi contiguë. Ne pas attribuer automatiquement ces candidats à la scène principale.
- P3 : la boîte « bâtiment » englobe façade claire et voisine grisâtre. La boîte de garde-corps cible la bonne zone. La boîte de « marches » stable vise au contraire une petite zone sombre/maçonnée sous le platelage et ne localise pas l'escalier clair. La stabilité entre prompts est insuffisante même pour certains objets visibles.
- P4 : fenêtre haute et ouverture sombre bien localisées. Le classement en « porte » ne démontre ni son usage ni l'existence d'un vantail ; la boîte bâtiment omet le retour du platelage au bord droit.

Ces contrôles sont une vérification qualitative de cas plausibles et faux, pas une annotation exhaustive donnant précision/rappel. Le regroupement hiérarchique des parties, l'appartenance à la bonne maison et les relations porte/palier/garde-corps sont à vérifier séparément.

Sur les cinq vues, 100 boîtes regroupées dont **31** à double stabilité : 13 « fenêtre », 10 « porte », 5 « bâtiment », 1 « mur », 1 « garde-corps », 1 « marches ». Les catégories fines (rive, palier, platelage, poteau, renfort et trottoir) n'ont aucun candidat stable dans cet essai. Elles ne doivent pas être déclarées absentes. Sur P5, le détecteur donne encore deux boîtes « porte » pour des parties de la même ouverture sombre ; le même ouvrant haut réapparaît visuellement en P4 et P5, sans qu'une identité multivue soit calculée ici.

Sur les cinq vues, à résolution fixée, changer le vocabulaire conserve **27/75** puis **31/88** regroupements présents dans au moins une des deux passes. À vocabulaire fixé, changer la résolution en conserve **49/80** et **38/54**. Cette comparaison décrit la sensibilité de ce détecteur et de son post-traitement sur ces images, pas la qualité relative des mots ou des tailles en général.

Empreintes des seules entrées publiques :

| Photo | SHA-256 |
| --- | --- |
| Sceaux 7100 | `b475a1f74cd54536b6fe186fb165431ef0ee502f56b0d9895d6da576e364ee1e` |
| Sceaux 7103 | `eebf00b09b773aff229e53c4d8c744c5f64f3c004fa8edece0f3d8c917a19411` |
| Herz-Jesu 0000 | `44e40b7d25d142a7f776b84f672ba2669ce91c6948b79c86b3097700a6a56dcf` |
| Herz-Jesu 0003 | `c1fc02367b0f167d4353605d028a3e38ddbe7f4bddcae96541cea4094728ca17` |

| Jeu | Vues | Regroupements de boîtes | Double stabilité |
| --- | ---: | ---: | ---: |
| Maison privée | 5 | 100 | 31 |
| Château de Sceaux | 2 | 68 | 28 |
| Herz-Jesu-P8 | 2 | 47 | 15 |

La répartition des noms stables varie avec le bâtiment : à Sceaux 20 « fenêtre » sur 28, à Herz-Jesu 5 « garde-corps », 4 « porte » et 3 « fenêtre » sur 15. Ne pas lire ces agrégats comme un inventaire d'éléments réels.
