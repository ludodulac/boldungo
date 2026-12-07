# Terrasse bois : module indépendant

Le banc ouvre uniquement les cinq JPEG vérifiés. La maquette précédente et les
informations du propriétaire ne fournissent aucun paramètre. Le cas local a
un repère autonome : longueur longitudinale (x=0) à (x=1), mur nominal à
(y=0), terrain nominal à (z=0). Les valeurs de profondeur, de hauteur,
de section et de retrait latéral sont des **hypothèses**, pas des mesures.

**P3.** Le pied est masqué par l'ombre et des éléments au sol, mais la portion
de montant lisible est projetée aux environs de **66,8–76,4 %** du long bord,
depuis l'extrémité partiellement masquée à gauche jusqu'au changement de
direction apparent à droite. Les fenêtres de recherche sont relues sur
l'original, puis vérifiées avec un détecteur de segments. Les dix tranches
du corridor du poteau contiennent des segments alignés, ainsi que 9 sur 10
pour chacun des deux bras. Les deux directions du garde-corps et le chant
principal ressortent. Le chant du retour ne passe pas ce contrôle local
indépendant : ne pas faire du virage du rail une preuve de pan coupé.

**P4.** Un autre angle permet de retrouver une portion verticale et un bras
près du bord de l'image (10/10 et 5/10 tranches). Le côté sort du cadre :
aucune deuxième mesure fiable de position relative, ni confirmation de
la forme complète du renfort par cette image. P1, P2 et P5 ne contribuent pas
au rapport de position. Aucun point masqué n'a été complété puis compté comme
s'il avait été observé.

**Deux mises à l'épreuve.** Sous une petite famille projective 1D non
calibrée, un poteau centré se projette entre 43 et 56 % du long bord.
Un poteau déplacé vers le retour recouvre l'intervalle de P3. La
sensibilité du rapport plan projeté est 0,62–0,81 dans cette famille
seulement : cela ne fixe pas son emplacement 3D. Le rectangle et le
pan coupé maintiennent tous deux la continuité du rail le long de leur
géométrie exposée et donnent des résultats similaires. Le modèle plus peu
profond aussi. La photo ne départage ni la profondeur ni le plan réel ;
aucune variante n'est promue, ni raccordée à la maison sans repère commun.

L'API `build_timber(TimberSpec(...))` produit les meshes du module. Elle
distingue le poteau, les deux bras, la ligne d'appui, le platelage et chaque
tronçon de rail. Un bras qui sort de l'emprise du plan échoue au contrôle.
Cela ne valide pas les charges, les sections ou une attache à la maçonnerie.

```bash
PYTHONPATH=backend:. python -m scripts.benchmark_independent_timber_module --output /tmp/terrasse.json
PYTHONPATH=backend:. python -m pytest -q tests/test_independent_timber_module.py
```

[Résultats agrégés](aggregate.json), aucune photographie exportée.
