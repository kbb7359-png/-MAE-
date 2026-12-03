# D01-A — Prévol et reprise

Statut historique : **partiel**, sur `a35ba2feda163d8d4e6e883c1ae786e8462dec89`. Ce document reprend les observations D01-A du 3 décembre 2026.

| Contrôle réellement effectué | Observation |
|---|---|
| Connecteur GitHub et `git ls-remote … refs/heads/main` | Même SHA. Premier accès Git direct en échec DNS, puis lecture réussie après autorisation réseau. [Commit](https://github.com/kbb7359-png/-MAE-/commit/a35ba2feda163d8d4e6e883c1ae786e8462dec89) |
| GitHub Actions | Contrôle documentaire réussi sur le SHA de référence. [Exécution 47103207273](https://github.com/kbb7359-png/-MAE-/actions/runs/47103207273) |
| Informations système, `git --version` et version PowerShell | Session locale Windows build 10.0.26300, OS et processus x64, PowerShell 7.6.9, Git 2.56.0.windows.4. Écriture limitée à l'espace de travail. |
| `python --version`, `py -0p`, recherches dans les commandes, le registre et les emplacements standards | Alias inaccessible, lanceur absent, aucun CPython utilisable trouvé. |
| `git status --short --branch` | Copie historique sur codex/configuration, avec .github/workflows/verification.yml déjà indexé. Cette copie est hors du travail documentaire D01-B2. |
| Lectures des API publiques | GitHub, PyPI et OSV ont répondu. GitHub API core : 60 requêtes restantes au relevé. Quotas Codex et stockage Actions restant non établis. |

Candidats relevés sur métadonnées : CPython 3.13.18 (PSF et licences associées, distribution amont sous forme de sources), 3.14.10 pour la cible secondaire, psutil 7.2.2 (BSD-3-Clause), jsonschema 4.26.0 (MIT), pytest 9.2.0 et Ruff 0.17.6 (MIT), pip-audit 2.10.1 (Apache-2.0), PyInstaller 6.22.3 (GPL avec exception et Apache-2.0 pour certains fichiers). Le graphe déclaré, les licences et les distributions disponibles ont été examinés. PyPI et OSV n'ont renvoyé aucun avis sur les versions PyPI interrogées. Ce relevé est daté et ne remplace ni la résolution par cible ni l'audit des composants effectivement distribués. [PyPI](https://docs.pypi.org/api/json/) · [OSV](https://google.github.io/osv.dev/) · [Python 3.13.18](https://www.python.org/downloads/release/python-31318/) · [Licence PyInstaller](https://pyinstaller.org/en/stable/license.html)

**Reprise après autorisation.** Obtenir un CPython 3.13 maintenu et exécutable. Vérifier sa version, puis résoudre les dépendances par cible, vérifier versions, empreintes, licences et avis avant les essais d'installation et d'import. Python 3.14 reste à tester. Aucun paquet installé, import testé, essai physique ou validation sur le PC pendant le prévol.

**F06 reste ouverte.** L'environnement d'exécution de Codex et le contrôle GitHub Actions ne caractérisent pas le banc de mesure. Il reste à démontrer la couverture de la machine entière, la continuité et la disponibilité d'une référence indépendante appropriée sur le PC. Vérifications physiques uniquement sur autorisation. [Instruments](INSTRUMENTS.md) · [Critères](VALIDATION.md)
