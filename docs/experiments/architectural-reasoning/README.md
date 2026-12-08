# Quatre méthodes, les mêmes cinq vues

Base `da8e31b`. Essai sur deux maisons publiques qui n'avaient pas servi aux essais précédents dans le dépôt : Jacobs I et Vanna Venturi. Il s'agit de bâtiments connus : leur présence dans les données d'entraînement des modèles est inconnue. Pas d'essai représentatif de toutes les maisons. L'archive conserve les maquettes éditables et les instructions de construction.

## Du raisonnement à une construction exécutable

1. **Observations référencées** : cinq identifiants de vue, indices visibles, face locale quand elle est justifiée, statut observé/déduit/inconnu. Les mesures en mètres ne sont pas une sortie de ce langage.
2. **Hypothèses et décisions** : orientation provisoire d'une façade, envergure relative, fonctions, appuis et vides. Les informations occultées ne deviennent ni un mur ni une ouverture probable sans justification. Les observations et le programme ne sont pas la même chose.
3. **Construction** : les programmes JSON génèrent six étapes éditables. Ils manipulent des volumes, des bandes, des surfaces inclinées et des ensembles remplaçables ; les vides contrôlés n'engendrent pas de maillage. Une IA ne peut exécuter aucun code arbitraire.
4. **Révision** : les opérations nommées peuvent modifier la masse, le toit, les orientations de façade et ouvertures, remplacer ou enlever un ouvrage. La validation est distincte du générateur. Comparaison à témoins et sources constants, pièce protégée inchangée, retour à la première étape affectée. Une amélioration n'autorise pas de dégrader un témoin. Un témoin indispensable (un passage à ne jamais boucher, par exemple) doit également atteindre son seuil : il ne suffit pas qu'il ne soit pas pire que le premier modèle.
5. **Rapports de dimensions** : [méthode et exemples](dimensions.md). Distinguer contradiction interne (hauteur et giron de marche), étalons qui ne se recouvrent pas, rapport mesurable sur un même plan et donnée trop sensible à l'angle. Pas de moyenne entre causes différentes. Aucun usage des cotes du propriétaire.

## Les quatre routes

- **Automatique :** détecteur GroundingDINO et constructeur progressif existant. Entrées RGB publiques seules. Les binaires et poids ne sont pas versionnés.
- **IA locale :** propositions compactes de Ministral dans les deux tableaux ; mêmes vues, numérotées en planche, sans nom du bâtiment. Les poids sont chargés en local dans un serveur loopback authentifié. Le langage compilé ne contient que les catégories et dimensions relatives valides. Une scène produite n'est pas nécessairement correcte. Les essais LFM et Qwen sont conservés comme comparaison, y compris les refus et les échecs de format.
- **Lecture visuelle :** les cinq mêmes photos, puis géométrie écrite dans le même langage et examinée en rendu. Jacobs : plan fonctionnel et retour en L, toits étagés, abri ouvert, vitrages du jardin distincts du front sur rue. Venturi : pignon fendu distinct des pans, entrée en retrait qui s'arrête, baie gauche distincte du bandeau vitré, volume de toiture arrière décalé. Les deux programmes sont retouchés après rendu et conservés séparément. Le cadrage n'est pas une calibration.
- **Hybride assisté :** part du programme local brut. On ajoute des corrections géométriques motivées par des indices vus sur ces mêmes photos, pas par l'angle de rendu seul. Sur Jacobs, toits plats et abri ouvert ; sur Venturi, façade composée, plans inclinés et entrée en retrait. Le moteur écarte les versions avec un remplissage fictif. Il n'y a pas d'inférence automatique des corrections : le diagnostic local commenté et la lecture directe sont comparés, l'interprétation d'un indice reproductible n'est pas encore automatisée. Une seconde lecture du rapport hauteur sous égout / largeur abaisse le corps des maquettes hybrides (.80 vers .28 et .60 vers .20, unités relatives). Les mêmes points de contrôle sont fixés avant chaque comparaison et les seuils du test ne changent pas avec le candidat. Cette correction est guidée, ne résout pas la profondeur et ne donne pas une échelle en mètres.

La première révision Venturi a révélé un défaut expérimental du critère: le remplissage faux a pu améliorer la silhouette sans améliorer l'entrée qui était déjà bouchée. Nouveau seuil obligatoire sur les contrôles critiques : l'essai rempli est rejeté, puis l'entrée libre mais bornée est acceptée. À Jacobs, le témoin rempli dégrade le rayon sous la toiture, donc il est rejeté indépendamment du gain sur la forme du toit. Les autres contrôles sont dans `history.json`; ce sont des tests sur les maquettes guidés par les indices photographiques, pas des mesures de passage réel.

## Ce qui reste sous contrôle

La version retenue pour la maison privée reprend le platelage et son appui en Y, le palier et des détails de façade, en préservant les corrections précédentes. En P3, la comparaison de la terrasse gagne sur les 27 petites variantes de pose testées. La correction palier tient sur un repère de P5 écarté de l'ajustement, mais ne rend guère plus visible l'entrée et une mesure locale régresse. Escalier différemment construit et deux essais de gabarit écartés. Passage libre aux témoins du modèle, profondeur non établie, pas de cotes propriétaires utilisées. Révision VII et diagnostics privés sont fournis séparément du dépôt.

La priorité suivante est un repérage photo plus fiable des relations ouvrage principal/appui/vide et des proportions entre vues (pas seulement un meilleur format de sortie), avec des maisons inconnues et des vues réservées mieux résolues. Une photographie ne révèle pas à elle seule la structure cachée. Ce travail ne valide aucun ouvrage pour construire physiquement.

## Rejouer

```sh
PYTHONPATH=backend python -m brickhouse.vision.architectural_program PROGRAMME.json SORTIE
PYTHONPATH=backend python docs/experiments/architectural-reasoning/hybrid_run.py   jacobs programme-local.json programme-guide.json SORTIE
```

[Protocoles modèles et sorties](local-models.md) · [Données publiques et comparaison directe](public_report.md) · [Crédits des photos](public_sources.json). Les révisions et sorties publiques peuvent être rejouées sans charger les fichiers privés. Aucune fusion ni aucun déploiement.
