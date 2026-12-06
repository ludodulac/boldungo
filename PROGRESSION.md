# Boldüngo / BrickHouse — progression

Dernière mise à jour : 2026-09-06

Ce fichier est la source unique de progression opérationnelle à consulter pour savoir où en est réellement le projet et quelles sont les prochaines briques de travail. Il ne remplace pas `PROJECT_PRINCIPLES.md`, les ADR, les contrats ou les tests. L'état réel de `main`, des PR/issues, de la CI et de Pages reste à revérifier avant toute action.

## Philosophie à préserver

La mission reste : transformer des preuves architecturales, notamment des photos, en une représentation structurée et traçable permettant de produire une maquette LEGO fidèle et des instructions de construction, sans inventer ce que les preuves ne permettent pas d'établir.

Le contrôle visuel humain du cas réel a clarifié une condition préalable : **avant de chercher à embellir ou remplir en LEGO, le logiciel doit savoir précisément où sont les objets architecturaux, quelle place ils occupent et comment ils s'imbriquent.** Une terrasse, un escalier, une cheminée, une toiture ou une ouverture correctement nommés mais mal situés constituent une reconstruction fausse.

Ordre de priorité du résultat :

1. vérité spatiale/topologique de la Scene : objets, extents, côté, ordre, niveaux, contacts, supports, débords/retraits et relations ;
2. reconnaissance de la silhouette et des volumes ;
3. proportions architecturales ;
4. composition des ouvertures ;
5. relations et éléments caractéristiques de la maison ;
6. matériaux/couleurs lorsqu'ils sont établis ;
7. détails architecturaux ;
8. exactitude locale du choix/placement des briques.

La géométrie LEGO ne doit jamais devenir plus importante que la fidélité architecturale. Une amélioration de placement de briques qui rend la maison moins reconnaissable est une régression produit.

## Cadre de décision — les quatre vérités

Le moteur doit maintenir quatre niveaux distincts et traçables :

1. **Vérité architecturale — qu'est réellement la maison ?** Les photos et autres preuves établissent volumes, orientations, niveaux, toiture, ouvertures, terrasse, escalier, cheminées, terrain et relations. L'incertitude reste explicite et cette vérité ne se déforme pas pour faciliter le LEGO.
2. **Vérité du catalogue LEGO — quelles pièces le moteur sait-il réellement utiliser ?** Dimensions, orientations, familles, rôles architecturaux et capacités de connexion doivent venir d'un vocabulaire validé. Une pièce ou subdivision non connue ne doit pas être inventée.
3. **Vérité constructive — est-ce réellement assemblable ?** Contacts, tenons/tubes, supports, collisions, gravité, continuité des murs, appui de toiture, stabilité et ordre d'assemblage sont des contraintes de faisabilité, pas des objectifs esthétiques facultatifs.
4. **Vérité de représentation — quel compromis LEGO conserve le mieux l'architecture ?** Lorsque le catalogue ne correspond pas exactement au réel, le moteur choisit le meilleur compromis et redistribue localement l'erreur de représentation sans modifier Survey/Scene.

Objectif : **maximiser la fidélité perceptive et architecturale sous contraintes LEGO réellement validées**.

La sélection ne doit pas être un simple score qui permet à un gain de détail de détruire une priorité supérieure. Une passe tardive ne doit pas dégrader un niveau supérieur au-delà d'une tolérance explicite.

Exemples : déplacer légèrement un trumeau pour faire tenir une vraie fenêtre LEGO peut être acceptable et doit être tracé ; faire disparaître la fenêtre ne l'est pas. Simplifier un garde-corps peut être nécessaire ; déplacer la terrasse du mauvais côté ne l'est pas. Une toiture constructible qui transforme un pignon peu pentu en triangle très aigu reste une mauvaise représentation. Une tuile sans chaîne d'appui/connexion n'est jamais acceptable parce qu'elle semble visuellement en place.

## Pipeline de référence

`preuves multi-vues → observations → correspondances entre vues → ArchitecturalSurvey → reconstruction topologique/géométrique → ArchitecturalScene → validation de vérité spatiale → importance architecturale → plan de représentation LEGO / choix de familles → réservation des empreintes des ancres → optimisation locale bornée → remplissage autour des ancres → détails → validation fidélité + support/connectivité/collisions → BrickModel → BOM / AssemblyPlan / InstructionPlan / BagPlan → viewer`

