# Dowell — reconstruction visuelle à partir de cinq vues

Maison résidentielle indépendante, photographiée pour le HABS. Nous n'avons utilisé ni relevé coté, ni dessin d'archive, ni ancienne reconstruction du bâtiment. Les fichiers d'entrée P1–P5 sont distincts et leurs empreintes sont dans `sources_dowell.json`. P1, P4 et P5 couvrent principalement la même façade ; P2 et P3 se recouvrent sur le corps bas. La façade arrière reste inconnue. Ce cas historique, plus orné qu'un pavillon contemporain, n'est pas un échantillon représentatif.

## De la lecture aux six étapes

Les directions sont relatives au modèle (la façade à portique est y négatif). Les indications « plus court », « plus haut » sont des hypothèses dimensionnelles, jamais des mesures d'archive.

| Étape | P1 | P2 | P3 | P4 | P5 | Instruction et observation du rendu intermédiaire |
|---|---|---|---|---|---|---|
| 1. Volume et toiture | Deux masses latérales visibles à l'angle, corniche continue | Corps haut et annexe basse distincts, couverts par deux toits | Petit toit au-dessus des ouvertures, retour du haut corps au premier plan | Trait de corniche à peu près horizontal ; faîte masqué par arbres | Le toit se replie sur le côté ; pan oblique, pas de pignon vertical | Principal à quatre pans + volume annexe plus bas ; première masse 10×9,40 en plan puis 10×8,05, hauteur à l'égout 6,68→6,83, montée du toit 1,07→0,74. Le premier rendu avait une coiffe trop haute qui noyait la lecture de la corniche ; la profondeur totale n'est pas validée. |
| 2. Façades, niveaux et proportions | Deux rangées verticalement distinctes, socle marqué | Haut mur latéral presque aveugle ; ligne d'appui du corps bas | Brique claire, fondation sombre et seuil surélevé | Les travées inférieures sont cohérentes d'un côté à l'autre | Pignon absent et rive latérale plus sombre que la façade | Socles et corniches indépendants ; ne pas inférer de planchers intérieurs depuis les rangées de fenêtres. La première annexe présentait un décrochement non soutenu en vue latérale ; mise à nu du raccord, léger affleurement à titre d'hypothèse. |
| 3. Portes et fenêtres | Fenêtres hautes en plein cintre ; entrée centrale à imposte | Deux arches et début d'une troisième ouverture dans l'ombre | Trois arcs distincts ; seuil au milieu, appui plus haut à droite | Porte nettement plus large que les baies ; axe central du balcon | Forme cintrée et montant des deux fenêtres droites | Six ouvertures de façade + trois latérales ; arc facetté, tableau, retrait du vitrage. Au premier rendu, des faces opaques recouvraient les trous malgré des objets « fenêtre » bien présents. Nettoyage par bandes verticales : coupe effective, puis contrôle de 4 rayons vers baies et de 9 vers la porte. L'ouverture centrale haute est modélisée comme baie : sa capacité d'accès demeure incertaine. |
| 4. Ouvrages secondaires | Plancher de balcon sur colonnes ; espace dessous ouvert | Accès latéral en partie masqué par clôture | Platelage au seuil, marches bois et garde-corps | Vue frontale : l'arbre masque une partie du porche | Deux colonnes visibles avec un apparent retour vers le mur | Dalle suspendue, quatre colonnes (deux proches du mur), plateforme au sol. En isolant l'escalier dans le premier rendu, son départ frontal paraissait mal rendre la relation latérale des nez. Variante tournante par le côté, trois girons modélisés hors palier, limons séparés et potelet ajouté après contrôle de la rampe dans le rendu rapproché. Sens de circulation non certifié. |
| 5. Raccordements et espaces libres | Colonnes touchent sous-face et socle, sans murs de remplissage | L'arbre fusionne visuellement des zones en réalité distinctes | Passage praticable au seuil ; joints locaux masqués par le rail | La porte se voit au fond d'un espace ouvert | Ombre latérale de la dalle, pas un mur | Interdire un remplissage entre les colonnes ; joindre le balcon au mur et garder le passage libre jusqu'à la porte. La vue en plan/écorchée sépare le joint du corps bas et le vide. L'absence de plans intérieurs est intentionnelle. |
| 6. Détails et matériaux | Croisillons du balcon, corniche sombre, bande de base | Le parement brique transparaît ; souche au-dessus du toit | Petites divisions des impostes, rive métallique sombre | Les arceaux et impostes ressortent malgré les branches | Croisillons et appuis clairs, souche partiellement visible | Arches composées, cadres de baie en retrait, rayons d'imposte, garde-corps en X, deux cheminées plausibles. Pas de texture inventée ni d'arbres intégrés à l'architecture. Le dernier rendu distingue claire-voie et maçonnerie, mais simplifie sous-face et lambris de porte. |

