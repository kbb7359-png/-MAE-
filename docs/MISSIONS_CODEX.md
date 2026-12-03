# Plan des missions Codex — MAE V1

Statut : étape 12 validée par le responsable, étape 13 engagée en phase de fondations. Référence de départ D01-B2 sur main : `a35ba2feda163d8d4e6e883c1ae786e8462dec89`. La revue des fondations et leur validation précèdent toute autorisation de développement. Le cahier des charges prime ; sa validation formelle a été donnée le 3 décembre 2026. Aucune preuve physique n'est revendiquée.

## Règles communes

Lire [AGENTS.md](../AGENTS.md), [cahier des charges](../CAHIER_DES_CHARGES.md), [DECISIONS.md](DECISIONS.md), [ROADMAP.md](ROADMAP.md) et les références de la mission. Une mission à la fois, branche codex/dNN-description depuis main à jour, PR avec diff et preuves ; aucune fusion sans accord. Pas de dépense, élévation de privilèges, pilote automatique, IA intégrée, transfert automatique, modification du cahier ni suppression majeure. Ne pas inventer de mesure ou de test. Utiliser les choix délégués sous réserve de confirmation des jalons ; signaler les incompatibilités avant de changer de stratégie. Aucun développement avant validation du cahier, des fondations et de l'architecture.

Rapport obligatoire : ID, commit de départ, objectif, fichiers, décisions et sources, commandes réellement exécutées, attendu/observé, tests réussis/échoués/non exécutés avec motif, risques, limites, preuves, branche/commit/PR et prochaine action. Aucun succès simulé. Tests physiques séparés des tests cloud. Les validations de mission internes ne remplacent pas les validations des étapes 13–16 par le responsable.

## D01 — Fondations et prévol (sans code initialement)

Prérequis : étape 12 approuvée ; accès Codex au dépôt confirmé. Lire toutes les références, vérifier branche, environnement réel (OS, architecture, Python 3.13, Git, permissions, accès réseau et quotas), distinguer cloud et PC. Vérifier versions, licences directes/transitives, compatibilités et vulnérabilités des dépendances proposées à partir de sources officielles ; aucune installation avant contrôle. Formaliser les contrats : dix structures, identifiants, unités, statuts, erreurs, cycle de vie des instruments, concurrence, immutabilité, horodatage, schéma JSON et stratégie de tests. Références : ARCHITECTURE, DEPENDANCES, EXPORT, METROLOGIE, VALIDATION, SECURITE. Livrable : rapport de prévol et propositions documentaires en PR, matrice exigences/contrats/tests. Critères : accès démontré, commandes et résultats consignés, contrats cohérents, choix et blocages explicites ; obtenir validation des fondations et architecture avant code. Ne pas créer de prototype. Ensuite seulement, sous autorisation, créer pyproject.toml, src/mae et tests minimaux, configuration de qualité et CI Python avec versions vérifiées. Tester installation locale, import et tests de base ; pas de dossiers vides artificiels.

D01-A est partielle (voir [prévol et reprise](PREVOL_D01_A.md)). D01-B a proposé les contrats et la matrice. D01-B2 les consolide dans [CONTRATS.md](CONTRATS.md) pour revue. D01-C a livré le socle installable (PR nº 5 fusionnée, contrôles post-fusion réussis sur `cbfb1a3f343e30853fad17ca70595a753ef5b3b5`).

## D02 — Adaptation à l'environnement

État : profil et sondages de lecture proposés à revue. Les capacités instrumentales non sondées restent inconnues. L'Alpha reste à valider. Point d'entrée : mae.environment.detect_environment(). L'architecture système est celle signalée par l'OS et le profil distingue l'ABI Python et la largeur du processus. La mémoire observée est de portée système, avec disponibilité instantanée lorsqu'elle est exposée. Le profil indique un contexte cloud lorsque les métadonnées déclaratives `GITHUB_ACTIONS=true` et `RUNNER_ENVIRONMENT=github-hosted` concordent. Pour ce champ, `verified` confirme uniquement la présence de ces déclarations et ne constitue aucune attestation indépendante de l'hébergement. Sans concordance, le contexte reste `unknown`. `PermissionStatus.ALLOWED` signifie uniquement que l'opération de lecture correspondante a réussi. Le résultat ne renseigne ni les droits sur d'autres opérations ou ressources ni la disponibilité d'autres capacités instrumentales.