- `ArchitecturalSurvey` est l'autorité sémantique/observée.
- `ArchitecturalScene` est l'autorité métrique, géométrique et spatiale/topologique.
- Le futur plan de représentation LEGO explicite les choix de familles/assemblages avant remplissage.
- Les contraintes LEGO ne réécrivent jamais silencieusement Survey ou Scene.
- Les écarts introduits par la représentation LEGO doivent rester explicites et reliés, quand possible, à l'objet architectural source.
- L'inconnu reste inconnu.
- Les données privées restent hors du dépôt sans autorisation explicite.

## État réel actuel

### Acquis solides

- Survey et Scene possèdent des contrats déterministes et plusieurs validations inter-couches.
- Le pipeline Scene → LEGO → export → viewer fonctionne de bout en bout sur des références génériques.
- Les relations de plateforme, escalier, bâtiment et terrain ont plusieurs garde-fous de quantification et de fidélité.
- Les collapses intrinsèques d'un StairRun sont classés comme blockers de fidélité.
- Les ouvertures ont déjà des statuts de représentation et plusieurs garde-fous de non-disparition.
- La toiture à deux pans possède des garde-fous d'appui final, de proportion de pignon et de choix de famille de pente.
- Le viewer et le workflow déployé permettent désormais un contrôle humain réel du résultat.

### Régression produit confirmée par contrôle humain — ouverte

Le contrôle du cas réel a montré qu'une CI verte et un modèle techniquement généré ne suffisent pas. Les défauts observés incluent :

- terrasse et escalier insuffisamment fidèles dans leur géométrie/implantation ;
- portes et fenêtres mal représentées ou mal composées ;
- cheminée mal placée ;
- toiture/éléments de toiture pouvant sembler sans appui correct ;
- relations entre éléments caractéristiques insuffisamment protégées ;
- résultat global encore trop proche d'une coque remplie de briques et pas assez d'une interprétation LEGO architecturale.

Cette régression ne doit plus être traitée par retouches visuelles isolées. Le chantier prioritaire devient la chaîne de vérité spatiale → plan LEGO → constructibilité décrite par ADR-016 et l'issue BH-153.

## Prochaines briques de travail — ordre strict

### Brique 1 — vérité spatiale/topologique de la Scene — PRIORITÉ ACTIVE (BH-153)

Auditer les contrats et validateurs actuels puis combler les trous génériques nécessaires pour que les objets architecturaux ne soient plus seulement des coordonnées indépendantes.

À protéger selon les preuves : enveloppes, orientations, gauche/droite, avant/arrière, dessus/dessous, niveaux, contacts, connexions, supports, chevauchements, retraits, débords, traversées et ancrage à la bonne façade/surface/volume.

Critère de sortie : une relation certaine qui a une conséquence spatiale ne peut pas être marquée résolue si la géométrie la contredit ; un conflit bloquant empêche la projection LEGO avec un diagnostic explicite.

### Brique 2 — plan de représentation LEGO avant remplissage (BH-153)

Introduire progressivement une frontière explicite entre Scene et BrickModel pour choisir les familles/assemblages architecturaux réellement supportés avant l'infill.

Les fenêtres et portes sont des exemples prioritaires : le moteur choisit une solution LEGO compatible, connaît son empreinte, la réserve, puis résout les trumeaux/allèges/linteaux restants. Même principe pour toiture, cheminée, terrasse, garde-corps et escalier lorsque le vocabulaire le permet.

Critère de sortie : le remplissage ne peut plus dicter a posteriori la taille/position des ancres architecturales.

### Brique 3 — tolérances d'adaptation et résolution des conflits

Formaliser les invariants intouchables (côté, ordre, niveau, topologie, relations certaines) et les ajustements locaux autorisés. Toute redistribution doit être bornée, quantifiée et traçable sans mutation de Survey/Scene.

### Brique 4 — chaîne physique de support/connectivité

Étendre les validations existantes pour qu'une pièce ou un sous-assemblage ne soit accepté que s'il possède un support/une connexion modélisée appropriée. Distinguer proximité, contact, connectabilité, support et collision. À terme, vérifier la chaîne vers une structure porteuse.

Critère de sortie : une tuile, un plateau, un garde-corps ou un détail flottant devient un blocker déterministe avant export.

### Brique 5 — composition complète des ouvertures

Avec la planification d'empreintes en place, protéger rythme de façade, alignements, rapports largeur/hauteur, trumeaux et relations portes ↔ fenêtres ↔ terrasse/escalier. Les cadres/appuis/linteaux viennent ensuite.

### Brique 6 — silhouette, proportions et éléments caractéristiques

