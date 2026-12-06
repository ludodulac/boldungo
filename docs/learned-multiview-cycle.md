# BOLDÜNGO : reconstruction multivue apprise et architecture indépendante

Base : `be3942e`, branche `feat/photo-reconstruction-validation`. Ni cote propriétaire, ni fusion, ni déploiement. Aucun original n'a été transmis à un service d'inférence. Les scripts lisent les fichiers et les poids présents sur la machine ; les poids, extraits de photos et nuages privés ne font pas partie du changement Git.

## Ce qui est comparé

- [DUSt3R](https://github.com/naver/dust3r), modèle officiel **224 Linear** : deux inférences par paire, inversant l'ordre des images. Correspondances réciproques dans les deux points 3D prédits, puis vérification épipolaire dans des cases spatiales exclues de l'ajustement. Une homographie concurrente teste si les mêmes observations pourraient venir d'un seul plan. Le SIFT de contrôle utilise exactement le même raster. Une boucle à trois vues exige les trois appariements directs, pas seulement la transitivité.
- [MASt3R](https://github.com/naver/mast3r), **512 DPT avec descripteurs** : correspondances réciproques, support dans des tuiles réservées, rejet des preuves concentrées, contrôle de fermeture triangulaire. Le raster, les seuils et la densité diffèrent de DUSt3R : ne pas comparer leurs nombres bruts entre eux.
- [VGGT](https://github.com/facebookresearch/vggt), **1B recherche** : profondeurs et poses estimées conjointement. Des points SIFT vérifiés servent de témoin externe aux prédictions ; sur les jeux publics, on écarte des vues entières et on réserve des cellules disjointes au contrôle. Les seuils en pixels ne valent que pour le raster indiqué.
- [Référence précédente](independent-reconstruction-cycle.md) : le COLMAP guidé sur la maison avait obtenu 253 points sur P4–P5, mais seulement neuf liens uniques de P3 vers le nuage figé. Il reste un témoin haute résolution, pas le SIFT réduit de ce nouveau cycle.

Aucune de ces sorties ne fournit à elle seule une échelle en mètres, une preuve de l'identité d'un composant ou une borne sur les détails occultés. Les poids expérimentaux et licences correspondantes ne sont pas un choix de dépendance de production.

## Résultats DUSt3R

| Jeu | Paires retenues par test spatial | Triangles avec fermeture image |
|---|---:|---:|
| Sceaux 224, DUSt3R | 10/10 | 10/10 |
| Sceaux 224, SIFT même raster | 9/10 | 7/10 |
| Maison 224, DUSt3R | 1/10 | 0/10 |
| Maison 224, SIFT même raster | 0/10 | 0/10 |

À Sceaux, toutes les paires DUSt3R contiennent du support retenu hors homographie dominante. Sur les cinq photos de la maison, **seule P4–P5** franchit le seuil : 104 prédictions soutenues dans les cellules réservées. P1–P2 propose 140 couples bidirectionnels mais ne franchit pas le test spatial. Une nouvelle exécution à 336 px sur P3/P4/P5 (poids 224 inchangés) donne seulement six liens bidirectionnels P4–P5 et aucune paire retenue : augmenter la résolution n'a pas réparé le lien P3, et le comportement est sensible au raster. Les contrôles sont des tests sur les prédictions d'un même couple de photos, pas des vérités terrain ou une échelle en mètres.

[DUSt3R Sceaux](experiments/learned-multiview/dust3r-sceaux.json) · [Maison, 224 px](experiments/learned-multiview/dust3r-house.json) · [Sensibilité P3/P4/P5, 336 px](experiments/learned-multiview/dust3r-house-sensitivity-p345.json).

Une passe indépendante ajuste le même modèle épipolaire DUSt3R sur son lot d'origine, puis le défie avec des correspondances SIFT extraites à 1536 px et reprojetées dans les cellules réservées. Sur P4–P5, **23/45** concordent à 1,5 px, réparties sur huit cases ; médiane 1,487 px sur les 45. C'est un signal de recouvrement local, insuffisant pour mesurer un composant. [Contrôle SIFT natif](experiments/learned-multiview/dust3r-house-native-check-p345.json).

## MASt3R et VGGT : transferts et limites

**MASt3R.** Sur cinq vues publiques de Sceaux, les dix paires réussissent les critères de support spatial pour les deux méthodes. MASt3R donne une médiane de **427** correspondances compatibles en tuiles réservées contre **87,5** pour SIFT au même raster : ce sont des quantités, pas une mesure de précision absolue. Sur la maison, MASt3R ouvre une piste que DUSt3R n'avait pas : **P3–P4, P3–P5 et P4–P5** avec respectivement **165, 105 et 307** observations compatibles dans les tuiles exclues du calcul épipolaire. La boucle des trois liens possède **20 fermetures uniques à 2 px**, dont **6** dont le premier lien était réservé. Un contrôle après ajustement, limité aux zones larges du bâtiment, retient **18 des 20 fermetures**, dont **5 des 6** ancrées en zone réservée. Les masques ne servent ni à la détection ni à l'ajustement et incluent encore un peu de contexte. P1 et P2 restent isolées ; le nombre de correspondances n'établit ni qu'elles sont toutes sur la maison ni que les poses sont calibrées. [Rapport MASt3R](experiments/mast3r/sceaux-and-house.json) · [Contrôle des régions](experiments/mast3r/house-regions.json).

**VGGT.** À Sceaux, cinq vues produisent une profondeur et des poses à 252 px. Deux photos entièrement réservées localisées après gel de la scène, puis testées sur des cellules disjointes, ont des médianes de reprojection de **3,77 et 4,04 px** (252 et 214 points de contrôle). Rien ne permet de classer ces chiffres face au précédent COLMAP, dont l'intrinsèque et le nombre de vues diffèrent. Sur la maison, les clichés à 252 px ne fournissent pas assez de points de contrôle pour auditer les paires. Un contrôle plus probant extrait des points à 1536 px et les ramène dans le repère du modèle figé : **22** points P4–P5 répartis sur six cellules de chaque côté, **23,69 px** d'erreur médiane de reprojection par la profondeur prédite, **aucun** dans les 3 px. Ce résultat exclut une promotion des poses/de la profondeur de ce run. En revanche, en isolant **P4/P5** et en passant à 504 px, le modèle ramène l'erreur de profondeur médiane de **9,40 % à 0,52 % du cadre sur les mêmes 22 contrôles**, et 13 points sur 22 passent à trois pixels. Les changements de sélection des vues et de résolution sont confondus dans cette comparaison : aucune attribution causale. Il s'agit d'une meilleure hypothèse locale susceptible d'initialiser un essai avec contrôles indépendants, non d'une preuve sur une terrasse, une façade complète ou les mesures du bâtiment. [Comparaison à points fixes](experiments/vggt/house-p45-fixed-controls.json). Voir les [détails VGGT](experiments/vggt/method.md) et le [contrôle natif](experiments/vggt/house-high-audit.json).

**Autre bâtiment.** Sur le lot public de toiture en bardeaux, six vues alimentent VGGT et deux restent réservées. Au raster compact 252 px, aucune des quinze paires n'est auditée avec assez de correspondances et aucune des vues réservées ne se localise. Le nuage illustratif ne constitue pas une reconstruction complète ni un 360°. [Comparatif de deux bâtiments publics](experiments/learned-multiview/vggt-public-comparison.webp).

[Utilisation des recouvrements pour orienter les recherches architecturales](experiments/learned-multiview/architectural-leads.json) : chercher les deux rives de l'arrivée, les jambages maçonnés, le nez du platelage et le pied du poteau dans les vues qui se recouvrent, plutôt que d'ajuster la scène à un nuage global. Les positions et les preuves géométriques avancent séparément ; les interprétations de BOLDÜNGO sur les appuis, accès, plans de façade et ruptures de terrain sont des hypothèses à confronter, pas des étiquettes fournies par ces trois réseaux.

## Jonction escalier–palier et personnalisation

[Comparatif en quatre angles, 1980 × 1760](experiments/learned-multiview/architecture-and-lego.webp) · [Détail du raccord, 2250 × 1120](experiments/learned-multiview/landing-detail.webp) · [Contrôles géométriques et témoins d'image](experiments/learned-multiview/architecture-audit.json)

Trois états reconstruits à partir des mêmes clichés et lectures architecturales de référence. Dans l'ancienne variante, une rive de l'arrivée manque le palier de **3,61 % d'une largeur de façade modélisée**. La variante biaisée fait toucher les deux rives et le centre, mais elle échoue à un autre contrôle : **25/25** petits segments théoriques au-dessus de la jonction rencontrent la maçonnerie. La troisième variante propose une ouverture provisoire au-dessus du linteau : **0/25** segments bloqués et la matière sous le niveau du palier reste présente. Elle ne modifie ni le platelage, ni ses appuis, ni les ouvertures de façade, ni le terrain, ni les grands volumes. La position et la largeur réelles du passage restent inconnues. Ce test n'établit ni un passage praticable aux normes ni la capacité portante et ne valide pas les dimensions réelles de l'escalier.

L'aperçu LEGO s'applique à une révision de la reconstruction et produit un objet différent, avec ses propres identifiants. Il accepte conserver, supprimer, simplifier et modifier. Le profil de cette maison conserve une fermeture arrière simple et écarte les deux hypothèses de cheminée uniquement dans l'aperçu ; la scène architecturale garde les hypothèses, leur provenance et leurs incertitudes. Cette préférence ne s'applique à aucun autre bâtiment. L'assemblage LEGO n'est pas encore validé.

## Rejouer

```bash
PYTHONPATH=backend python -m scripts.benchmark_learned_architecture --output /tmp/architecture-learned
python -m scripts.audit_dust3r_cpu --help
python -m scripts.audit_mast3r_cpu --help
python -m scripts.audit_vggt_cpu --help
PYTHONPATH=backend python -m scripts.reconcile_learned_overlap --help
```

Dépendances expérimentales isolées du produit : PyTorch CPU, SciPy, Pillow, OpenCV, plus celles des dépôts épinglés. Le chargement DUSt3R utilise la structure déclarée par le script, sans évaluer l'expression Python du checkpoint. Pour reproduire cet essai, checkout DUSt3R `4c24a6ebf04809f2cfe59915e51779c8984aaa40`, CroCo `d7de0705845239092414480bd829228723bf20de`, SHA-256 du checkpoint `b568afecd51e1e7642f897e91090b43007fb324cb15d8f9395d191a9326a4725`. Les autres révisions et poids sont précisés dans leurs rapports.

## Suite proposée

1. Passer des régions larges relues après l'ajustement à une attribution automatique aux surfaces et pièces de la maison, évaluée séparément de la détection. Écarter les fonds, éléments répétés et points sans parallaxe.
2. Estimer les poses avec un lot figé et challenger la triangulation sur des observations réservées, puis tester séparément des mesures relatives du palier, du platelage et du terrain, sans aucune cote propriétaire.
3. Rechercher un pont vers P1/P2 par des jonctions de façade/toiture et essayer un découpage adaptatif non annoté avant de présenter un volume global issu des poses.

## Vérifications logicielles

La suite élargie a passé 2 004 tests avant les derniers ajouts de contrôle d'accès et de synthèse. Deux anciens tests mobiles hors du périmètre ont été exclus, comme dans le cycle précédent. Les tests ciblés ont été rejoués après les changements de fermeture, de profil LEGO et de raccord. Voir aussi les rapports calculés sur les vrais clichés, qui ne sont pas remplacés par ces tests logiciels.
