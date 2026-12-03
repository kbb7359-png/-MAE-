# MAE V1 — Contrats techniques et stratégie de tests

Proposition D01-B consolidée en D01-B2, soumise à revue et à validation avant implémentation. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime. Le [prévol D01-A](PREVOL_D01_A.md) reste partiel.

## 1. Contrats des données

Les champs cités sont obligatoires sauf indication « facultatif » ou « si ». Les listes ont une cardinalité de zéro à plusieurs sauf minimum indiqué. Les identifiants sont des chaînes opaques uniques dans le rapport. Une référence résout vers le type et le contexte attendus. Les enregistrements scellés sont immuables. Dates civiles UTC et bornes monotones entières en ns, dans un domaine d'horloge identifié. Une absence significative porte un motif. Les listes de limites et incidents sont présentes même vides lorsqu'elles sont prévues.

| Structure | Responsabilité, champs, invariants et erreurs |
|---|---|
| EnvironmentProfile | ID, contexte d'exécution local/cloud, OS, version et architecture, date UTC, versions des outils, matériel pertinent, permissions par capacité. Une inconnue reste explicitement motivée. Refus et défaut de sondage sont distincts. Un profil d'exécution n'établit pas à lui seul l'origine des données. |
| InstrumentCapability | ID, référence de profil, identité et version de l'instrument, grandeur, définition et unité natives, type jauge/compteur/événement, périmètre, disponibilité, permissions, résultat du sondage et limites. Résolution, cadence et plage/module facultatifs selon la source. Une capacité indisponible ne peut être configurée. |
| ExperimentConfig | ID, protocole/version, objectif, opérations/versions, entrées et paramètres typés, résultat attendu, règle d'équivalence versionnée, phases prévues (au moins une), plan de répétition, ressources, limites, critères d'arrêt et d'acceptation applicables. Un changement crée une nouvelle configuration. Configuration invalide ou opération non autorisée : démarrage refusé. |
| RunRecord | ID, références configuration/profil, rôle (échauffement, pilote, officiel ou comparatif), index entier de répétition, date UTC, domaine d'horloge et bornes ns si démarré, instruments configurés et motifs de sélection, phases, incidents, issue terminale terminé/échoué/interrompu. Une tentative échouée avant le démarrage peut rester sans phase ni bornes monotones. L'issue du run ne vaut pas verdict scientifique. |
| PhaseRecord | ID, référence de run, rôle sémantique, périmètre, attribution, bornes ns, état et motif si incomplète. Références parent et candidat facultatives. La fin inconnue demeure absente avec motif. Les bornes observées sont dans le run. Un chevauchement n'autorise une attribution qu'avec preuve ou modèle estimatif explicite. |
| RawSample | ID, références run/capacité/segment, séquence entière, valeur native typée ou événement, bornes monotones t0/t1 en ns, provenance real ou synthetic, horodatage et fenêtre natifs facultatifs. Phase référencée uniquement si attribuable. t0 ≤ t1 et séquences croissantes par segment. Lecture absente : incident. Lecture invalide conservable pour diagnostic et exclue du calcul. |
| MetricResult | ID, catégorie F01–F06, grandeur/définition, valeur entière/décimale ou null, unité, statut, périmètre, couverture et limites. Références run/phase facultatives, listes d'instruments et de brut selon les preuves, calcul et budget facultatifs selon le statut. Une valeur directe référence son brut. Une valeur dérivée référence son calcul et résout le brut par ce chemin. Phase implique run cohérent. Multirun : runs identifiables dans la trace. |
| CalculationTrace | ID, méthode/version, formule déclarative, entrées typées avec rôle/unité et provenance (au moins une), références brutes ou résultats amont, constantes, hypothèses, étapes ordonnées, règles numériques, unité de sortie et issue motivée en cas d'échec. Graphe acyclique et calcul déterministe. Une entrée inadmissible ou un domaine invalide bloque le résultat concerné. |
| ValidationReport | ID, sujet, niveau, contrôles (au moins un) avec ID, version du critère, attendu, observé si disponible, preuves, issue et motif. Verdict par exigence et global parmi passed/failed/indeterminate/not_run. Une preuve absente ou insuffisante ne permet pas passed. |
| ExperimentReport | ID d'expérience, version du schéma, état, métadonnées, configuration et ensembles de profils, capacités, runs, brut, calculs, résultats, budgets, validation et reproduction. Douze sections toujours présentes, six catégories explicitement représentées et rapport partiel daté avec motif. Référence pendante : échec logique. Preuve insuffisante : verdict scientifique non acquis. |

