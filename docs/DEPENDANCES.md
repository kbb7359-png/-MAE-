# Dépendances et distribution

**Statut :** référence documentaire intégrée, en revue ; conception non implémentée. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source : dossier de reprise du 3 décembre 2026, annexe A (sections reprises ci-dessous) et annexe C (audit).

## Décisions technologiques retenues

ChatGPT a reçu l'autorisation de prendre les décisions techniques suivantes.

- Langage principal : Python 3.13.
- Python 3.14 : compatibilité secondaire à tester.
- Architecture : modulaire et adaptative.
- Interface utilisateur initiale : ligne de commande.
- Acquisition portable : psutil.
- Validation JSON : jsonschema.
- Calculs scientifiques : bibliothèques standard Python.
- Format d'export : JSON UTF-8.
- Schéma : JSON Schema 2020-12.
- Tests : pytest.
- Qualité du code : Ruff.
- Audit des dépendances : pip-audit.
- Création d'exécutables : PyInstaller, sous réserve de vérification.
- Hébergement : GitHub.
- Automatisation : GitHub Actions.
- Licence retenue : Apache 2.0.
- Systèmes cibles : Windows, Linux et macOS selon les capacités démontrées.
- Développement progressif : Alpha, Bêta, V1.0.

Python 3.13 a été préféré à Python 3.14 par prudence concernant la compatibilité des dépendances. Aucun benchmark n'a encore démontré la supériorité de ce choix.

Bibliothèques standard envisagées :

- time
- statistics
- math
- subprocess
- platform
- ctypes
- json
- hashlib
- argparse
- logging
- dataclasses
- typing

Éviter NumPy, pandas, SciPy et les frameworks lourds tant qu'une nécessité n'est pas démontrée.

Les deux dépendances directes d'exécution initialement envisagées sont psutil et jsonschema. Leurs dépendances transitives doivent également être auditées.

---

## Gestion des dépendances

Règles DEP-01 à DEP-09 (correction C01 : neuf règles étaient annoncées sous huit identifiants) :

- DEP-01 : Justifier chaque dépendance.
- DEP-02 : Vérifier les versions et compatibilités.
- DEP-03 : Verrouiller les versions et empreintes lorsque pertinent.
- DEP-04 : Vérifier les licences.
- DEP-05 : Vérifier les vulnérabilités connues.
- DEP-06 : Éviter les mises à jour incontrôlées.
- DEP-07 : Maintenir un fonctionnement local.
- DEP-08 : Prévoir un inventaire des composants logiciels, notamment un SBOM avant distribution.
- DEP-09 : Mesurer les performances avant d'ajouter de la complexité.

Informations de licence identifiées, à vérifier sur les versions effectivement utilisées :

- Python : licence PSF et licences associées.
- psutil : BSD 3-Clause.
- jsonschema : MIT.
- pytest : MIT.
- hwloc : BSD 3-Clause.
- pip-audit : Apache 2.0.
- PyInstaller : GPL avec exception de distribution et licences complémentaires pour certains fichiers.

L'audit complet des licences, dépendances transitives, instruments optionnels et versions reste à réaliser.

Ne pas présenter cet inventaire préliminaire comme un audit juridique achevé.

---

## Contrôles avant intégration

Pour chaque version directe, transitive et optionnelle : consigner version, provenance, empreinte si pertinente, licence, compatibilité OS/Python, vulnérabilités et justification. Ruff : licence à vérifier. PyInstaller : outil de packaging, pas compilateur universel ; vérifier les licences de tous les composants distribués. Produire un SBOM avant distribution. Vérifier les conditions de gratuité GitHub Actions et de distribution avant usage ; aucune dépense autorisée. Aucune version exacte ni audit exhaustif confirmé ici.

Références de vérification : [Python](https://docs.python.org/3.13/), [psutil](https://psutil.readthedocs.io/), [jsonschema](https://python-jsonschema.readthedocs.io/), [PyInstaller](https://pyinstaller.org/), [Ruff](https://docs.astral.sh/ruff/). Ces liens sont des points de contrôle, pas un audit de versions.

Distribution gratuite prévue pour MAE ; vérifier les conditions des services tiers avant usage, sans promesse de gratuité permanente.

## Classification opérationnelle
- Exécution initiale : psutil, jsonschema (versions à vérifier).
- Développement et contrôle : pytest, Ruff, pip-audit.
- Distribution conditionnelle : PyInstaller.
- Instruments spécialisés : optionnels, selon sondage et audit (INSTRUMENTS.md).
