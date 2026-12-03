# MAE — Instructions obligatoires pour Codex

## 1. Autorité et périmètre

- Lire intégralement `CAHIER_DES_CHARGES.md` et `README.md` avant toute intervention. Le cahier des charges est la référence fonctionnelle et scientifique.
- Respecter les six coûts obligatoires et l'export unique. Ne pas élargir le périmètre ni modifier le cahier des charges sans autorisation explicite.
- Le responsable du projet valide les décisions importantes. Il ne maîtrise pas la programmation : expliquer les choix et les manipulations nécessaires en français clair.
- Privilégier les outils gratuits et open source adaptés. Ne pas engager de dépenses, activer de services payants ou imposer de matériel supplémentaire sans accord.

## 2. Ordre des travaux

1. Cadrer les exigences et identifier l'environnement matériel et logiciel réel.
2. Définir les métriques, unités, méthodes, incertitudes, protocoles et critères d'acceptation des six coûts.
3. Vérifier la faisabilité et les instruments existants, par des essais minimaux autorisés si nécessaire.
4. Proposer une architecture minimale, les interfaces, le modèle de données et la stratégie de tests et d'export.
5. Développer par petits incréments vérifiables et intégrer progressivement.
6. Valider le fonctionnement global, les mesures physiques et l'export destiné à une IA externe.

Ne pas passer à une nouvelle phase sans validation du responsable. Ne pas commencer à programmer le prototype avant validation des fondements et de l'architecture. Les essais de faisabilité autorisés ne constituent pas une implémentation définitive.

## 3. Cycle obligatoire pour chaque tâche

- Examiner le dépôt, les instructions, les décisions validées et les tests existants.
- Définir le besoin, le périmètre, les fichiers concernés, les risques et les critères d'acceptation.
- Pour les décisions importantes, vérifier les sources scientifiques et documentations officielles, comparer les solutions, leurs limites, licences et compatibilités ; proposer une solution argumentée et attendre l'accord.
- Implémenter uniquement la tâche autorisée, avec les tests pertinents.
- Examiner les modifications, exécuter les tests accessibles, corriger les régressions et documenter les résultats.
- Présenter les changements, les commandes réellement exécutées, les résultats, les limites, les blocages et la prochaine action proposée.

Une décision mineure et réversible peut être prise dans le périmètre approuvé ; la signaler si elle affecte le résultat. Demander l'accord avant tout choix structurant (langage, architecture, dépendance importante, format d'export, système cible), changement de périmètre, refonte ou suppression importante.

## 4. Règles de programmation

- Rechercher la simplicité, la modularité, des interfaces explicites et des dépendances minimales.
- Réutiliser les mécanismes existants lorsqu'ils répondent aux exigences ; ne pas réinventer inutilement les instruments de mesure.
- Utiliser des noms explicites, documenter les calculs et gérer les erreurs sans les masquer.
- Ne pas réécrire des composants fonctionnels lorsqu'une correction ciblée suffit.
- Ne pas introduire de fonctionnalité hors périmètre, d'interface graphique ou d'IA intégrée sans validation.
- Ne jamais écraser les modifications de l'utilisateur, exposer des secrets ou exécuter des opérations destructrices sans autorisation.

## 5. Rigueur scientifique

- Distinguer faits établis, hypothèses, estimations et résultats effectivement vérifiés. Ne jamais inventer une mesure, une référence ou un résultat.
- Associer chaque résultat à sa source, son unité, sa méthode, son périmètre, ses conditions, ses calculs et ses limites.
- Distinguer les statuts mesuré, calculé, estimé, indisponible et non applicable. Ne jamais substituer silencieusement zéro à une mesure absente.
- Séparer conversion, transformation et recherche par une méthode justifiée ; distinguer recherche et exécution de la solution retenue.
- Éviter les doubles comptages et les additions de grandeurs incompatibles. Ne pas présenter une énergie partielle comme celle de la machine entière.
- Contrôler les entrées, l'équivalence des résultats, les répétitions, la variabilité et l'effet des instruments. Fixer les seuils d'acceptation avant les essais de validation.
- Les données simulées sont réservées aux tests et doivent être clairement identifiées. Une optimisation proposée par une IA reste une hypothèse tant qu'elle n'a pas été vérifiée expérimentalement.

## 6. Tests et validation

- Prévoir des tests unitaires, d'intégration, de non-régression, de calcul, de gestion des erreurs et de conformité de l'export selon les besoins.
- Vérifier la précision et la reproductibilité par des expériences contrôlées et, lorsque possible, des références connues ou instruments indépendants.
- Distinguer validation logicielle automatisée et validation scientifique sur le matériel réel de l'utilisateur. Un test dans le cloud ne valide pas à lui seul les compteurs physiques de son ordinateur.
- Ne jamais déclarer un test exécuté ou réussi sans preuve d'exécution. Signaler les tests non exécutés et leurs raisons.
- Une fonctionnalité indisponible ne peut pas être déclarée validée. La validation globale exige les six coûts effectivement couverts et un export vérifiable conformément au cahier des charges.

## 7. Git, GitHub et distribution

- Travailler par modifications limitées, traçables et cohérentes. Préserver l'historique Git.
- Proposer les changements dans une branche dédiée et une pull request lorsque l'environnement le permet. Ne pas fusionner dans la branche principale ni publier une version sans autorisation.
- Après validation de la stratégie de distribution, utiliser GitHub Actions pour automatiser les tests et la construction ou le conditionnement du logiciel selon la technologie retenue.
- Après accord, publier les versions téléchargeables et numérotées via GitHub Releases. Ne pas présenter une version non validée comme stable.
- Fournir des instructions simples pour télécharger, lancer et tester chaque version sur l'ordinateur cible. Préciser les prérequis et les limites.
- Respecter les quotas gratuits et signaler toute limitation empêchant l'automatisation.

## 8. Documentation et continuité

- Maintenir une documentation minimale et versionnée des décisions validées, de l'architecture, des protocoles, des tests, des problèmes connus et des prochaines tâches.
- Garder le code, les tests et la documentation cohérents. Ne pas dépendre exclusivement de la mémoire des conversations.
- Ne pas multiplier les documents inutilement. Préserver le rôle de `README.md` comme présentation du projet.
- En cas d'ambiguïté importante ou de blocage, exposer les faits, proposer des options et attendre la décision du responsable plutôt que d'inventer une solution.