**UncertaintyRecord**, proposition séparée. ID et référence de métrique, méthode/version, contributions A/B avec ID local, source, hypothèse ou distribution, unité native et incertitude standard, sensibilités si nécessaires, covariance si pertinente, u_c, k, U, couverture et limites. Les valeurs inconnues et degrés de liberté non disponibles restent facultatifs ou explicitement nuls, avec motif si significatif. Au plus un budget par métrique. Les références réciproques, si exportées, concordent. u_c et U sont dans l'unité de sortie, k est positif et sans dimension. Une incertitude significative inconnue ne vaut jamais zéro et empêche un budget complet.

Pour n entrées, la covariance est une matrice carrée n×n finie dans l'ordre déclaré des entrées. L'entrée i,j est exprimée dans le produit des unités i et j. Diagonale non négative cohérente avec les variances, symétrie et caractère semi-défini positif après mise à l'échelle dans des unités cohérentes. Une matrice singulière est admissible. Aucune covariance inconnue n'est supposée nulle sans indépendance justifiée. Toute tolérance numérique de contrôle doit être explicite, versionnée et testée. Matrice invalide ou composante significative manquante : propagation indisponible avec motif, décision indéterminée si le budget est requis. [Registre métrologique](METROLOGIE.md)

## 2. Instruments et noyau scientifique

### Cycle de vie

Chaque appel est sérialisé par instance. L'acquisition coordonne plusieurs instances si leurs ressources le permettent et conserve les incidents. Les délais et la capacité effective d'annulation font partie de la configuration. Les adaptateurs signalent les opérations qu'ils ne peuvent pas interrompre immédiatement.

| Signature conceptuelle | Succès et traitement des échecs |
|---|---|
| probe(contexte) → sondage | Depuis new, probed ou stopped, retourne capacités et indisponibilités, puis état probed. Sondage en lecture, sans effet durable. Une erreur de sondage produit une capacité indisponible ou un incident explicite. |
| capabilities() → inventaire immuable | Après sondage, avant fermeture. Retourne le dernier inventaire sans réactiver de matériel. |
| configure(capacités, cibles, paramètres) → configuration effective | probed → configured. Échec : retour à probed après nettoyage, aucun paramétrage partiel réutilisable. Si libération non confirmée : cleanup_pending. |
| start(run, délai) → session | configured → running, avec identités et bornes initiales. Échec : conserver l'incident et les lectures valides éventuelles, puis revenir à probed après nettoyage. Libération incertaine : cleanup_pending. |
| sample(délai) → lot et incidents | running uniquement. Un lot vide est légitime si aucune observation n'était attendue. Une perte attendue ou connue génère un incident. Rupture de continuité : clore le segment affecté. |
| stop(motif, délai) → bilan et dernier lot | running → stopped après arrêt et drainage. Même avec pertes, stopped est permis si l'arrêt et la libération des ressources de collecte sont confirmés. Sinon cleanup_pending avec preuve partielle. Répétition après arrêt : même bilan sans duplication. |
| close() → bilan de fermeture | Depuis tout état, tente l'arrêt requis et libère les ressources restantes. Succès : closed, idempotent et terminal. Échec : cleanup_pending, nouvelle tentative de close autorisée. Conserver erreur initiale et erreur de nettoyage. |

