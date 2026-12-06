# Matériaux apparents : stabilité du signal, pas identification

[CLIP ViT-B/32 officiel, révision épinglée](https://huggingface.co/openai/clip-vit-base-patch32/tree/3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268) a tourné sur CPU, sans service d'inférence. Deux formulations indépendantes dans le vocabulaire du même modèle, deux marges de recadrage par région. Huit familles proposées dont « indéterminé ». Les sept régions de la maison ont été choisies à la lecture des photos, sans étiquette matériau de référence ; les deux vues publiques testent le comportement sur d'autres édifices, pas la précision.

La seule première place stable sur la maison est **bois** dans la zone proposée de garde-corps du jardin (4/4). Une préférence de formulation peut déplacer les rangs : ni marge de score ni rang ne sont des probabilités. Rue haute, soubassement, palier, zone de rive, baie et revêtement de la rue restent sensibles aux mots et/ou au contexte. À Sceaux, « pierre » en tête dans une famille de formulation ne résiste pas à l'autre. Le modèle a fréquemment proposé « métal » sur des surfaces douteuses : on n'attribue ni zinc ni aluminium d'après cette sortie. Les résultats ne sont pas un contrôle de composition, de capacité portante ou de présence d'une peinture.

Le [fabricant VMZINC](https://www.vmzinc.com/fr-fr/joint-debout-toiture) décrit le joint debout comme un système constructif : une rive sombre sans répétition verticale assez lisible n'établit donc pas une couverture en zinc. L'[Agence Qualité Construction](https://qualiteconstruction.com/ressource/fiches-pathologie-batiment/desordres-enduits-monocouches/) documente que l'apparence d'un enduit peut révéler des spectres de joints ou des différences de teinte sans que la frontière soit celle de deux constructions ou d'un niveau.

Relancer depuis un dossier contenant uniquement le checkpoint officiel épinglé, le tokenizer et sa configuration :

```bash
PYTHONPATH=backend:. python -m scripts.audit_architectural_materials \
  --model /tmp/clip-officiel \
  --sha256 a63082132ba4f97a80bea76823f544493bffa8082296d62d71581a4feff1576f \
  --scope house --output /tmp/materials.json \
  frontend/benchmarks/real-house-5/0{1,2,3,4,5}-original.jpg
```

Pas de poids, de photos ni d'extraits d'images versionnés. Les fichiers JSON ne contiennent que des rangs indicatifs et une empreinte de modèle.
