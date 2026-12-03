# MAE — Instructions obligatoires

## Autorité et périmètre
Lire intégralement CAHIER_DES_CHARGES.md, README.md et les documents pertinents avant intervention. Le cahier est prioritaire. Respecter les six coûts et l'export unique ; aucune modification du cahier ni extension de périmètre sans autorisation explicite. Le responsable valide les choix structurants et chaque phase ; expliquer en français clair les choix et manipulations. Privilégier les outils gratuits et open source ; aucune dépense, service payant ou matériel supplémentaire imposé sans accord.

## Hiérarchie des références
Le cahier fixe les exigences ; AGENTS fixe les règles de travail ; DECISIONS consigne les choix et leur statut ; ROADMAP fixe les jalons. METROLOGIE fait référence pour les calculs, INSTRUMENTS pour les capacités, VALIDATION pour les critères. RECHERCHES conserve les archives et sources : ses anciennes consignes ne sont pas des missions actives. En cas de conflit, signaler et demander arbitrage. Le cahier a été validé formellement par le responsable le 3 décembre 2026 ; les fondations et l'architecture restent à valider avant développement.

## Responsabilités et ordre
ChatGPT consolide, audite et intègre les seize documents avant les missions de développement Codex. Codex exécute les missions autorisées ; GitHub est le référentiel ; le responsable autorise les fusions, publications et essais physiques. La délégation technique ne supprime pas ces autorisations.
1. Cadrer les exigences et identifier l'environnement réel.
2. Définir métriques, unités, méthodes, incertitudes, protocoles et critères.
3. Vérifier faisabilité et instruments, essais minimaux autorisés si nécessaire.
4. Proposer architecture minimale, interfaces, modèle de données, tests et export.
5. Développer par incréments vérifiables.
6. Valider fonctionnement, mesures physiques et export externe.
Ne pas programmer le prototype avant validation des fondements et de l'architecture. Ne pas changer de phase sans accord. Les essais de faisabilité ne constituent pas une implémentation définitive.

## Cycle de mission
Examiner dépôt, décisions, instructions et tests ; définir besoin, périmètre, fichiers, risques et critères. Pour tout choix important, vérifier sources, alternatives, limites, licences et compatibilités ; proposer et attendre accord. Implémenter uniquement la tâche autorisée, examiner le diff, exécuter les tests accessibles, corriger les régressions et documenter. Une décision mineure réversible est possible dans le périmètre approuvé, à signaler si elle affecte le résultat. Les choix déjà délégués dans docs/DECISIONS.md et confirmés par le responsable ne nécessitent pas de nouvel arbitrage à chaque mission ; vérifier leurs préconditions et signaler tout écart. Accord préalable pour choix structurant non confirmé, changement de langage, architecture, dépendance importante, format, cible, refonte ou suppression importante. Le [plan des missions](docs/MISSIONS_CODEX.md) ne vaut pas autorisation d'exécution.
Rapport : mission, fichiers, décisions, commandes réellement exécutées, tests réussis/échoués/non exécutés et raisons, preuves, limitations, risques, reste, branche/commit/PR, instructions d'essai physique et prochaine action. Aucun succès simulé.

## Programmation et sécurité
Simplicité, modularité, interfaces explicites, dépendances minimales ; réutiliser les instruments adaptés. Noms explicites, calculs documentés, erreurs non masquées. Pas de réécriture inutile, GUI ou IA intégrée sans validation. Ne jamais écraser les modifications utilisateur, exposer des secrets ou exécuter une opération destructive sans autorisation. Respecter docs/SECURITE.md.

## Rigueur et validation
Distinguer faits, hypothèses, estimations, simulations et preuves. Chaque résultat : source, unité, méthode, périmètre, conditions, calculs et limites. Statuts mesuré/calculé/estimé/indisponible/non applicable ; pas de zéro fictif. Séparer conversion, transformation, recherche et exécution retenue. Éviter doubles comptages et grandeurs incompatibles ; énergie partielle distincte de l'ensemble. Contrôler entrées, équivalence, répétitions, variabilité, surcoût ; figer seuils avant validation officielle. Une suggestion IA reste hypothèse jusqu'à vérification.
Tests unitaires, intégration, régression, calculs, erreurs, export ; précision et reproductibilité par expériences contrôlées et références appropriées. Cloud distinct de validation physique. Aucun test déclaré exécuté/réussi sans preuve ; indisponibilité ne vaut pas validation. Les six coûts et l'export vérifiable sont indispensables à la conformité.

## GitHub et distribution
Branche dédiée, modifications limitées, historique préservé, PR et revue. Aucune fusion ni publication sans accord. GitHub Actions pour tests et conditionnement après validation de stratégie ; GitHub Releases numérotées après accord. Ne pas qualifier une version non validée de stable. Instructions simples de téléchargement, lancement et essais, prérequis et limites. Respecter quotas gratuits, signaler blocages. Aucun runner public auto-hébergé sur le PC utilisateur.

## Documentation
DOC-01 justifier décisions ; DOC-02 rendre affirmations vérifiables ; DOC-03 documenter formules ; DOC-04 conserver provenance ; DOC-05 signaler limites ; DOC-06 actualiser documentation lors des changements ; DOC-07 ne jamais inventer de résultat ; DOC-08 ne jamais déclarer réussi un test non exécuté ; DOC-09 distinguer simulation et mesure ; DOC-10 priorité au cahier. Un emplacement principal par connaissance, renvois plutôt que duplication. Preuves publiables dans evidence/, données sensibles/volumineuses locales. Garder code, tests et documentation cohérents ; ne pas dépendre de la mémoire des conversations. En cas de blocage important, exposer faits et options, attendre décision.