En cleanup_pending, seul close peut reprendre le nettoyage. Une transition illégale ne change pas l'état. Après arrêt, re-sonder avant reconfiguration ou reprise. L'interruption arrête la planification, tente l'arrêt et la fermeture, puis conserve bilan et brut disponibles. Un incident sur une source facultative peut laisser poursuivre les autres. Une preuve obligatoire manquante affecte le verdict.

### Acquisition, provenance et calcul

- Encadrer les lectures dans un domaine monotone par t0/t1. Préserver la fenêtre native et la correspondance éventuelle entre horloges. Le milieu et la demi-largeur de lecture ne remplacent pas la caractérisation du capteur. Identifier un processus par PID et instant de création dans son environnement. Un PID réutilisé ouvre une autre série.
- Conserver le brut natif par segment : identité du compteur, zone/parent, génération, plage, unité, bornes, séquences, couverture et incidents. Une rupture ou un reset interdit le delta entre générations. Un delta modulo R exige identité, continuité, module documenté et preuve que l'incrément est strictement inférieur à R. Un cumul continu peut encadrer un trou si ces conditions restent démontrées. Il ne restitue pas la puissance instantanée ni les phases internes. Toute perte connue est signalée. [Instruments](INSTRUMENTS.md)
- **Provenance indépendante du lieu d'exécution.** Le brut est real s'il provient d'une observation effective ou synthetic s'il provient d'une simulation ou d'un jeu de test. Une observation cloud peut être réelle pour son hôte cloud. La provenance d'un résultat, d'une trace, d'un budget ou d'une preuve dérivée est l'union des origines de ses entrées observées, transitivement : real seul → real, synthetic seul → synthetic, les deux → mixed. Une constante ou un paramètre déclaré est neutre. Un objet sans observation porte une provenance nulle motivée. Le rapport agrège les origines de ses preuves. Une preuve synthetic ou mixed ne valide pas une exigence instrumentale ou physique. Le validateur peut exploiter séparément une preuve real traçable du même rapport. La provenance ne remplace ni le statut de la valeur ni le verdict.
- **Statuts.** measured pour l'observation directe de la grandeur déclarée. calculated pour une dérivation admissible, y compris une intégration numérique sur échantillons valides dont la méthode, la couverture et l'incertitude de discrétisation sont documentées. estimated si une entrée est estimée ou si la méthode utilise extrapolation, attribution par modèle ou interpolation à travers une lacune. unavailable et not_applicable imposent null et un motif. Une catégorie obligatoire reste à couvrir quel que soit le statut. Toute valeur publiée trace la source, le calcul si applicable, la couverture et l'incertitude ou sa limite.
- Vérifier équivalence, grandeurs, unités, périmètres, couverture matérielle et temporelle, répétitions, surcoût et incertitudes avant comparaison. Aucun zéro fictif. Aucune addition de grandeurs incompatibles ou de contributions recouvrantes. Pour un gain strict D = A − B, la règle proposée D − U_D > 0 s'applique après contrôle des périmètres et de l'équivalence. Le gain relatif exige une référence non nulle et suffisamment déterminée. En cas de phases simultanées, conserver le total commun ou une attribution estimée justifiée. Séparer acquisition, attribution et calcul. Le noyau travaille exclusivement sur des entrées scellées sans accès matériel. [Métrologie](METROLOGIE.md) · [Sécurité](SECURITE.md)

| Fonction | Grandeurs, unités et périmètre |
|---|---|
| F01 | B occupés et maximum, allocations observées en nombre et B, durée en s, B·s si calculable. Distinguer logique, physique et persistant, maximum échantillonné et pic réel. |
| F02 | B, s et B/s par interface, niveau et direction. Distinguer logique, comptabilisé par le système et trafic physique démontré. |
| F03 | Temps écoulé et CPU en s, cycles, instructions et opérations en entiers. Déclarer événement natif et phase. |
| F04 | Vecteur de coûts de conversion en s, B temporaires et transférés, J selon disponibilité. Vérifier contenu, types et structures. |
| F05 | Durée, candidats évalués et ressources de recherche. Séparer sélection et exécution indépendante. Compensation et gain strict exigent des coûts additifs, stables et une économie positive. |
| F06 | J avec intervalle et périmètre matériel explicites. Distinguer machine entière, domaine partiel et estimation. Une preuve de domaine partiel ou une estimation ne valide pas la mesure énergétique globale. |