### Escalier latéral (P3)

Au moins trois changements de plans sont interprétables sur le bord gauche du groupe sombre : nez bas près de (200, 787), nez intermédiaire près de (218, 765), bord supérieur près de (239, 749) dans l'image originale. Ce sont des repères indicatifs, plus incertains côté façade où ils se confondent avec l'ombre et le garde-corps. La longue barre horizontale devant la porte est une lisse, pas une marche. Le premier plan ne donne pas les extrémités des girons ; l'angle de pente et le nombre total de contremarches ne sont pas récupérables par division de ces pixels.

La variante gelée place, en unités de maquette uniquement, trois nez et le palier aux niveaux 0,1775 / 0,3550 / 0,5325 / 0,7100 ; accès dans le sens de y décroissant et giron provisoire de 0,265. Pente du tronçon modélisé ≈ 34°. Les trois rayons verticaux rencontrent chaque vrai plateau. Aucun contrôle indépendant de la géométrie réelle de cet escalier n'est fourni par P6, qui montre le porche de la rue et non l'annexe : dimension et compte exacts restent inconnus.

### Recalage par hypothèse, sans caméras de la maquette antérieure

Deux vues avec repères repérés à l'œil dans l'image 1024 px, budget et gamme de focales identiques pour chaque hypothèse dans une vue, réestimation complète de pose. Fenêtres basses et (P1) corniche pour l'ajustement ; chapiteaux, arc d'entrée et baie haute (P1) exclus de cet ajustement et du choix de focale. Cela ne fait pas de P1/P4 des photos indépendantes de la construction.

| Contrôle réservé | Cycle 1 | Cycle 2 | Cycle 2 avec porche approfondi |
|---|---:|---:|---:|
| Chapiteaux P1 | 37,1 px | 28,5 px | 40,1 px |
| Baie haute P1 | 17,2 px | 12,2 px | 12,2 px |
| Arc d'entrée P1 | 3,4 px | 10,7 px | 10,7 px |
| Chapiteau P4 | 48,8 px | 19,3 px | 38,2 px |
| Arc d'entrée P4 | 6,1 px | 4,4 px | 4,4 px |

P4 cycle 1 touche la borne de position. Les points d'ajustement sont coplanaires dans les deux photos ; le rendu P4 reste trop plongeant malgré les points projetés. Le seul meilleur réglage favorise le porche compact contre le porche approfondi sur la variante révisée, mais l'enveloppe optique s'abstient (autre pose compatible avec le calage sur une borne). Aucun choix global validé et aucune profondeur réelle déduite des pixels restants.

### Réserve après gel et vérification de la maquette

P6 a été téléchargée et ouverte **après** le SHA-256 de la géométrie finale, des modèles et du protocole. Elle confirme le porche véritablement ouvert entre deux colonnes extérieures (supports aussi visibles près du mur), la continuité balcon/entablement, les croisillons, l'imposte en éventail et le seuil distinct de la plateforme. Elle contredit le dessin fin : quatre X visibles en façade et cinq dans le modèle, traverse vitrée rectangulaire au-dessus de la porte non construite, lames de sous-face manquantes, et fûts chanfreinés trop minces dans le rendu. On n'a pas retouché la version gelée en lisant P6.

La maquette Blender a été rouverte : 619 objets-maillages éditables, pas d'image empaquetée, 4/4 rayons de baies et 9/9 rayons d'entrée atteignent les bonnes surfaces au lieu du mur de façade, 3/3 marches modélisées vérifiées. Ces tests attestent les objets du modèle, pas les mesures de la maison. Ouvertures des côtés non photographiés, raccord arrière, position réelle des cheminées et topologie précise de l'escalier restent non validés.

Ni l'identification des ouvrages ni la comparaison visuelle ne sont automatisées ici. Sont automatisés la construction des surfaces découpées depuis un programme humain, les exports par étape, les contrôles de collision par rayons et la réestimation optique conditionnelle.

Contrôle visuel additionnel après le gel : le mur droit de P4 donne une verticale presque droite (0,47° d'inclinaison apparente) non utilisée dans le calage. Écart de direction 11,23° au cycle 1, encore 5,98° au cycle 2. P1 est plus proche visuellement (écart 3,93°→1,18°), mais son haut d'arête avait déjà aidé le calage : ce n'est pas une nouvelle réserve indépendante. Aucun de ces segments n'a rétroagi sur la pose ou la géométrie gelée. Voir `vertical_audit.py`.
