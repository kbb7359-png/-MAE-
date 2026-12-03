# Export scientifique

**Statut :** référence documentaire intégrée, en revue ; conception non implémentée. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source : dossier de reprise du 3 décembre 2026, annexe A (sections reprises ci-dessous) et annexe C (audit).

## Format d'export scientifique

MAE doit produire un seul fichier JSON autonome.

Caractéristiques retenues :

- JSON.
- UTF-8.
- JSON Schema 2020-12.
- Version initiale du schéma envisagée : 1.0.0.
- JSON indenté.
- Aucune dépendance à un service externe.
- Aucune compression obligatoire.
- Aucune information externe indispensable à la compréhension des résultats essentiels.

Douze sections obligatoires :

1. schema_version
2. metadata
3. environment
4. protocol
5. instruments
6. runs
7. raw_data
8. calculations
9. results
10. uncertainties
11. validation
12. reproduction

Le fichier doit contenir notamment :

- Identifiant, objectif, date et conditions.
- Programme ou opération étudiée.
- Entrées, versions et paramètres.
- Critères d'équivalence.
- Matériel et système.
- Instruments et configuration.
- Données brutes pertinentes.
- Répétitions et provenance.
- Résultats des six catégories.
- Unités et périmètres.
- Formules, variables et étapes de calcul.
- Incertitudes et limitations.
- Informations nécessaires à la reproduction.

---

## Structure d'un résultat scientifique

Champs conceptuels retenus :

- id
- category
- quantity
- definition
- value
- unit
- status
- scope
- run_id
- phase_id
- instrument_ids
- raw_data_ids
- calculation_id
- uncertainty_id
- limitations

Cinq statuts :

- measured : mesurée.
- calculated : calculée.
- estimated : estimée.
- unavailable : indisponible.
- not_applicable : non applicable.

Une valeur indisponible doit être représentée par null, jamais par un zéro artificiel.

Un résultat calculé à partir d'une estimation doit conserver son caractère estimatif.

Les données brutes doivent conserver leur définition et leur unité natives.

Les références entre identifiants doivent être vérifiables.

---

## Unités et précision numérique

Unités normalisées envisagées :

- Information : B.
- Durée : s.
- Horodatage monotone : ns.
- Occupation cumulée : B.s.
- Énergie : J.
- Puissance : W.
- Débit : B/s.
- Fréquence : Hz.
- Cycles : nombre entier.
- Instructions : nombre entier.
- Opérations : nombre entier.
- Candidats : nombre entier.

Les compteurs entiers de grande taille doivent être sérialisés sans perte de précision.

L'utilisation de chaînes décimales pour certains grands entiers est envisagée, avec une convention explicite dans le schéma.

Ne pas autoriser les valeurs numériques JSON non conformes, telles que NaN ou Infinity.

---

## Comparaison des solutions

Pour une grandeur dont la diminution est recherchée :

G = [(C_A − C_B) / C_A] × 100

Si C_A = 0, le gain relatif est non calculable.

La différence absolue peut être conservée lorsque pertinente.

Les comparaisons doivent tenir compte :

- De l'équivalence.
- Des conditions expérimentales.
- Des périmètres.
- De la couverture.
- Des incertitudes.
- Des limitations.

Ne pas conclure à une amélioration scientifiquement établie lorsque les données ne permettent pas de la soutenir.

---

## Trois niveaux de validation de l'export

V01 : validation structurelle.

- Syntaxe JSON.
- Types.
- Champs obligatoires.
- Conformité au schéma.

V02 : validation logique.

- Identifiants.
- Références.
- Unités.
- Cohérence des valeurs.
- Traçabilité.

V03 : validation scientifique.

- Équivalence.
- Incertitudes.
- Périmètres.
- Critères expérimentaux.
- Couverture des exigences.

Un fichier peut être structurellement valide tout en contenant une expérience scientifiquement non validée.

Il faut conserver les expériences ayant échoué.

---

## Règles d'export

EXPORT-01 : format versionné indépendamment du logiciel.

EXPORT-02 : aucun lien externe indispensable.

EXPORT-03 : aucune perte silencieuse de données.

EXPORT-04 : aucun résultat numérique fictif.

EXPORT-05 : aucun code exécutable dans les formules.

EXPORT-06 : aucun transfert automatique vers une IA.

EXPORT-07 : exclusion des informations personnelles non nécessaires.

EXPORT-08 : conservation de la provenance.

EXPORT-09 : écriture sécurisée du fichier.

EXPORT-10 : documentation publique du schéma.

Attention : les règles d'export avaient initialement reçu des identifiants EXP-01 à EXP-10. Elles ont été renommées EXPORT-01 à EXPORT-10 pour éviter toute confusion avec les protocoles expérimentaux.

Aucune limite arbitraire de taille n'a été retenue. Le volume des acquisitions doit être maîtrisé dès la configuration.

Les limites de traitement des IA externes devront être testées.

---

## Compléments issus de l’audit

Distinguer statut de valeur et statut de validation ; not_applicable ne dispense pas de satisfaire une fonction obligatoire. Formaliser le modèle d’incertitude associé à uncertainty_id, les cardinalités et la classification des intégrations approximatives. Conserver les échecs et interruptions. Écriture atomique proposée, à tester. Vérifier la lisibilité humaine et l’interprétation par une IA externe, sans transfert automatique. Schéma définitif, convention des grands entiers et limites de volume à tester.

Références normatives du format : [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), [JSON Schema 2020-12](https://json-schema.org/draft/2020-12).

## Modèle d’incertitude proposé
UncertaintyRecord : id, metric_id, method, contributions (source, type A/B, unité, valeur standard, hypothèses), covariances si pertinentes, combined_standard_uncertainty, expanded_uncertainty, coverage_factor, coverage_conditions, limitations, status. Les valeurs inconnues restent null avec justification. Contrat conceptuel à formaliser, non schéma validé. Voir METROLOGIE.md pour les formules.

## Complément — traçabilité des interruptions

Proposition à formaliser dans le schéma : associer aux segments d'acquisition l'identité et la génération du compteur, bornes temporelles, unité native, plage, erreurs, lacunes, couverture et références brutes. Associer aux résultats les budgets d'incertitude et décisions de validation décrits dans METROLOGIE.md et VALIDATION.md. Une valeur partielle doit garder son périmètre réel ; une valeur globale indisponible reste null. Aucun changement de format définitif n'est imposé ici.

## Contrats à formaliser
Avant implémentation : types, cardinalités, références, grands entiers, statuts et règles de couverture ; avant validation officielle : critères de VALIDATION.md. Le schéma conceptuel ne constitue pas un schéma exécutable validé.