Verrouiller largeur/hauteur, étagement, pente, volumes secondaires, terrasse, escalier, cheminées, retraits/annexes et terrain sans laisser une optimisation locale dégrader l'identité.

### Brique 7 — détails architecturaux et finition de type set LEGO

Seulement après les portes précédentes : encadrements, appuis, linteaux, subdivisions réellement supportées, garde-corps détaillés, rives/faîtage, texture/composition des façades et autres détails qui donnent une finition de maquette architecturale plutôt qu'une voxelisation.

### Brique 8 — validation humaine du premier vrai rendu

Quand le pipeline génère une version où la maison est reconnaissable avant même d'examiner les petites briques et où les contrôles de support passent, demander une validation visuelle humaine sur : implantation des objets, silhouette, proportions, ouvertures, toiture et éléments caractéristiques.

Ce jalon précède l'optimisation fine de BOM/notice.

## Chantiers parallèles à ne pas confondre avec ce jalon

- BH-090 / round-trip humain Photos → Survey → Scene reste un jalon de validation externe ; ne pas inventer de données pour le fermer.
- SurveyAudit / SurveyCorrection restent bornés, diagnostiques et traçables ; ne pas les utiliser pour masquer une régression du moteur LEGO.
- SceneAudit reste conditionnel à la preuve d'un gain non redondant ; les nouveaux contrôles déterministes de topologie ne nécessitent pas de transformer SceneAudit en boucle IA.
- L'analyse multi-vues privée peut exploiter les photos fournies dans une session de travail, mais ces photos, leurs dérivés privés et les mesures exactes ne doivent pas être commis dans le dépôt sans autorisation explicite.

## Ce qui compte comme progression réelle

Une PR fusionnée ou un nombre de tests plus élevé n'est pas, seul, une progression produit.

Une progression réelle doit améliorer au moins un de ces axes sans dégrader les précédents :

- vérité architecturale et spatiale préservée ;
- reconnaissance visuelle ;
- fidélité métrique/proportionnelle ;
- représentation LEGO cohérente et planifiée ;
- constructibilité/validation physique ;
- reproductibilité et diagnostic ;
- expérience de validation dans le viewer.

Toute régression visuelle ou architecturale observée doit rester inscrite ici jusqu'à sa résolution.

## Données privées

Les photos de maison, PDF, Survey, Scene privés et mesures exactes privées ne doivent pas être ajoutés au dépôt sans autorisation explicite. Les régressions automatiques doivent rester génériques ou anonymisées.

## Instruction de reprise

> Lis `AI_START_HERE.md`, vérifie l'état réel de `main`, puis lis `PROGRESSION.md`. Reprends la première brique non résolue dans l'ordre indiqué. Ne relance pas un rendu réel avant d'avoir avancé sur la vérité spatiale, la planification LEGO et les portes de constructibilité décrites par ADR-016/BH-153.

## 2026-12-05 : chantier photo et auto-inspection (branche expérimentale)

Voir [le suivi R&D reproductible](docs/photo-reconstruction-rd.md). Les sept
commits d'entrée sont conservés. Deux régressions historiques sont corrigées,
et l'inspection V2 réutilise la validation existante avant de refaire cinq
rendus sur une même géométrie de contrôle. Trois cas synthétiques progressent
sans écraser de mesure ni effacer les problèmes restants. Le comparateur
sans LEGO utilise les cinq photos déjà présentes et la scène v0.2 existante,
dont la largeur reste incompatible avec la cote indépendante.

Prochaine mission : correspondances photo–modèle contrôlées et calibration,
avant d'autoriser une modification des dimensions de la maison de référence.
Aucune fusion ni publication.

## 2026-12-05 : raisonnement fonctionnel (branche expérimentale)

[Catalogue, expériences et commandes reproductibles](docs/functional-architecture-rd.md).
Le logiciel ne traite plus une forme seule comme l'identité d'un objet :
il compare des fonctions à partir d'indices localisés, vérifie les relations
associées et laisse les questions ouvertes. La boucle ne corrige toujours
que des champs dérivés et requiert maintenant un rôle compatible si le
dossier fonctionnel est fourni. Le benchmark des cinq photos retient un
escalier provisoire, sans forcer le rôle des quatre autres objets.

Prochaine mission : annoter les vrais seuils et jonctions, distinguer les
appuis et continuités des simples contacts, puis étendre le catalogue et
calibrer les vues sur un jeu de contrôle. Aucun déploiement.

## 2026-12-05 : enquête autonome et correction de profil en 3D

