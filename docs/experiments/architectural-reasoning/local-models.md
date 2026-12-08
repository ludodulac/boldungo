# Banc multimodal local

Aucun appel à un service d'inférence distant, aucun poids inclus dans Git. Images publiques gelées par SHA-256, cinq vues, exactement les mêmes fichiers et ordre par route. Le détecteur traite les images individuellement ; les modèles ci-dessous reçoivent une planche numérotée afin de tenir sur CPU. La résolution effective et le format du prompt diffèrent selon les essais : les résultats n'établissent pas un classement statistique. Aucun modèle n'a reçu le nom de maison, aucun n'a reçu la photo P6. Bâtiments publics connus : exposition éventuelle pendant l'entraînement non maîtrisée.

| Modèle | Révision du repère de poids | Format essayé | Licence du modèle |
|---|---|---|---|
| [LFM2.5-VL-1.6B](https://huggingface.co/LiquidAI/LFM2.5-VL-1.6B-GGUF) | `36fc16bc95133424921bcc3da009e83b2f23ffb5` | LLM Q4_K_M, projecteur Q8_0 | [LFM 1.0, conditions propres](https://huggingface.co/LiquidAI/LFM2.5-VL-1.6B) |
| [Ministral 3B Instruct 2512](https://huggingface.co/mistralai/Ministral-3-3B-Instruct-2512-GGUF) | `eb599d408350ea2bb60452cb86be7c7b2fc28227` | LLM Q4_K_M, projecteur BF16 | Apache 2.0 |
| [Qwen3-VL-2B](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF) | `52d6c8ffea26cc873ac5ad116f8631268d7eb503` | LLM Q4_K_M, projecteur Q8_0 | Apache 2.0, référence du cycle précédent |

[llama.cpp b13082](https://github.com/ggml-org/llama.cpp/releases/tag/b13082), deux fils CPU. Le premier essai long de Ministral (planche 768 px, JSON libre) a perdu sa connexion avant une première réponse : ni résultat ni supposition sur la cause. L'exécution compactée a délivré deux modèles valides syntaxiquement. Les formats et poids des candidats MiniCPM-V et Gemma 3 ont été examinés ; ils n'ont pas été exécutés dans ce cycle, notamment pour limiter stockage/temps. Ne pas traiter des poids locaux sous licence spécifique comme des poids à redistribuer sans conditions.

### Capacités observées séparément

- **Reconnaissance.** En lecture libre LFM repère une maison basse et un ouvrage avec piliers à Jacobs, mais parle d'un toit incliné et ne localise pas correctement le vide. Sur Venturi, la forte pente est repérée, puis un garage sur une colonne est proposé à tort.
- **Composants et relations.** Sur ces deux plans compactés, Ministral et Qwen fournissent une enveloppe et un toit. Pas d'assemblage exploitable de l'abri, du L vitré du jardin, du pignon fendu ou du retrait. Le langage peut exprimer ces éléments, mais le plan compact ne les génère pas ; la consigne enrichie LFM n'a pas généré de telles pièces valides non plus. Sur Venturi, le JSON enrichi LFM est tronqué. Un objet standard n'est pas ajouté juste pour dissimuler l'échec.
- **Orientation.** Les rapports proposent des axes locaux. Les réponses compactes « x » ne sont pas un recalage des façades et sont faibles sur le pignon fendu. La localisation d'un vide à droite n'est pas une preuve d'appui, de face ou de continuité.
- **Proportions.** Les deux enveloppes Ministral sont trop hautes dans la comparaison visuelle. Qwen propose des proportions proches du cube par défaut. Les chiffres émis sont relatifs, sans preuve métrique. LFM compact rend « inconnu » dans les deux cas malgré le texte de la version libre.
- **Auto-inspection.** On demande des erreurs précises, une image citée et une autre construction en donnant la planche photo et trois rendus. LFM confond notamment le vrai débord de Jacobs avec un défaut du rendu et ne propose qu'une toiture « plus traditionnelle ». Même lorsque le rendu avait un toit à deux pans, la relecture Ministral de Jacobs l’a décrit comme plat et a proposé une pente spéculative ; à Venturi, il a décrit un dôme absent du rendu. Toute correction effectivement retenue dans le parcours hybride est une correction guidée puis vérifiée, pas la décision du modèle.

Pour rejouer, utiliser `local_run.py` avec `--compact`, `--describe` ou `--review CHEMIN`, selon le test. Résultats bruts vérifiables dans [local-results.json](local-results.json). Pour l'inspection, le répertoire de revue contient `CAS/renders/model-{1,2,3}.png`. Aucun lien distant n'est accepté comme image dans l'appel. Les photos privées ne font pas partie de ce banc.
