# MAE V1 — CAHIER DES CHARGES SCIENTIFIQUE ET FONCTIONNEL
Version initiale — validée définitivement par le responsable le 3 décembre 2026
Nom proposé : Mesure, Analyse et Évaluation (MAE).

## 1. OBJECTIF
MAE est un instrument expérimental indépendant de Neo-language. Il doit mesurer les coûts informatiques, documenter leur calcul et permettre de comparer des solutions produisant des résultats équivalents, afin d'identifier les possibilités d'optimisation. Il ne doit pas chercher à démontrer la supériorité d'une technologie particulière.
Ce document constitue un nouveau départ et remplace les orientations antérieures après validation.

## 2. SOCLE OBLIGATOIRE
- **F01 — Coût de stockage de l'information  :** volume occupé (octets), mémoire maximale, allocations et durée d'occupation lorsque mesurable. Distinguer mémoire logique, mémoire physique et stockage persistant selon le périmètre.
- **F02 — Coût de déplacement  :** volume transféré (octets), durée (secondes) et niveaux ou interfaces concernés. Distinguer les transferts observés des estimations.
- **F03 — Coût de transformation  :** durée, cycles, instructions et opérations pertinentes pour obtenir un résultat à partir d'une information.
- **F04 — Coût de conversion  :** ressources nécessaires au changement de représentation d'une information sans modification de son contenu logique selon les critères d'équivalence définis. Mesurer notamment durée, mémoire temporaire et transferts.
- **F05 — Coût de recherche d'une meilleure solution  :** durée, nombre de candidats évalués et ressources consommées pendant une recherche d'optimisation identifiée. Séparer cette phase de l'exécution de la solution retenue. MAE n'est pas tenu de générer lui-même les candidats en V1.
- **F06 — Coût énergétique de l'ensemble  :** énergie en joules, périmètre matériel et temporel explicite. Distinguer énergie de la machine entière, énergie des composants et estimations. Une mesure partielle ne doit pas être présentée comme une mesure globale.

Les métriques détaillées et méthodes restent à valider. Les six fonctions sont obligatoires ; une indisponibilité doit être signalée et ne constitue pas une validation de la fonction concernée.

## 3. PROTOCOLE SCIENTIFIQUE
Définir l'entrée, le résultat attendu, les critères d'équivalence, les phases de l'expérience et les ressources observées. Comparer les solutions dans des conditions contrôlées. Documenter les répétitions, la variabilité, les incertitudes et l'effet des instruments. Plusieurs exécutions sont autorisées si nécessaire ; elles doivent être identifiées. Les phases de conversion, transformation et recherche doivent être distinguées par instrumentation ou autre méthode justifiée. Les coûts peuvent se recouvrir : ne pas additionner des métriques incompatibles ni compter deux fois une même consommation. Ne pas confondre un gain observé avec une preuve d'optimalité globale.

## 4. EXPORT UNIQUE OBLIGATOIRE
MAE doit produire un seul fichier autonome, structuré, lisible par un humain et exploitable par une IA externe, sans nécessiter un autre fichier pour comprendre les résultats essentiels.
Le fichier doit contenir :
- Identifiant, objectif, date et conditions de l'expérience.
- Programme ou opération étudiée, entrées, versions, paramètres et critères d'équivalence.
- Matériel, système, outils de mesure, versions et configuration.
- Données brutes pertinentes, répétitions et provenance des mesures.
- Résultats des six catégories, unités et périmètres.
- Formules, variables, étapes de calcul et correspondance avec les données brutes permettant de vérifier chaque résultat.
- Statut de chaque valeur : mesurée, calculée, estimée, indisponible ou non applicable ; justification des limites et incertitudes.
- Informations nécessaires pour reproduire l'expérience et interpréter les comparaisons.
Le format définitif n'est pas imposé. L'export doit rester aussi simple que possible sans sacrifier la traçabilité scientifique.

## 5. FLUX D'UTILISATION
L'utilisateur définit une expérience. MAE collecte les mesures, calcule et documente les résultats, puis génère le fichier unique. L'utilisateur transmet manuellement ce fichier à une IA externe pour interprétation et propositions d'optimisation. Les propositions de l'IA devront être vérifiées par de nouvelles expériences avant d'être considérées comme validées.

## 6. PÉRIMÈTRE ET CONTRAINTES
Réutiliser les mécanismes de mesure existants lorsque pertinents. Ne jamais inventer une donnée manquante. Distinguer mesures, estimations et hypothèses. Ne pas imposer de langage, architecture, système d'exploitation, format d'export ou technologie avant étude et validation. L'intégration d'une IA, la modification automatique des programmes et la création de Neo-language ne sont pas des exigences de MAE V1.

## 7. CRITÈRES DE VALIDATION
Le prototype est validé lorsqu'une expérience contrôlée couvre effectivement les six coûts, avec des méthodes documentées et des résultats vérifiables ; lorsque l'export unique permet de retracer les calculs et de reproduire l'expérience ; et lorsqu'une comparaison de solutions équivalentes peut être interprétée sans ambiguïté majeure. Les mesures indisponibles, les limites matérielles et les échecs doivent être explicitement rapportés. Les seuils de précision et de reproductibilité seront définis avant les essais.

## 8. ORDRE DES TRAVAUX
Valider ce cahier des charges ; définir les métriques et protocoles des six coûts ; vérifier les instruments existants ; choisir une architecture minimale ; réaliser et valider le prototype ; tester l'export et son interprétation externe.

## 9. STATUT
Document fondé sur les exigences exprimées dans la discussion et les orientations de recherche précédentes. Aucun choix technique définitif ni résultat expérimental n'est établi par ce document. Les précisions métrologiques constituent des propositions à valider. Le nom développé de MAE est proposé, sa signification historique n'étant pas confirmée.