[Résultats et commandes](docs/autonomous-photo-investigation.md). Le
prototype recherche de nouveaux indices dans les photos lorsqu'une question
fonctionnelle reste ouverte. Les propositions externes restent non vérifiées.
En local, il remplace visiblement une rampe par des marches dans un
bâtiment de contrôle : 207 pixels d'écart de silhouette éliminés sur la vue
réservée. La pente de contrôle n'est pas modifiée et une contradiction
sur la vue réservée bloque la substitution.

Sur les cinq originaux, un audit sans annotation ne trouve qu'une paire
candidate et aucune piste cohérente sur trois vues. Les poses et l'échelle
restent inconnues. Prochaine mission : correspondances robustes aux grands
écarts d'angle et calibration revue sur des points indépendants. Scène de
référence inchangée, pas de fusion ni déploiement.

## 2026-12-06 : repères architecturaux sur la maison, suite de 85da22c

[Cycles et avant/après reproductibles](docs/structural-landmark-cycle.md).
Quatre repères de fenêtres ont été détectés sur les pixels de la façade
rectifiée. Candidat global rejeté ; correction latérale des deux fenêtres
gauches retenue en expérimentation (écart horizontal sur repères gardés à
part : 2,20 % → 1,33 % de la largeur rectifiée). À angle identique, l'aperçu
de l'escalier montre désormais les parapets déclarés, sans prétendre en
mesurer la hauteur ni les raccords. Source et photos préservées.
Prochaine expérience : repères parapet–palier et rive–support sur plusieurs
plans et dans plusieurs vues. L'écart de largeur et le fragment de terrasse
déconnecté restent ouverts. Aucune fusion ni publication.

## 2026-12-06 : jonctions fonctionnelles et raccord des pignons (suite de 4ab51ae)

[Rapport et reproduction](docs/functional-junctions-roof-cycle.md).
Neuf jonctions ciblées retrouvées sur les originaux, dont un coin
initialement ambigu rétabli grâce à son linteau commun. Trois associations
plausibles entre les vues 4 et 5, sans calibration. Nouvelle pente refusée :
les deux pans donnent 16,5° et 8,0° par extrapolation de la façade. Aperçu
rectifié sur la vraie maison : les murs des pignons rejoignent désormais
le toit du modèle, avec le même cadrage de face et de biais. La scène
source, sa largeur, son escalier et ses supports n'ont pas changé.
Suite : rechercher des repères sur plusieurs plans autour du palier et
de la terrasse, et valider sur un objet entier gardé à part. Aucune fusion
ni publication.

## 2026-12-06 : profondeur réelle et raccords du palier (suite de 815a772)

[Suivi des variantes 3D et reproductions](docs/exterior-spatial-cycle.md).
Six poses perspectives rejetées sur la rive tenue à part ; variantes non
promues. Correction vérifiée du visualiseur : le dessus de la dalle rejoint
l'arrivée de l'escalier (décalage de maquette 0,18 m → 0). Deux variantes
provisoires montrent marches, palier, terrasse, poteau et jambes de force,
avec rendus à caméras fixes. Un témoin ferme le passage et échoue au contrôle.
Suite : verrouiller la profondeur avec des repères sur plusieurs faces,
puis séparer les hypothèses de débord du palier et de support bois.
Scène source inchangée, pas de fusion ni publication.

## 2026-12-06 : repartir des grands volumes (`f57e24f`)

[Six variantes et comparatifs de la maison entière](docs/house-massing-cycle.md).
La largeur communiquée ne suffit pas à arbitrer entre deux hypothèses de hauteur.
Le palier et la terrasse sont distingués ; variante miroir écartée, volée et
passage séparés dans une coupe de maquette. Les matériaux génèrent des
alternatives d'assemblage sans inventer des cotes. Suite : comparer une
seconde coupe et vérifier hauteur, pente du terrain et jambages séparément.
Scène source inchangée ; aucune fusion, aucun déploiement.

## 2026-12-06 : séparation estimation autonome et vérification (`da2be91`)

[Quatre cycles, maquette entière et comparaison assistée](docs/blind-photo-investigation.md).
Sans cote propriétaire, les ouvertures puis le rapport de façade donnent
6,62 → 7,67 m (6,57–8,32 m). Les 9,30 m connus restent hors intervalle et ne
sont lus qu'après gel du résultat. Le garde-corps et les renforts observés
déclenchent un nouveau rendu. Bande, rue et poteau étudiés en pixels ; pas de
conversion sans profondeur et identité. Suite : mieux contrôler la profondeur
et éprouver la méthode sur d'autres bâtiments. Aucun changement de scène source.
