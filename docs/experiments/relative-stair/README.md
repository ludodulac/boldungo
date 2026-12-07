# Escalier : ce que les vues départagent encore

Contrôle exécuté sur les cinq JPEG épinglés, hors réseau. Les seuls réglages propres au cas sont des couloirs dessinés en pixels sur les originaux, et non sur les croquis ou les relevés. P1/P2 ne donnent pas de vue arrière utile. Dans les autres images, la concordance entre lignes LSD et marches de contraste sur des couloirs de ±5, ±7 et ±9 px vérifie qu'un bord existe sur la portion considérée. La moitié des profils vérifie le tracé ajusté sur l'autre moitié. Une direction issue du seul couloir ne peut pas passer ce contrôle.

| Vue | Indice observé | Limite |
|---|---|---|
| P3 | Deux bords de la volée basse montent vers la droite (-38,06° et -36,31° ; écart 1,75°). | Les feuillages occultent le raccord. |
| P4 | Un bord bas ressort à +56,50° ; tête de bouche et jambage ressortent séparément. | Le bord haut présumé ne résiste pas aux trois largeurs. Deux bandes au pied ne constituent pas un décompte. |
| P5 | Les deux bords inférieurs descendent vers la droite (+43,21° et +39,42°) ; le bord supérieur partiel remonte dans l'image (-36,37°). | Le changement projeté de 79,58° ne fixe ni le virage 3D ni la longueur des deux volées. Une bande au pied, pas un nombre de marches. |

La tête de bouche est quasi horizontale dans P4/P5 (respectivement -1,77° et -1,72°), et leur bord vertical droit est cohérent avec une ouverture. Il ne faut pas interpoler la volée ou le palier caché à travers ce vide. Même si la trace haute visible est nettement plus courte que les traces appariées du bas, elle s'arrête sur un masque : cela interdit de convertir les longueurs de couloirs de recherche en rapport physique. Ne pas sélectionner une maquette parce qu'un score de silhouette est bon si elle ne reproduit pas ces deux pentes **projetées** ou ferme la bouche. Il faut d'abord une hypothèse de caméra et d'identité des bords.

```bash
PYTHONPATH=backend:. python -m scripts.audit_relative_stair_photos --output /tmp/stair-photo.json
python -m pytest -q tests/test_relative_stair_photos.py
```

[Rapport machine réduit](aggregate.json). Aucun pixel, coordonnée d'origine exportée, ni rapport métrique déclaré. Les comparaisons P3/P4/P5 sont de nouveaux indices visuels, pas un recalage indépendant.