## 3. Contrat conceptuel d'export

Un fichier JSON UTF-8 autonome. Les sections sans données conservent leur présence et leur motif dans le rapport. Version initiale proposée 1.0.0, indépendante de la version logicielle. La cible de validation structurelle reste JSON Schema 2020-12.

| Section | Contenu |
|---|---|
| schema_version | Version du contrat d'export. |
| metadata | Identité, objectif, date UTC, version MAE, révision, provenance agrégée et état du rapport. |
| environment | Profils d'exécution. |
| protocol | Configuration figée, phases, entrées, équivalence et critères. |
| instruments | Inventaire et capacités versionnés. Sélection et paramètres effectifs référencés depuis les runs. |
| runs | Tentatives, répétitions, phases, réglages effectifs et incidents d'exécution. |
| raw_data | Segments, lectures natives, couverture, lacunes et incidents d'acquisition. |
| calculations | Formules déclaratives, entrées, étapes, provenance, conversions et arrondis. |
| results | F01–F06, valeurs et statuts, unités, périmètres et références de preuve. |
| uncertainties | Budgets, composantes, covariances utiles, couverture et limites. |
| validation | Contrôles, critères, preuves, écarts et verdicts. |
| reproduction | Prérequis, entrées ou générateurs déterministes décrits, paramètres et étapes reproductibles. |

**Conventions numériques.** Les champs suivants sont des chaînes décimales canoniques pour toute valeur, y compris zéro : horodatages et durées monotones entiers en ns (y compris les champs natifs de même nature), séquences d'acquisition, compteurs de pertes, bornes/plages/modules de compteurs entiers, lectures et deltas entiers de compteurs, quantités entières de B, cycles, instructions, opérations, allocations et candidats, ainsi que ces mêmes valeurs dans les entrées, constantes et étapes d'un calcul. Les entiers natifs génériques transportés dans le brut suivent aussi cette règle. Les index bornés de répétition et d'étape restent des entiers JSON non négatifs ≤ 2⁵³−1. Les entrées métier JSON/CSV conservent leur type logique, avec une représentation typée si leur transport JSON serait imprécis. Aucun champ de mesure n'alterne entre nombre et chaîne selon sa magnitude.

La forme entière est en chiffres ASCII, signe moins seulement si le domaine permet une valeur négative, sans signe plus, zéros initiaux, exposant ou signe sur zéro. Un champ de grandeur susceptible de fraction utilise uniformément une chaîne décimale finie en notation fixe, même si sa valeur mathématique est entière. La chaîne de mesure préserve les chiffres significatifs natifs et la métadonnée de résolution ou d'échelle lorsque pertinente. Les nombres natifs binaires utilisent une conversion décimale permettant l'aller-retour vers le type d'origine, dont la définition est conservée. Les calculs gardent la précision utile jusqu'à l'arrondi prescrit par la méthode. La trace indique précision de travail, arrondi, étape d'application et unité. Proposition de défaut pour les méthodes sans règle spécifique : arrondi au plus proche avec égalités vers le pair, seulement à la précision de sortie déclarée. Un calcul exact entier reste exact. La forme décimale finie comporte une partie entière canonique et, si nécessaire, un point suivi d'au moins un chiffre ASCII. Les zéros fractionnaires significatifs ou imposés par l'échelle déclarée sont conservés. Une lecture native signée de valeur nulle peut conserver son signe dans la métadonnée native si nécessaire à l'aller-retour, tandis que la valeur décimale canonique utilise zéro sans signe. Interdire NaN/Infinity et tout calcul sur dénominateur nul, durée non positive lorsque requise ou mesure hors domaine. Préserver la différence absolue quand le gain relatif est indéfini et qu'elle reste valable.

