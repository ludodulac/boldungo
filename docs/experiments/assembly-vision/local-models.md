# Comparer une photographie et plusieurs maquettes sans service distant

L'adaptateur `brickhouse.vision.local_assembly_review` envoie des miniatures JPEG sans EXIF à un processus local authentifié. L'adresse est littéralement IPv4 loopback, avec une connexion directe (sans proxy ni redirection). Modèles téléchargés au préalable, pas de requête à leur hébergeur pendant l'inférence. Le banc n'enregistre qu'en local le texte brut et la durée. Ne versionner que les cas publics et des agrégats non identifiants pour les cas privés.

## Deux options essayées sur CPU

| Poids et licence | Révision | Quantification essayée |
|---|---|---|
| [SmolVLM2 500M](https://huggingface.co/ggml-org/SmolVLM2-500M-Video-Instruct-GGUF), Apache-2.0 | `ccd7aae53bcb1997355c2f094959e72b3642ce17` | LLM Q8, projection Q8 (environ 520 MiB cumulés) |
| [Qwen3-VL 2B](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF), Apache-2.0 | `52d6c8ffea26cc873ac5ad116f8631268d7eb503` | LLM Q4_K_M, projection Q8 (environ 1,5 GiB cumulés) |

[llama.cpp b13082](https://github.com/ggml-org/llama.cpp/releases/tag/b13082), deux fils CPU par exécution, architecture x86_64. Les durées incluent le traitement des images et le texte mais pas le téléchargement, et les processus concurrents influencent la vitesse. Les chiffres ne sont pas un benchmark de matériel.

## Rejouer

Le manifeste JSON du banc est une liste de lignes. Pour un choix, fournir `id, photos, first, second, feature, expected` (de 1 à 4 photos, deux rendus, `expected` vaut `first` ou `second`). Pour une lecture libre, fournir `id, photos, open_prompt`. Les chemins sont relatifs au manifeste. En production, les fichiers de poids, le répertoire d'entrée et le répertoire de résultats doivent rester sous le contrôle de l'installateur.

```sh
PYTHONPATH=backend python docs/experiments/assembly-vision/local_benchmark.py \
  --runtime /modeles/bin/llama-server --runtime-tag b13082 \
  --weights /modeles/modele.gguf --projector /modeles/mmproj.gguf \
  --cases /essais/cas-publics.json --output /essais/resultat.json
```

Le choix est demandé deux fois : photo(s) + A/B puis les mêmes photos + B/A. Un choix doit s'inverser et donner la même famille de défaut et deux observations non vides. Un résultat est au mieux une **piste**, jamais une preuve. Deux modèles peuvent donner le même mauvais jugement. Aucune sortie textuelle ne modifie les pièces, n'exécute du code, ne règle la caméra, ne valide un raccordement ou ne remplace un contrôle indépendant. Le jugement visuel direct sert également de point de comparaison, pas de vérité des parties cachées.

Contrôles hétérogènes : toiture et tourelle à Freiwald (niveau de détail et couleurs différents ; ne pas assimiler à des tests isolant une variable), carport à Thorpe, puis porche ouvert ou obstrué de Freiwald (mêmes cadrage, matériaux et maquette sauf remplissage), et un essai maison privée (détails et texte brut non versionnés). Aucun appel à une IA hébergée ; celles-ci sont hors périmètre pour les photos privées. Un modèle local plus puissant est une piste, pas un résultat observé de ce cycle.
