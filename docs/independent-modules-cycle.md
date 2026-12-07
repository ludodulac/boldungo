# BOLDÜNGO : l'ouvrage maçonné et la terrasse comme modules indépendants

Reprise de `045da823`, branche expérimentale. Le constructeur de chaque module part de paramètres génériques et de repères sur les JPEG, **sans importer la géométrie de l'ancienne maison**. L'ouverture du passage donne l'unité relative 1 ; aucun mètre n'est supposé. Les corrections propriétaire restent dans leur jeu d'évaluation séparé : le benchmark n'ouvre aucun relevé, croquis ou fichier annexe. Il conserve les empreintes des hypothèses avant toute comparaison ultérieure avec ces corrections.

## 1. Construire plusieurs ouvrages à partir de zéro

Huit maquettes comparées : volée droite, L dans les deux sens, retour en U, variantes de longueur et d'élévation des volées, joues pleines ou dessous ajourés, couronnements de parapet étagés ou continus en pente. Les largeurs, longueurs, nombre de marches, girons et hauteurs se lisent séparément dans les mesures. Par exemple, un L à **8 + 4** marches et deux longueurs relatives **1,88 et 0,84** est opposé à **6 + 6** et **1,36 et 1,31**. Ce sont des candidats fabriqués, non des mesures extraites de régions partiellement masquées. La volée droite a 16 marches dans cet essai, non un décompte de la photographie.

Le palier a son emprise propre. Les flancs maçonnés vont jusqu'au niveau de sol modélisé et les parapets entourent les bords qui ne sont pas des accès. Les marches et les raccords n'envahissent pas le **volume libre réservé au passage** dans chaque cas ; un passage non obstrué dans les triangles listés n'établit pas le franchissement réel. Le raccord de l'ouvrage au bâtiment est explicitement non placé. Sans repère d'ancrage indépendant, un bon dessin de détail ne résout pas la position du module dans la maison.

## 2. Départager les formes sans se fier à une seule caméra

Les deux vues proches, P4 et P5, recalent leurs caméras **sur la bouche, pas sur l'escalier**. On compare deux familles de calage : avec quatre coins, ou en réservant le pied gauche. L'escalier et ses bords restent des témoins. Dans la vue P5, les deux tracés descendants remontent nettement mieux dans le rendu du **retour à parapets en pente** que dans celui du L essayé. Aux deux angles approchés, le bord bas le plus visible du retour est à **13° environ** de la trace P5, contre **24–26°** pour le L à volée basse longue. La volée haute partielle, à elle seule, favorise plutôt le L. Il reste des écarts de position et le retour ne constitue pas un relevé.

Sur P4, retirer un pied partiellement masqué fragilise fortement la géométrie : dans l'essai nominal, l'erreur sur le pied réservé est **55–74 px** à 900 px de hauteur, alors que P5 est à **1–3 px**. Les classements locaux changent selon le calage : en P4, le retour est autour de 6–7° d'écart de direction avec les quatre coins, mais autour de 22–27° lorsque le pied est réservé. Le contrôle ne fixe donc ni le virage physique, ni les hauteurs/girons, ni le nombre de marches.

Deuxième méthode : rétroprojeter le flanc visible de P5 sur plusieurs plans verticaux concurrents, puis le comparer à une trace de P4 non utilisée. Sur les **30 plans** projetables, le meilleur essai local selon le calage peut tomber à **1,05°** et **3,75 px** du milieu du couloir P4, avec contact au sol plausible dans le repère choisi. L'autre calage favorise un autre plan (environ **4,4° / 13,6 px**). Une portion de flanc peut donc être compatible avec les deux vues sans que cela suffise à retrouver le volume entier, le raccord vers la façade ou un nombre de marches. Il serait trompeur de réintégrer un ouvrage au seul motif qu'un bord colle.

[Contrôles publics sur cinq photos de quatre sites](experiments/public-masonry-modules/README.md) : Sceaux et Fleckenstein montrent que le décompte de bandes dépend de la résolution ; à Fontainebleau le fragment quasi droit ne révèle pas à lui seul le double fer à cheval ; à Kilmahew la vue proche de l'arc distingue des jambages et une face intérieure, sans permettre une mesure de profondeur. Aucun rapport public n'est utilisé comme cote de la maison.

## 3. Appliquer le principe au module bois

[Calcul indépendant du poteau, des renforts en Y et du bord visible](experiments/independent-timber/README.md). En P3, le poteau projeté est entre **67 et 76 %** du long bord visible, de la gauche vers le retour. Le contrôle centré prédit **43 à 56 %** sous la déformation projective essayée. Les deux bras du Y et le poteau sont retrouvés par segments ; P4 ajoute un indice partiel. Le rectangle avec retour et le pan coupé expliquent tous deux la vision partielle. Ni recul du poteau, ni angle du pan, ni fixation contre la maçonnerie n'est validé. Le résultat utile est de **ne pas recentrer le poteau par défaut**.

## Livrables, sécurité des données et limites

- [Modules seuls en perspective, plan et coupe](experiments/independent-ouvrage/module-escalier.webp).
- [Hypothèses gelées, contrôles et empreintes](experiments/independent-ouvrage/results.json).
- PDF grand format dans la conversation privée : photos P4 et P5 rapprochées, plan et coupe des variantes, original P3 et rendu bois. Les pixels originaux ne sont ni ajoutés aux commits ni envoyés à un service d'analyse externe.

Aucune modification de la maison entière ni de son profil LEGO. La réintégration est volontairement bloquée : il faut une attache vérifiée entre la bouche, le mur de la maison et le platelage, dans au moins deux vues bien contraintes, et non une transformation choisie par ressemblance dans une seule photo. Les corrections du propriétaire pourront alors vérifier les sorties gelées, sans les réinjecter dans l'ajustement.

```bash
PYTHONPATH=backend:. python -m scripts.benchmark_independent_ouvrage --output /tmp/ouvrage-independant
PYTHONPATH=backend:. python -m scripts.benchmark_independent_timber_module --output /tmp/bois.json
PYTHONPATH=backend:. python -m pytest -q tests/test_independent_ouvrage*.py tests/test_independent_timber_module.py tests/test_public_masonry_modules.py
```
