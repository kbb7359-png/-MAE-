# Architecture logicielle

**Statut :** brouillon documentaire, non implémenté. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source : dossier de reprise du 3 décembre 2026, annexe A (sections reprises ci-dessous) et annexe C (audit).

## 14. Architecture logicielle

Neuf modules principaux ont été retenus.

### environment

Détection du système, du matériel, des versions et des capacités.

### instruments

Registre, détection et sélection des instruments compatibles.

### acquisition

Collecte des échantillons, événements, compteurs et données brutes.

### experiment

Gestion des expériences, configurations, exécutions, répétitions et phases.

### models

Structures de données communes et contrats internes.

### metrics

Noyau scientifique indépendant du système, comprenant F01 à F06.

### validation

Contrôles scientifiques, équivalence, incertitudes et critères d'acceptation.

### export

Construction et validation du fichier JSON autonome.

### cli

Interface utilisateur en ligne de commande.

Le module experiment coordonne les expériences.

Le module models est partagé par les autres modules.

Le noyau metrics ne doit pas accéder directement au matériel.

Éviter les dépendances circulaires.

Utiliser principalement dataclasses et typing.Protocol pour définir les structures et interfaces.

---

## 15. Interface universelle des instruments

Fonctions conceptuelles retenues :

- probe()
- capabilities()
- configure()
- start()
- sample()
- stop()
- close()

Les instruments événementiels pourront fournir des lots d'événements.

Les signatures exactes devront être formalisées pendant les premières missions techniques.

Les ressources doivent être libérées même en cas d'erreur.

Les instruments doivent pouvoir signaler :

- Absence matérielle.
- Absence logicielle.
- Permission insuffisante.
- Compteur incohérent.
- Données manquantes.
- Acquisition interrompue.
- Erreur technique.

Une défaillance facultative ne doit pas nécessairement interrompre toute l'expérience, mais peut empêcher sa validation scientifique complète.

---

## 16. Structures de données communes

Dix structures principales sont envisagées :

- EnvironmentProfile
- InstrumentCapability
- ExperimentConfig
- RunRecord
- PhaseRecord
- RawSample
- MetricResult
- CalculationTrace
- ValidationReport
- ExperimentReport

Chaque structure doit disposer des identifiants nécessaires à la traçabilité.

Exemple :

RAW-001 : compteur initial.

RAW-002 : compteur final.

CALC-001 : calcul de la différence à partir de RAW-001 et RAW-002.

METRIC-001 : résultat associé à CALC-001.

Le résultat doit pouvoir être vérifié à partir des données brutes.

---

## 17. Organisation du code envisagée

src/mae/

- cli/
- environment/
- experiment/
- acquisition/
- models/
- instruments/
  - base.py
  - registry.py
  - portable/
  - windows/
  - linux/
  - macos/
- metrics/
  - f01_storage.py
  - f02_transfer.py
  - f03_transformation.py
  - f04_conversion.py
  - f05_optimization.py
  - f06_energy.py
- validation/
- export/

Autres dossiers :

- tests/
- experiments/
- schemas/
- examples/
- docs/
- evidence/
- .github/workflows/

Fichiers principaux :

- pyproject.toml
- README.md
- AGENTS.md
- CAHIER_DES_CHARGES.md
- LICENSE
- CHANGELOG.md

Créer les fichiers progressivement selon les besoins.

Ne pas générer artificiellement des dizaines de fichiers vides.

---

## 18. Règles architecturales

INT-01 : interfaces communes et typées.

INT-02 : absence de dépendances circulaires.

INT-03 : noyau scientifique indépendant du système.

INT-04 : aucun accès matériel direct depuis les calculs.

INT-05 : conservation des données brutes.

INT-06 : traçabilité par identifiants uniques.

INT-07 : gestion explicite des erreurs.

INT-08 : libération systématique des ressources.

INT-09 : tests avec instruments simulés.

INT-10 : aucun instrument matériel spécifique obligatoire pour démarrer MAE.

INT-11 : interfaces versionnées et documentées.

INT-12 : aucune simulation présentée comme une mesure réelle.

---

## Compléments proposés à formaliser

Cycle de vie explicite, nettoyage idempotent, identité processus PID et instant de création, horodatage encadré, pertes signalées, brut immuable et calculs déterministes. Les signatures, types, cardinalités, transitions et règles de concurrence restent à spécifier. Les anciennes règles ARC ne sont pas intégralement récupérables. Voir [INSTRUMENTS.md](INSTRUMENTS.md), [METROLOGIE.md](METROLOGIE.md) et [EXPORT.md](EXPORT.md).


## Limite historique
Les formulations originales ARC-01 à ARC-10 ne sont pas intégralement récupérables ; aucune correspondance exacte avec INT-01 à INT-12 n’est affirmée.
