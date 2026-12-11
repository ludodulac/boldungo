# PLATÜNGO — des pièces orientées portées par des assemblages

## Ce que les montages officiels apportent

- [Tails BrickHeadz 40628](https://www.lego.com/fr-fr/service/building-instructions/40628), [notice 6505944](https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6505944.pdf#page=24), pp. 14, 24–28, 32 : noyau latéral laissant des zones d'ancrage et face montée à part avec de petites rondeurs, puis habillage des côtés. Application : une ossature derrière l'œil, et non des tenons dessinant l'œil.
- [Venom 76187](https://www.lego.com/fr-fr/service/building-instructions/76187), [notice 6369911](https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6369911.pdf#page=47), pp. 47, 51, 66, 73 : dents implantées sur des éléments de mâchoire avant leur assemblage, et éléments de peau préparés ailleurs que sur la tête. Application : chaque rangée du sourire et chaque mèche ont une cible propre ; la ligne et le volume des dents sont des objectifs séparés.
- [Buste Iron Man MK4 76327](https://www.lego.com/fr-fr/service/building-instructions/76327), [notice 6580767](https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6580767.pdf#page=60), pp. 60, 82, 91 : coquilles incurvées et flancs montés comme ouvrages distincts, fermés autour d'un noyau à plusieurs faces. Application : montage du bord du chapeau par sections, essai d'un panneau tournant sur poignée et clip.
- [La Nuit étoilée 21333](https://www.lego.com/fr-fr/service/building-instructions/21333), [notice 6440079](https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6440079.pdf#page=178), pp. 90, 178, 200, 231 : arrière stratifié distinct des bandes fines et des constructions en saillie. Application : conserver une ossature profonde si elle sert uniquement de support et ne pas traiter le volume visible comme une pixelisation du portrait.

Les notices ont réellement été regardées à ces étapes. Ni pièces imprimées
copiées, ni feuilles de notice, ni image de référence privée dans le dépôt.

## Algorithme générique et limites

Un rôle est un contour Bézier de taille continue en coordonnées de l'image
et, facultativement, un repère de pupille ou une bande étroite de cicatrice.
Le profil Luffy a été tracé et interprété manuellement. Aucun modèle n'a
automatiquement découvert des yeux ou une cicatrice. Chaque bibliothèque de
pièces comporte de vrais châssis, raccords et articles du catalogue. On
compare deux ensembles de poses : rotations dans le plan à pas de 90° et à
pas de 15°, sur des axes concentriques portés par un tenon-barre 20482 dans
une plaque à trous 35480. Les capuchons reçoivent les tenons de la plaque
avec une profondeur mesurée dans les fichiers LDraw. La surface projetée
est intégrée par échantillonnage fin des **mailles réelles**, après le choix
de géométrie ; cela ne réduit pas l'original à une grille de tenons.

Les volumes extérieurs proches sont conservativement exclus avec des
enveloppes, sauf l'emboîtement décrit sur un même siège. Des tuiles
standard peuvent laisser place à des plaques de même emprise, même
épaisseur, et même voie d'attache arrière. Le modèle garde le contrôle de
continuité des supports du cycle précédent. Un score 2D élevé ne prouve
pas un meilleur objet : cœur de l'œil noir, profondeur et lecture du
contour restent indépendants. Les sièges compatibles isolés peuvent être
séparés de la version assemblée : une autre pièce déjà retenue peut
utiliser leur volume. Les sous-ensembles sur coupons ne sont pas déclarés
des modules autonomes amovibles du visage.

La cicatrice explore notamment une barre cylindrique 87994 dans le
manchon 4081b, avec zone d'appui mesurée à plusieurs coupes et refus d'un
décalage de 2 LDU. Le montage indépendant de charnière 2429/2430 sonde les
interférences hors pivot, sans valider le pivot ou tout son trajet. Le
clip 78256 sur 60478 a son propre axe, deux zones de contrôle, et une
coque dessus ; la vérification à quelques angles ne teste pas le
fléchissement ni l'effort de montage. Ces montages n'établissent ni
résistance, ni accroche murale. Aucun achat ou stock contrôlé.

## Rejouer

```sh
python tools/platungo/sculpt_search.py <dossier-LDraw> <ossature.json> <contours.json> <profil.json> <sortie>
python tools/platungo/articulation_benches.py <dossier-LDraw> <bancs>
python tools/platungo/bracket_trial.py <dossier-LDraw> <bancs>/bracket
blender -b -t 2 --python-exit-code 1 --python tools/platungo/render.py -- <dossier-LDraw> <sortie>/visage-articule.ldr face relief profil --articule
PLATUNGO_LDRAW=<dossier-LDraw> PYTHONPATH=tools/platungo python -m pytest -q tools/platungo
```

Entrée ossature : JSON de `contour_workshop.py`. Entrée contours : guide
vectoriel, dont l'origine est partagée avec le profil. Entrée profil :
`{"scale": 0.1, "features": [{"id": "forme", "color": 15, "peg_color": 19,
"limit": 4, "caps": ["11477", "1126"], "path": [[20,20],[60,20],[60,38],[20,52]]}]}`.
Options par cible : `eye:true` et `pupil:[x,z]`, `stroke:true` pour une
courbe mince, `assemble:false` pour n'exporter que les alternatives.
Les sources du cas privé restent hors Git. Les maquettes sont de vrais LDraw
avec rotations rigides ; la lecture ne transforme jamais l'image originale
en texture appliquée au modèle.

### Relecture visuelle et finition

Un contre-exemple produit des ovales simples, mais la disparition du regard
les rend moins fidèles : la pupille devient un composant obligatoire du
candidat complet. À l'inverse, faire dépasser toutes les attaches rend
les supports trop visibles. La finition remet des tuiles sur les tenons
du support laissés libres par le montage, en vérifiant leurs sièges et les
enveloppes des pièces voisines. Les sections déjà choisies ne bougent pas.

```sh
python tools/platungo/surface_finish.py <dossier-LDraw> <ossature.json> <sortie>/visage-articule.ldr <sortie>/visage-fini.ldr
```

Le banc indépendant d'un panneau avec clip passe nos vérifications
statiques à 0°, 30° et 60° ; il refuse un axe décalé de 2 LDU. Il ne valide
pas un geste d'encliquetage. La fermeture finale du chapeau, le tracé du
sourire, la continuité de la cicatrice et les gros contours restent à
affiner. Le relief dépasse désormais celui d'un simple empilement ;
cela ne suffit pas à éliminer toutes les marches de l'ossature héritée.
Aucun travail ne s'est étendu aux bras, aux habits ou au décor.
