# MAE — Mesure, Analyse et Évaluation

Instrument expérimental neutre, indépendant de Neo-language, destiné à mesurer et documenter les coûts informatiques de solutions équivalentes.

## Exigences

| Fonction | Coût étudié |
|---|---|
| F01 | Stockage de l'information |
| F02 | Déplacement |
| F03 | Transformation |
| F04 | Conversion |
| F05 | Recherche d'une meilleure solution |
| F06 | Coût énergétique de l'ensemble |

L'utilisateur définit une expérience ; MAE acquiert les données, calcule et valide les résultats, puis produit un fichier autonome (JSON retenu comme choix technique) lisible par un humain et une IA externe. L'utilisateur transmet manuellement ce fichier ; les optimisations proposées doivent être vérifiées expérimentalement. Aucune IA intégrée ni modification automatique des programmes n'est exigée en V1.

## État et utilisation

Référentiel documentaire consolidé ; préparation des missions Codex. Le socle D01-C fournit l'installation du paquet et les contrôles de développement. Sept protocoles conçus, aucune validation physique établie. Python 3.13 et CLI envisagés ; Windows, Linux et macOS sous réserve de capacités et essais réels. Aucun matériel supplémentaire payant imposé. L'énergie globale demeure un risque critique.

## Installer et vérifier le socle

Depuis la racine du dépôt, avec un CPython 3.13 maintenu :

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import mae; print(mae.__version__)"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Sous Linux ou macOS, utiliser `./.venv/bin/python` à la place du chemin Windows. Le verrou couvre Windows x64, Linux x64 et macOS ARM64. Python 3.14 est la cible secondaire. Le paquet installé n'a aucune dépendance d'exécution à cette étape. Ces contrôles vérifient la construction, l'import et les outils de développement. Les mesures physiques restent à valider séparément.

## Références

- [Cahier des charges](CAHIER_DES_CHARGES.md) : référence prioritaire, version initiale validée le 3 décembre 2026.
- [Instructions](AGENTS.md) et [feuille de route](docs/ROADMAP.md).
- [Recherches](docs/RECHERCHES.md), [métrologie](docs/METROLOGIE.md), [instruments](docs/INSTRUMENTS.md), [décisions](docs/DECISIONS.md).
- [Architecture](docs/ARCHITECTURE.md), [dépendances](docs/DEPENDANCES.md), [sécurité](docs/SECURITE.md), [export](docs/EXPORT.md).
- [Protocoles](docs/PROTOCOLES.md), [validation](docs/VALIDATION.md).
- [Historique](CHANGELOG.md), [licence](LICENSE).

Licence retenue : Apache 2.0 ; audit des composants avant distribution. Les seize documents de référence sont intégrés dans main (PR #2 fusionnée, commit `2db2a15`). Le [plan des missions Codex](docs/MISSIONS_CODEX.md) précise les jalons et autorisations. Ceci n'est pas une annonce de disponibilité.