**Conversion JSON/CSV.** Le profil de conversion versionné embarque le schéma des colonnes et des règles réversibles d'encodage. Proposition : balise de type explicite par cellule, étiquette null distincte de la chaîne de longueur zéro, échappement documenté, types numériques conservés. Une structure hors profil ou un aller-retour changeant un type ou une valeur échoue avec motif. L'équivalence se teste sur les valeurs typées après décodage.

**Références et interruptions.** Preuves essentielles internes, IDs uniques et typés, graphe sans cycle. Omettre uniquement les champs facultatifs. Employer null avec motif pour une absence explicite. Un rapport interrompu peut porter les lectures valides, une issue partielle et des résultats indisponibles. Écriture proposée dans un temporaire du même répertoire, puis remplacement atomique après contrôles V01/V02. En cas d'échec avant remplacement, conserver le précédent fichier final. Aucun transfert automatique. Une occultation nécessaire documente l'incidence sur la reproduction.

- **V01** vérifie syntaxe, types et sections.
- **V02** résout les références, contrôle unités, statuts, cohérence et chaîne de calcul.
- **V03** évalue équivalence, couverture, critères, incertitudes et preuves scientifiques. V01/V02 peuvent réussir pour un rapport dont V03 échoue.

[Export](EXPORT.md) · [Validation](VALIDATION.md)

## 4. Matrice de tests et décisions ouvertes

SYN = calculs et incidents sur données synthétiques. LOG = tests logiciels d'intégration, compatibilité et robustesse. INS = caractérisation d'une source réelle. PHY = essais physiques contrôlés avec références appropriées. Chaque preuve porte ID de test, version, configuration, attendu, observé, statut et références aux données et calculs. Les niveaux de preuve sont distincts.