Prérequis : D01 et autorisation de coder. Références ARCHITECTURE, INSTRUMENTS, SECURITE. Périmètre src/mae/environment, models, tests. Détecter OS, matériel, versions, permissions et capacités sans élévation ; distinguer indisponibilité et erreur. Tests simulés Windows/Linux/macOS, permission refusée, environnement incomplet, et sondage réel accessible. Critère : profil traçable, absence de fausse capacité, pas de promesse de compatibilité non testée.

## D03 — Instrumentation et acquisition

D03-A propose le contrat Python commun dans `mae.instruments.contracts`, le cycle de vie dans `mae.instruments.base` et le registre dans `mae.instruments.registry`. Les adaptateurs de cette étape existent uniquement dans les tests et déclarent une origine synthétique. Le registre compare les grandeurs, périmètres et preuves de sondage. Son choix est explicite et ne réserve pas de ressource. Une permission non vérifiée écarte la capacité. Une lecture de sondage réussie ne garantit pas les droits de configuration ou de collecte.

Les délais sont transmis aux adaptateurs comme échéances monotones en ns. Ils s'appliquent après entrée dans l'appel sérialisé. Un dépassement détecté est signalé, sans promesse de préemption. Le nettoyage dispose d'une nouvelle échéance et peut devoir reprendre via `close()`. Les bilans mis en cache désignent les mêmes observations. Un nouvel appel idempotent ne produit aucune lecture.

