# BOLDÜNGO : l'escalier, ses appuis et le passage forment un ouvrage

Reprise de `ad84321` sur `feat/photo-reconstruction-validation`. Trois cycles, six maquettes complètes, mêmes angles de comparaison. Seuls les cinq JPEG originaux vérifiés entrent dans le benchmark de la maison. Les relevés et croquis du propriétaire ne sont ni ouverts ni convertis en contraintes. Les proportions sont exprimées en unités relatives à la largeur de façade. La maquette de référence et le profil LEGO restent intacts.

## 1. Réparer d'abord le L, sans choisir le U par défaut

On conserve la sortie haute, le linteau, le sens du virage et le sol déjà représenté. Modifier seulement le nombre de marches, le recul de la volée ou l'altitude du palier n'a donné aucune solution qui respecte les seuils exploratoires de giron et de hauteur sur la grille testée. Varier recul et altitude sans redistribuer les marches n'a pas suffi non plus. Le résultat ne signifie pas que tout autre L est impossible.

En combinant les trois changements, **42 des 509 configurations satisfaisant ces premiers seuils** franchissent les trois gabarits simulés sans collision avec les blocs du portail, et ont les quatre coins du palier au-dessus de l'emprise du sol modélisé. La variante la moins éloignée de l'ancien L parmi ces résultats recule le départ d'environ **1,8 % de la largeur de façade**, relève le palier intermédiaire et répartit les marches symboliques en **9 + 2**, au lieu de **6 + 6**. L'ancien L était bloqué pour les trois gabarits. Le modèle garde le candidat U à titre de comparaison ; il n'est pas nécessaire pour résoudre ce blocage.

Le sens réel des marches, l'altitude de la jonction et leur nombre restent à vérifier. Le contrôle utilise le sol **modélisé**, sans en confirmer la pente. Les gabarits n'établissent ni conformité ni sécurité réelle.

## 2. Séparer parement, garde-corps et appuis

- La version au trajet corrigé, sans appuis ajoutés, garde les appuis **non renseignés**. Une dalle dessinée sans obstacle n'est pas automatiquement une dalle suspendue.
- On compare deux constructions du même L : appuis ponctuels et flanc maçonné visible jusqu'au sol. En ne comptant que les contacts de pièces explicitement représentées, les appuis ponctuels atteignent **2/9 témoins de marches basses** et le flanc à appui continu **9/9**. Le palier possède un appui représenté dans les deux cas. Il s'agit de témoins géométriques, pas du dimensionnement d'une dalle, ni d'une preuve qu'un parement est porteur. Le moteur générique teste séparément une chaîne de suspension et un ancrage latéral ; il ne donne pas ce rôle à un parapet par proximité ou apparence.
- La protection extérieure tourne avec le palier et relie sans saut les deux segments modélisés. Le côté opposé et l'attache au mur de la maison ne sont pas prouvés. Les vues rapprochées rendent le soubassement et ces limites visibles.
- P3/P5 montrent une surface de flanc sur la volée basse et P4 montre un contraste net au droit de la bouche couverte. Cela favorise le dessin d'un flanc continu par rapport à une volée entièrement ajourée, mais ne permet pas de départager maçonnerie porteuse et écran devant d'autres appuis. Les sondes locales de luminosité ne sont pas une identification de matériau. Aucun assemblage réel n'est promu sur leur seule base.

## 3. Protéger le vide contre une correction séduisante mais fausse

Le logiciel réserve un volume fini à l'entrée du passage couvert. Le témoin qui comble ce volume gagne néanmoins un peu sur les silhouettes approximatives P1 et P3 par rapport à la version maçonnée ouverte. Il est **rejeté** : le nouveau contrôle signale le solide qui bouche la bouche du passage. Ce test n'établit pas le dégagement de tout le parcours derrière. Dans le moteur, un vide n'est surveillé comme passage que s'il est explicitement déclaré et borné ; les zones occultées ne sont pas remplies par défaut.

Le [contrôle de la rue et de la terrasse](experiments/constructive-context/README.md) réutilise les masques locaux et les lignes des photos. À P2, deux traces de bordure réservées s'écartent de **14,6° et 19,1° dans l'image** de la direction de fuite proposée pour la façade. Cela affaiblit l'explication « bordure à niveau, parallèle à la façade », mais ne sépare pas pente et orientation différente de la rue. À P3, le virage apparent du rail (**30,1°**) se retrouve sur le chant, non utilisé dans l'ajustement du rail (**28,8°**). C'est un retour visuel cohérent, pas la preuve d'un pan coupé. Aucun dénivelé ni contour définitif n'est imposé.

## Comparatifs et reproduction

- [1. Le L avant/après](experiments/constructive-ouvrage/ouvrage-1.webp)
- [2. Appuis ponctuels ou flanc maçonné](experiments/constructive-ouvrage/ouvrage-2.webp)
- [3. Témoin U et contrôle du passage obstrué](experiments/constructive-ouvrage/ouvrage-3.webp)
- [Mesures réduites et empreintes des modèles](experiments/constructive-ouvrage/results.json)

Chaque colonne est générée à partir d'une seule scène, sous les mêmes perspectives, dessus, vues au sol et coupes. Les caméras photo P1/P3 restent approximatives. Le résultat le plus utile est le rejet d'un mauvais raccord ou d'un remplissage, **pas** la sélection d'une géométrie certifiée.

```bash
PYTHONPATH=backend:. python -m scripts.benchmark_constructive_ouvrage --output /tmp/ouvrage
PYTHONPATH=backend:. python -m pytest -q tests/test_constructive*.py
```

Suite utile : vérifier le raccord du flanc maçonné au mur en P3/P5 et la longueur du palier indépendamment de la forme des volées ; tester ensuite l'orientation de départ sans déplacer le bord de l'ouverture ni inventer du terrain. Les photos et cartes privées ne sont pas incluses dans les nouveaux résultats.