| Exigence | Contrat | Test prévu | Preuve attendue | Niveau |
|---|---|---|---|---|
| F01 / EXP-01 | Périmètres mémoire | Paliers 16/32/64 Mio, pages touchées, maintien 5 s puis libération | Taille logique exacte et mémoire native distincte, couverture du pic | SYN → INS → PHY |
| F02 / EXP-02 | Compteurs et équivalence | Copier 1/16/64 Mio, vérifier taille/SHA-256 et fin de copie | Delta, durée, direction, interface, cache/persistance | LOG → INS → PHY |
| F03 / EXP-03 | Phase et événements | Boucle et formule entière sur les quatre tailles du protocole | Égalité exacte, temps et compteurs reliés aux événements | SYN/LOG → INS → PHY |
| F04 / EXP-04 | Réversibilité des types | Aller-retour aux trois volumes, null, vide, numériques et échappements | Champs, types et valeurs préservés, coûts par phase | SYN/LOG → INS → PHY |
| F05 / EXP-05 | Recherche et retest | Six tampons, échecs, retest indépendant, seuils de compensation et gain strict | Inventaire des candidats, coûts séparés, équivalence et calculs | SYN/LOG → INS → PHY |
| F06 / EXP-06 | Couverture et continuité | Quatre phases de 30 s, acquisition encadrante, référence indépendante si accessible | Brut, fenêtres, domaines, couverture globale et incertitude | SYN → INS → PHY |
| EXP-07 | Orchestration et export | Parcours intégré et énergie avant, pendant et après les phases utiles | Fichier unique, six verdicts, lecture humaine et interprétation IA après remise manuelle | LOG → INS → PHY |
| INT-01, INT-11 | Interface commune versionnée | Suite de conformité par adaptateur et version incompatible | Signatures, transitions et diagnostic | LOG |
| INT-02, INT-03, INT-04 | Architecture et noyau pur | Examiner le graphe d'import, rejouer les vecteurs sans matériel | Absence de cycle, résultats déterministes sans adaptateur | SYN/LOG |
| INT-05, INT-06 | Brut et références | Mutation, doublons, références croisées et rejeu | Immutabilité, erreurs explicites, chaîne de calcul résolue | SYN/LOG |
| INT-07, INT-08 | Erreurs et nettoyage | Échecs configure/start/stop/close, réessais, délai, interruption | États conformes, erreurs préservées, absence de fuite et de duplication | SYN/LOG |
| INT-09, INT-12 | Provenance | Lots synthétiques et réels, dérivations mixtes sur plusieurs niveaux | Marquage propagé et exclusion de la preuve mixte en INS/PHY | SYN/LOG |
| INT-10 | Adaptation | Démarrer sans capteur spécialisé ni droits élevés | Démarrage du socle, indisponibilités explicites | LOG/INS |
| U01–U04 | Moyenne, variance, A/B | Références connues, n=1, corrélation, arrondi uniforme q | Moyenne exacte, variance conditionnelle, s/√n et q/√12 sous hypothèses | SYN |
| U05–U08 / VAL-01 | Propagation et couverture | 3 et 4 J indépendants, puis covariance 6 J² pour la différence, cas matrices non symétriques et indéfinies | u_c=5 J, U=10 J avec k=2, √13 J pour la différence, rejet des matrices invalides et acceptation d'un cas singulier valide | SYN |
| VAL-02 | Cas limites | n=1, dénominateur nul, incertitude inconnue | Résultat indisponible ou décision indéterminée avec motif | SYN |
| VAL-03, VAL-04 | Continuité | 950→30 avec module 1000 µJ, puis reset et tours ambigus | 80 µJ si continuité et incrément inférieur au module prouvés, sinon incident et aucun delta fictif | SYN → INS |
| VAL-05, VAL-06 | Pertes et interruptions | Refus, GPU perdu, trou, dates inversées, PID réutilisé | Nettoyage, rapport partiel, exclusion ou estimation justifiée | SYN/LOG → INS |
| VAL-07, VAL-08 | Agrégation et équivalence | Parent et sous-zone, résultat différent, candidat échoué | Rejet d'agrégation ou de comparaison, conservation de l'échec | SYN/LOG |
| VAL-09 / V01–V02 | Structure, références, précision | Section absente, NaN, ID double, lien pendant, entiers au-delà de 2⁵³−1 et formes non canoniques | Diagnostic classé, aller-retour exact, représentation stable autour de zéro | LOG |
| VAL-10 | Règle de décision proposée | T=10, U=2, erreurs absolues 7/9/13 | Accepté, indéterminé, rejeté | SYN |
| VAL-11 / V03 | Couverture F06 | Export valide avec énergie partielle | V01/V02 possibles, F06 et conformité globale non validées | LOG → PHY |
| VAL-12 | Écriture atomique | Interrompre avant remplacement | Destination précédente intacte, erreur tracée | LOG |
| Compatibilité | Versions et hôtes | Python 3.13 puis 3.14 sur cibles retenues, sondage séparé | Matrice version/OS/architecture avec imports, capacités et échecs | LOG/INS |
| Sécurité | Autorisation et confidentialité | Programme non autorisé, dépassement de limites, perte de droits, données sensibles et surveillance des transmissions | Refus ou arrêt borné, diagnostic, export maîtrisé, aucun transfert automatique | LOG |

Les [protocoles](PROTOCOLES.md) fixent les scénarios pilotes. Les seuils physiques, cadence, durée admissible des lacunes, répétitions et règles d'acceptation sont déterminés après pilotes et figés avant essais officiels. Restent à valider en revue les détails du profil JSON/CSV typé, les paramètres numériques par méthode et la grille de lecture humaine/IA. La couverture globale et la référence indépendante F06, ainsi que CPython utilisable et la validation d'exécution des dépendances, restent ouverts. Aucun test de cette matrice n'a été exécuté dans D01-B2.
