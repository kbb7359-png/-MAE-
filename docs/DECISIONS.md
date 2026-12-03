# Registre des décisions

**Statut :** référence documentaire intégrée, en revue ; conception non implémentée. Aucun résultat physique établi. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source interne : dossier autonome de reprise du 3 décembre 2026, annexe C (audit), sections indiquées ci-dessous. Les références historiques ne constituent pas une preuve de consultation actuelle.

## Décisions et alternatives

Origine historique : A §12,32, H/A02–A03.

L’utilisateur a explicitement délégué les choix techniques à ChatGPT pour maximiser faisabilité, fiabilité et maintenance sans dépenses supplémentaires. Les décisions ne sont pas des preuves expérimentales. 

### Registre des quinze décisions

- **DEC-001** — Python 3.13 principal, 3.14 secondaire à tester. Historiquement 3.14 avait été envisagé comme principal ; décision ultérieure inversée par prudence de compatibilité. Aucun benchmark ni audit exhaustif ne démontre sa supériorité.

- **DEC-002** — architecture modulaire adaptative : éviter code spécifique à un PC, faciliter maintenance.

- **DEC-003** — instruments interchangeables : isoler particularités matérielles, tests simulés et extensions.

- **DEC-004** — dépendances minimales : réduire maintenance, surface de risque et coûts.

- **DEC-005** — JSON UTF-8 et JSON Schema 2020-12 : structure contrôlable, lisibilité, traçabilité ; volume et précision numérique à tester.

- **DEC-006** — CLI initiale : simplicité, automatisation et faible complexité ; ergonomie pour non-programmeur à tester.

- **DEC-007** — Apache 2.0 : licence permissive retenue, audit des composants avant distribution ; justification juridique détaillée non retrouvée.

- **DEC-008** — Windows/Linux/macOS conditionnels : adaptation réelle, pas promesse universelle.

- **DEC-009** — pas de score global arbitraire : grandeurs différentes et recouvrements.

- **DEC-010** — brut conservé : vérifiabilité.

- **DEC-011** — local, sans IA intégrée : confidentialité, coût, cahier.

- **DEC-012** — Alpha/Bêta/V1.0 : réduire progressivement les risques.

- **DEC-013** — validation physique distincte : tests cloud ne valident pas capteurs réels.

- **DEC-014** — budget supplémentaire nul : contrainte utilisateur.

- **DEC-015** — documentation publique versionnée : continuité, transparence, reproductibilité.

Alternatives : développement spécifique PC rejeté (incompatible adaptation) ; Python 3.14 principal différé (prudence, pas benchmark) ; généralisation des composants natifs différée (complexité, portabilité) ; NumPy/pandas/SciPy différés (calculs initiaux standard suffisants en conception, nécessité à démontrer) ; hwloc obligatoire non retenu (spécialisation) ; Perfetto/OpenTelemetry obligatoires non retenus (complexité, marqueurs simples) ; CodeCarbon comme référence globale directe non retenu (estimations/périmètres) ; IA intégrée et modification automatique hors exigences V1 ; runner public sur PC rejeté (sécurité) ; score global unique rejeté (absence de justification scientifique). Avantages potentiels des bibliothèques lourdes : calcul vectorisé, traitement tabulaire, statistiques avancées ; non nécessaires à ce stade, cette formulation est une analyse complémentaire, pas un benchmark historique. Les comparaisons originales entre langages, leur liste exacte et éventuels critères pondérés sont NV : ne pas inventer un comparatif Rust/C++/Go en le présentant comme historique.

## Autorisations

Les décisions techniques restent révisables sur preuve. Toute modification du cahier, dépense, fusion ou publication requiert l’autorisation utilisateur. La validation de la feuille de route ne vaut pas validation physique.

## Statut des décisions
DEC-001 à DEC-015 : choix de conception délégués et documentés, non preuves de faisabilité. Leur mise en œuvre reste soumise aux jalons et autorisations d’AGENTS.md. Aucun choix n’est présenté comme individuellement approuvé sans preuve ; versions, contrats et compatibilités restent à vérifier.
