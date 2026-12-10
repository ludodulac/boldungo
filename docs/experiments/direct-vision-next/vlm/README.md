# Qwen3-VL 8B : reconnaître un vide, pas seulement des poteaux

Un essai local, gratuit, entièrement sur des photographies et des maquettes publiques. **Le 8B décrit mieux le retrait sur une photo, sans être assez fiable pour décider d'une géométrie.** Voir le protocole et les réponses brutes.

| Contrôle | Qwen3-VL 2B | Qwen3-VL 8B | Lecture |
|---|---|---|---|
| Freiwald : le porche ouvert doit être le même rendu après permutation | A puis A | A puis A | Échec des deux. Le 8B invoque la jonction toiture/poteaux, qui n'est pas le vide testé. |
| Freiwald, entrées seules : photo / maquette ouverte / maquette remplie | UNKNOWN / UNKNOWN / UNKNOWN | OPEN / OPEN / OPEN | Le 8B voit justement le bardage en retrait sur la photo, puis affirme à tort qu'aucune paroi ne bouche le porche de contrôle. |
| Thorpe : l'abri ouvert doit être le même rendu après permutation | B puis B | A puis B | Choix stable et correct pour le 8B, mais justification par la toiture/les poteaux, sans repérer explicitement le passage ou le remplissage. |

**Bilan restreint :** zéro choix de variante à la fois stable et correct sous permutation sur deux pour le 2B, un sur deux pour le 8B ; aucune paire n'est suffisamment justifiée pour valider une géométrie automatiquement. Ces contrôles ne permettent pas d'estimer une précision moyenne. Une passe 8B unique démarre en 9,85 s ; sa comparaison Freiwald prend 43,33 puis 33,12 s, Thorpe 50,40 puis 31,84 s. Paramètres et images identiques, différence de génération quantifiée et d'encodeur possible. Aucune maquette n'a été modifiée par les réponses. Durée totale du lot 8B : 4 min 8 s hors téléchargement, 3 cœurs CPU, pas de GPU.

**Relations entre deux photos.** Le 8B cite un retrait cohérent du mur mais invente une pente commune entre toiture du porche et toit principal, alors que le porche est une couverture basse autonome et que le mur de l'étage les sépare visiblement. La formulation « l'ombre du poteau masque le dessous du porche » mélange ombre et occlusion et ne justifie pas une surface cachée. Le 2B parle lui aussi d'un raccord à la toiture principale et lui attribue à tort un pignon. La meilleure description locale d'un indice ne doit pas servir à établir le reste de la structure.

## Rejouer

Voir `replay.sh`, `replay-targeted.sh` et les manifestes joints. Les chemins de travail dans les scripts sont à adapter au dossier du cache local. Le filtre LD_PRELOAD borne les appels libc utilisés ici et ne remplace pas un bac à sable réseau complet.

## Photographies

- Freiwald P1 : [Ian Poellet](https://commons.wikimedia.org/wiki/File:Gustav_Freiwald_House_-_Portland_Oregon.jpg), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Freiwald P6 : [Visitor7](https://commons.wikimedia.org/wiki/File:Gustav_Freiwald_House-2.jpg), [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
- Thorpe P4 : [MrBill3](https://commons.wikimedia.org/wiki/File:Alfred_and_Olive_Thorpe_Lustron_House--from_street_.jpg), [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Thorpe P3 : [MrBill3](https://commons.wikimedia.org/wiki/File:Alfred_and_Olive_Thorpe_Lustron_House--back_and_side_view_.jpg), CC0 1.0.
- Les photographies sont redimensionnées pour l'inférence et l'éventuel montage ; elles ne sont pas incluses dans les fichiers de résultats bruts. Les quatre rendus sont des contrôles BOLDÜNGO issus des expériences antérieures.

## Contrôle ciblé après l'échec sur le porche Freiwald

Trois requêtes 8B supplémentaires (1 min 12 s au total). Deux photos recadrées puis chacune des deux maquettes, évaluée séparément avec un identifiant neutre. La question demande si le sol continue derrière les poteaux ou si une paroi ferme le passage. **Le 8B distingue cette fois les deux rendus** : OPEN sur la maquette ouverte (18,10 s) ; BLOCKED sur la maquette remplie (16,59 s). En revanche, il juge à tort le vrai porche BLOCKED à partir des deux photos (27,71 s) : il assimile la vue masquée du sol à un remplissage. Le cadrage et la formulation ont changé ensemble ; on n'isole pas lequel améliore ou dégrade le résultat. Cette méthode permet un diagnostic local conditionnel sur des rendus propres, pas une décision sur un ouvrage photographié. Voir `crop_probe.py`, `targeted.json`, `targeted-8b.json` et `replay-targeted.sh`.
