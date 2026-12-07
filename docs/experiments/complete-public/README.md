# Enveloppes complètes d'essai : deux bâtiments publics

[Drone Building Scans, Matt1up](https://huggingface.co/datasets/Matt1up/drone-building-scans), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Photos rééchantillonnées et annotées; aucune photographie privée ni reconstruction antérieure de la maison privée. Les photos et fichiers OBJ de ce comparatif ne sont pas suivis dans ce dossier.

On part des caméras calibrées sans EXIF et des plans déjà calculés dans l'[expérience précédente](../semantic-public/README.md). Ni poses du producteur, ni références complètes du dataset. Les plans d'appui des ouvertures et les enveloppes éditables sont ici complétés par des traces manuelles **dans les seules vues d'entraînement**. Aucun ajustement de géométrie ou de caméra aux silhouettes annotées sur les deux vues réservées. Les résultats ne valident donc pas l'automatisation de ces traces.

## De la façade à l'enveloppe

- **Observé en 2D :** contour visible retenu de la façade, trois fenêtres sur le toit plat; deux fenêtres et une porte sur les bardeaux. Traits et identifications manuels enregistrés dans annotations.json. Les ouvertures ne sont pas une texture : leurs tableaux en retrait et inserts OBJ séparés sont éditables; retirer un insert ouvre l'orifice.
- **Déduit :** aplomb dans le repère du sol extérieur estimé; plan de façade redressé et profil visible chaud du toit aux deux niveaux. La hauteur du couronnement à bardeaux vient d'une paire de rayons manuels; leur résidu faible vérifie une intersection dans le modèle de poses, pas le contour du toit entier. La coupe du bâtiment plat ne couvre que le corps principal visible; la petite aile gauche n'est pas reprise.
- **Supposé :** profondeur et retour invisibles, faces latérales au-delà de la portion étudiée, arrière et fond, retrait de vitrage, forme et étendue de la partie arrière du toit. Trois hypothèses de profondeur par corps, aucune retenue comme mesure; la version médiane sert au rendu. Aucune façade n'est validée comme entièrement observée. La géométrie d'assemblage est fermée, pas la connaissance architecturale.

## Contrôles indépendants

| Mesure | Corps à toit plat | Corps à bardeaux |
| --- | ---: | ---: |
| Silhouette de paroi dans la photographie réservée : fragments → hypothèse | 0,761 → 0,840 | 0,659 → 0,840 |
| Photo réservée | 038.jpg | 284.jpg |
| Fenêtres / portes séparément éditables | 3 / 0 | 2 / 1 |
| Écart contact sol visible / hauteur de façade estimée | 0,3 % | proche 6,0 %, éloigné 139 % |
| Vues de recalage d'origine | 5 sur 5 | 4 sur 5 |

Le contact lointain du corps à bardeaux est invalidé dans l'audit, qui remonte mixed_or_wrong_anchor. Cet écart est compatible avec un mauvais repère de pied, un changement de plan de façade, une verticale locale biaisée et/ou une extrapolation hors de la zone multivue. Un bon contour en une seule projection ne résout pas la contradiction. Les cotes sont relatives, pas en mètres. L'IoU est le recouvrement sur l'enveloppe de mur dans la vue réservée, pas un score des ouvrants. Avant : union des surfaces classées murs. Après : silhouette du pan principal régularisé. Voir results.json.

Chaque hypothèse (6 au total) : un seul composant connexe, pas d'arête frontière ou non-manifold, orientations locales cohérentes, volume signé positif, caractéristique d'Euler 2. Le test garantit la topologie combinatoire avec inserts, pas l'absence de toute auto-intersection arbitraire, la structure interne ou la conformité du volume au bâti. Trois tests locaux (familles de toit, retrait d'insert, paire de rayons).

## Reproduire

Rejouer les deux cas décrits dans ../semantic-public/README.md (avec assess.py pour l'IoU initiale). Leur dossier de reconstruction contient la caméra au format COLMAP, le fichier result.json, mask-audit.json et la base locale de correspondances. Puis, depuis la racine :

```bash
exp=docs/experiments/complete-public
previous=docs/experiments/semantic-public
python "$exp/envelope.py" /photos/flat-roof /tmp/flat/result.json "$previous" /tmp/with-envelope-flat
python "$exp/envelope.py" /photos/shingle-roof /tmp/shingle/result.json "$previous" /tmp/with-envelope-shingle
python -m pytest -q "$exp/test_envelope.py"
```

Le script produit les deux comparaisons dans la perspective réservée et des vues latérales non texturées. Il dessine aussi ce que supposent les variantes de profondeur; ce ne sont pas des faces certifiées. Charger envelope.obj, avec materials.mtl voisin, et conserver les groupes distincts pour éditer le modèle.
