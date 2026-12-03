# Validation scientifique et logicielle MAE V1

Statut : référence documentaire intégrée, en revue. Source : cahier des charges initial ; prompt maître §20, 26, 29, 33, 35 ; audit §15–17. Aucun résultat expérimental ni test logiciel n'est revendiqué ici.

## Niveaux de preuve

- Logiciel : tests unitaires, intégration, régression, robustesse, erreurs, compatibilité, formules et données synthétiques, instruments simulés, export.
- Instrumental : disponibilité réelle, permissions, définition native, résolution, couverture, fréquence, cohérence, surcoût et comparaison à une référence appropriée.
- Expérimental : équivalence, conditions contrôlées, répétitions, incertitudes, critères préétablis et preuves physiques.
- Conformité de version : couverture des six fonctions, sept protocoles, export autonome et exigences du cahier des charges.

GitHub Actions sert aux tests logiciels ; les essais cloud et simulations ne prouvent pas la précision des capteurs du PC utilisateur. Les essais physiques exigent du matériel réel et une référence adaptée. Un test non exécuté ne peut être déclaré réussi.

## Matrice de traçabilité initiale

| Exigence | Module | Protocole | Preuve attendue | État |
|---|---|---|---|---|
| F01 Stockage | f01_storage | EXP-01 | Taille logique, mémoire native, durée, périmètre, incertitude | Non validé |
| F02 Déplacement | f02_transfer | EXP-02 | Taille, SHA-256, durée, débit, distinction logique/physique | Non validé |
| F03 Transformation | f03_transformation | EXP-03 | Égalité exacte, mesures et calculs traçables | Non validé |
| F04 Conversion | f04_conversion | EXP-04 | Champs, types, valeurs équivalents, phases distinctes | Non validé |
| F05 Recherche d'optimisation | f05_optimization | EXP-05 | Six candidats prévus, évaluations réelles, coûts et retest indépendant | Non validé |
| F06 Coût énergétique de l'ensemble | f06_energy | EXP-06 | Couverture globale démontrée, référence adaptée, incertitude | Non validé |
| Export, équivalence, reproductibilité et couverture intégrée | export / validation | EXP-07 | JSON unique, six fonctions, lecture humaine et IA | Non validé |

Chaque preuve future doit être reliée à un identifiant de test, une version du code, un environnement, un run, des données brutes, un calcul et un rapport. Les tests synthétiques contrôlent les calculs, non les propriétés physiques des instruments.

## Critères et déroulement

1. Définir mesurande, périmètre, référence, équivalence, hypothèses et grandeurs attendues.
2. Réaliser les pilotes, caractériser variabilité, couverture, résolution, surcoût et incertitudes (voir METROLOGIE.md).
3. Justifier le nombre de répétitions et les seuils ; les figer avant les essais officiels. Aucun seuil numérique physique universel n'est établi à ce stade.
4. Exécuter les essais, conserver toutes les preuves et les échecs. Ne pas modifier rétroactivement les critères pour déclarer un succès.
5. Vérifier équivalence, nombre exact de candidats, calculs sur références synthétiques, conformité au schéma, traçabilité, indisponibilités et absence de double comptage.
6. Rapporter écarts, limitations, incertitudes et conclusion par exigence. Ne pas conclure à un gain établi si les données ne le soutiennent pas.

## Validation de l'export

- V01 structure : syntaxe JSON, types, champs obligatoires, schéma 2020-12.
- V02 logique : unicité et résolution des identifiants, unités, cohérence, provenance, calculs, statuts et références d'incertitude.
- V03 scientifique : équivalence, périmètres, couverture, critères expérimentaux, incertitudes et limitations.

Un fichier valide structurellement peut décrire une expérience échouée. Conserver ces expériences. Les statuts measured, calculated, estimated, unavailable et not_applicable décrivent la valeur, non la réussite de la validation. Une estimation reste estimative après calcul ; unavailable implique null, jamais zéro fictif. Not_applicable ne dispense pas de couvrir une fonction obligatoire. Le modèle d'incertitude doit permettre d'identifier les composantes, méthodes, hypothèses, corrélations pertinentes et limitations ; types et cardinalités à formaliser avec EXPORT.md.

