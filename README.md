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

Référentiel documentaire consolidé ; préparation des missions Codex. Aucun logiciel utilisable ni commande d'installation validée à ce stade. Sept protocoles conçus, aucune validation physique établie. Python 3.13 et CLI envisagés ; Windows, Linux et macOS sous réserve de capacités et essais réels. Aucun matériel supplémentaire payant imposé. L'énergie globale demeure un risque critique.

## Références

- [Cahier des charges](CAHIER_DES_CHARGES.md) : référence prioritaire, version initiale validée le 3 décembre 2026.
- [Instructions](AGENTS.md) et [feuille de route](docs/ROADMAP.md).
- [Recherches](docs/RECHERCHES.md), [métrologie](docs/METROLOGIE.md), [instruments](docs/INSTRUMENTS.md), [décisions](docs/DECISIONS.md).
- [Architecture](docs/ARCHITECTURE.md), [dépendances](docs/DEPENDANCES.md), [sécurité](docs/SECURITE.md), [export](docs/EXPORT.md).
- [Protocoles](docs/PROTOCOLES.md), [validation](docs/VALIDATION.md).
- [Historique](CHANGELOG.md), [licence](LICENSE).

Licence retenue : Apache 2.0 ; audit des composants avant distribution. Les seize documents de référence sont intégrés dans main (PR #2 fusionnée, commit `2db2a15`). Le [plan des missions Codex](docs/MISSIONS_CODEX.md) précise les jalons et autorisations. Ceci n'est pas une annonce de disponibilité.
