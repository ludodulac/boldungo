# Variante du grand volume, sans raccord géométrique inventé

[Comparatif 1980 × 1760, quatre angles fixes](hybrid-massing.webp) · [Données agrégées](hybrid-massing.json)

La référence est la variante constructive du commit `398828c` avec arrivée au palier ouverte. Sa hauteur à l'égout vaut **0,9024 largeur de façade**. En repartant uniquement du cadre de façade et des traces d'égout/faîtage revus sur P1, le témoin orthogonal propose **0,8198** (intervalle de sensibilité très large **0,519–0,954** ; ce n'est pas une mesure). P2 n'apporte pas de borne suffisamment sûre pour la hauteur de la façade principale : un coin d'égout est hors de son cadre. Le raccord de profondeur reste non résolu.

La variante remet en forme le **haut** des murs et du toit à partir du niveau le plus élevé de l'annexe : sa géométrie, ses appuis, la largeur et la profondeur principales ne sont pas modifiés. Les raccords changent de hauteur sans rupture, et l'arrivée au palier conserve 0/25 sondes bloquées. C'est uniquement une cohérence du modèle.

- Sous le même jeu de caméras approximatives qu'au cycle précédent, le recouvrement de la silhouette P1 passe d'environ **88,2 à 93,5 %**. P1 fournit le profil et ne constitue pas un contrôle indépendant.
- Sous les trois caméras-proxys P3 fixées à l'avance, deux scores de silhouette sont identiques et le plus faible gagne **0,12 point**. Il s'agit d'une vérification de non-régression de l'apparence locale, pas d'un calage de P3. Les preuves appartiennent au même jeu d'originaux que la référence.
- La troisième colonne montre le contexte observé sur P2 (bande contre le mur, bordure puis chaussée), avec des largeurs et décrochements schématiques. Ces éléments sont exclus de la comparaison des silhouettes du bâtiment et ne documentent pas sa pente réelle.

Aucun modèle imparfait n'est validé en mètres. L'arrière, la profondeur, les cheminées incertaines et les niveaux du terrain restent provisoires ; aucun changement de personnalisation LEGO. Ne pas utiliser cette variante pour remplacer la scène maîtresse.

Rejeu local à partir des cinq originaux épinglés :

```bash
PYTHONPATH=backend:. python -m scripts.benchmark_hybrid_massing --output /tmp/hybrid-massing
```