## Lisibilité et reproductibilité

Contrôler que le fichier autonome permet à un lecteur humain d'identifier objectif, conditions, résultats, statuts, unités, provenance, calculs, incertitudes et limites, sans autre fichier indispensable. Transmettre manuellement à une IA externe autorisée et vérifier qu'elle distingue mesures, estimations, indisponibilités, périmètres et conclusions ; comparer ses interprétations aux références du rapport. Documenter erreurs d'interprétation et limites de taille ; aucune intégration automatique d'IA. Les modalités précises de ces essais restent à formaliser avant validation officielle.

## Blocage F06 et passage de version

Une mesure d'un domaine CPU/GPU ou une estimation ne constitue pas automatiquement une mesure globale. Une référence physique indépendante appropriée et la couverture de l'ensemble restent à démontrer. Sans preuve suffisante, conserver F06 non validée et ne pas déclarer MAE V1 conforme. Aucun achat ni affaiblissement du cahier des charges sans autorisation. Les pilotes ne valent pas validation officielle ; les passages Alpha, Bêta et V1 seront conditionnés aux critères de ROADMAP.md et aux autorisations prévues dans AGENTS.md.

## Complément — décisions et cas d'erreur

Source méthodologique : [JCGM 106:2012](https://www.bipm.org/documents/20126/2071204/JCGM_106_2012_E.pdf), §8.3.2 et §8.3.3, consulté le 03/12/2026. Les règles ci-dessous sont des propositions MAE à figer avant les essais officiels, pas des seuils imposés par ce guide.

Pour une erreur absolue |e| et une tolérance T fixée, avec incertitude élargie U de l'écart (référence incluse), proposer une acceptation prudente si |e|+U≤T ; rejet si |e|−U>T ; sinon résultat indéterminé. Cette règle suppose un intervalle symétrique approprié et une couverture justifiée ; elle ne garantit pas un risque universel. Une incertitude inconnue, une couverture insuffisante ou une référence inadéquate bloque l'acceptation. Pour un gain strict D=A−B, proposer D−U_D>0 après équivalence et contrôle des périmètres. Fixer la règle et le risque accepté avant validation. Aucun seuil numérique physique n'est fixé ici.

| Test proposé | Entrée / incident | Résultat attendu |
|---|---|---|
| VAL-01 | références U01–U08, covariance non nulle | résultats numériques conformes, unités cohérentes |
| VAL-02 | n=1, dénominateur nul, incertitude manquante | calcul concerné indisponible, motif explicite |
| VAL-03 | compteur cyclique, incrément unique démontré | delta exact du cas synthétique |
| VAL-04 | reset ou débordements multiples possibles | pas de delta global fictif |
| VAL-05 | permission refusée, GPU perdu, interruption | erreur tracée, nettoyage, rapport partiel si possible |
| VAL-06 | trou de puissance, timestamps inversés | segment invalide ou estimation justifiée, couverture signalée |
| VAL-07 | parent et sous-zone recouvrants | agrégation rejetée sans justification |
| VAL-08 | résultat non équivalent ou candidat échoué | comparaison non validée, échec conservé |
| VAL-09 | identifiant dupliqué, référence absente, NaN | validation V01/V02 échouée selon anomalie |
| VAL-10 | tolérance synthétique T=10, U=2, abs(e)=7/9/13 | accepté / indéterminé / rejeté |
| VAL-11 | export valide mais F06 partielle | V03 non validée pour conformité globale |
| VAL-12 | interruption pendant export | fichier final précédent préservé si écriture atomique retenue ; erreur signalée |

Tous ces tests sont à implémenter et exécuter. Distinguer test logiciel, preuve instrumentale et validation physique. Pour chaque test conserver identifiant, version, configuration, attendu, observé, statut, preuve et motif. Une conclusion indéterminée n'est pas un succès. Aucun essai physique n'a été réalisé.