D03-B propose deux sources réelles standard en lecture seule et une coordination ponctuelle dans `mae.acquisition.Acquisition`. `time.perf_counter_ns()` fournit un compteur de temps écoulé qui inclut le sommeil. `time.process_time_ns()` fournit un cumul CPU utilisateur et système du seul processus courant, hors sommeil. Les valeurs sont des entiers en ns dont l'origine native est arbitraire. Aucune conversion en durée, cycles, instructions ou énergie n'est effectuée. [Python 3.13](https://docs.python.org/3.13/library/time.html) · [Python 3.14](https://docs.python.org/3.14/library/time.html)

L'identité locale associe le PID à un jeton de durée de vie de l'interpréteur. Le PID est contrôlé à chaque lecture. L'instant OS de création n'est pas sondé et aucun suivi externe ou rapprochement de PID entre exécutions n'est autorisé. Les lectures portent un domaine monotone identifié, des bornes t0/t1, une provenance, un segment et une séquence. Les rapports cumulatifs les relient au run et à la capacité. Les ruptures rendent les segments concernés clos. Une rupture attribuable ferme les seuls flux désignés. Un incident peut désigner plusieurs capacités. Une attribution absente ou incohérente entraîne la fermeture conservatrice de l'instrument. Les lectures diagnostic des flux clos restent distinctes des séries continues. Le rapport d'acquisition référence le bilan d'arrêt d'origine, y compris après reprise du nettoyage. Les séries de lectures du rapport sont cumulatives. Le bilan d'arrêt est une preuve référencée et ses lectures ne constituent pas une seconde collecte. La reprise requiert un nouveau sondage et un nouveau run. Les échéances sont coopératives.

La caractérisation du surcoût reste à préparer sur le banc autorisé : comparer les mêmes opérations avec et sans sondage et acquisition, relever notamment les fenêtres t0/t1 et conserver les répétitions. Aucun seuil ni résultat de caractérisation n'est établi. F06 globale est indisponible avec ces adaptateurs, faute de source couvrant la machine entière, sondée et autorisée. D04 reste en attente de revue et d'autorisation.


Prérequis D02. Références INSTRUMENTS, METROLOGIE, ARCHITECTURE, SECURITE. Périmètre instruments, acquisition, models, tests. Registre, probe/capabilities/configure/start/sample/stop/close, sélection portable puis native selon preuve ; timestamps monotones, identité processus, données brutes, pertes, nettoyage. Tests cycle de vie, erreurs, interruption, reset, débordement, permissions, surcoût pilote ; aucun capteur simulé présenté réel. Critère : acquisition accessible réelle et erreurs explicites, couverture et limites consignées. F06 globale non démontrée reste indisponible.

## D04 — Expériences et protocoles

Prérequis D03. Références PROTOCOLES, ARCHITECTURE, SECURITE. Périmètre experiment, experiments, tests. Configurations, runs, phases, répétitions, équivalence, limites et nettoyage. Implémenter EXP-01 à EXP-07 selon paramètres exacts du document ; EXP-05 six tailles de tampon, EXP-07 acquisition énergétique encadrant les phases. Tests entrées, équivalence, candidats échoués, interruption et séparation des phases. Critère : sept protocoles reproductibles en conception et tests logiciels, pilotes distincts des essais officiels.

## D05 — Noyau scientifique F01–F06

Prérequis D04. Références METROLOGIE, INSTRUMENTS, cahier. Périmètre metrics/f01_storage.py à f06_energy.py, models, tests. Calculs purs sans accès matériel ; unités, provenance, statuts, périmètres, données brutes. Tester valeurs synthétiques, zéro, données absentes, seuil compensation/gain strict, recouvrements, intégration puissance, resets et couverture. Critère : six catégories modélisées et calculs traçables ; aucune agrégation incompatible, aucune énergie partielle qualifiée globale.

## D06 — Métrologie et validation

Prérequis D05. Références METROLOGIE, VALIDATION, PROTOCOLES. Périmètre validation, metrics, tests. Formaliser incertitudes type A/B, covariance, couverture, règles de décision, équivalence et niveaux de preuve. Exécuter cas U01–U08 et VAL-01–VAL-12 selon applicabilité et dépendances ; reporter les cas export à D07. Critère : calculs vérifiés, indéterminé distinct de succès, seuils physiques proposés puis figés avant essais officiels ; aucune validation physique anticipée.

## D07 — Export autonome

Prérequis D06. Références EXPORT, VALIDATION, SECURITE. Périmètre export, schemas, examples, tests. JSON UTF-8, schéma 2020-12, douze sections, références, grands entiers sans perte, statuts, incertitudes, écriture atomique, confidentialité. Tests V01/V02/V03, NaN, identifiants, références, null, interruption, VAL-09/11/12 et lecture humaine. Critère : fichier unique autonome, calculs reproductibles, échec conservé, aucun transfert automatique ; interprétation IA externe manuelle à tester en Bêta.

## D08 — Intégration et CLI

Prérequis D07. Références ARCHITECTURE, PROTOCOLES, EXPORT, SECURITE. Périmètre cli, orchestration, tests, README, CI. Relier modules, commandes documentées, erreurs, codes de sortie, expérience intégrée et export. Tests de bout en bout avec instruments simulés clairement identifiés et instruments réels accessibles ; tests régression, qualité, audit dépendances. Critère : parcours utilisable et traçable, aucune commande fictive, aucun accès matériel non autorisé.

## D09 — Jalon Alpha (étape 13)

Prérequis D08. Références ROADMAP, VALIDATION, DEPENDANCES. Vérifier critères Alpha, matrice F01–F06, tests, CI, limites, documentation de lancement. Tester distribution si stratégie autorisée ; pas de publication sans accord. Livrable : rapport Alpha et PR de corrections ciblées, preuves et liste des indisponibilités. Critère : acquisition réelle accessible, six catégories modélisées, export autonome et tests réussis ; validation physique non implicite. Soumettre étape 13 au responsable.

## D10 — Bêta (étape 14)

Prérequis Alpha validée, autorisation essais physiques. Références PROTOCOLES, METROLOGIE, VALIDATION, ROADMAP. Pilotes sur matériel réel, caractérisation résolution, couverture, fréquence, répétitions, surcoût, incertitude et référence énergétique indépendante ; définir seuils avant essais officiels. Vérifier compatibilités réelles, distribution, lecture humaine et interprétation IA manuelle. Tests et corrections ciblées, preuves anonymisées. Critère : limites et résultats réels consignés, seuils justifiés, aucune dépense ni mesure globale fictive. Soumettre étape 14.

## D11 — Validation officielle et V1 (étapes 15–16)

Prérequis Bêta validée, seuils et protocoles figés, autorisation essais. Exécuter les sept protocoles officiels, vérifier les six fonctions, équivalence, incertitudes, export unique et reproduction. Conserver échecs et preuves. F06 sans couverture globale et référence adaptée bloque conformité V1. Soumettre étape 15 avant finalisation. Après validation : audit dépendances et SBOM, tests distribution et empreintes SHA-256, documentation, version et changelog, PR finale. Publication uniquement sur autorisation explicite. Critère V1 : toutes exigences obligatoires validées, aucun défaut critique connu, distribution testée. Soumettre étape 16.

## Premier message à Codex (après autorisation)

Exécute uniquement le prévol documentaire D01 de docs/MISSIONS_CODEX.md. Lis AGENTS.md et le cahier des charges puis les références. Ne développe aucun code, n'installe aucune dépendance, ne fusionne rien. Vérifie ton environnement et l'accès au dépôt, propose les contrats et la stratégie de tests, rapporte les preuves et blocages. Arrête-toi avant toute implémentation et attends validation.
