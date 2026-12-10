# Métrologie et calculs

**Statut :** référence documentaire intégrée. Le noyau D05 est soumis à revue. Aucun résultat physique établi. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source interne : dossier autonome de reprise du 3 décembre 2026, annexe C (audit), sections indiquées ci-dessous. Les références historiques ne constituent pas une preuve de consultation actuelle.

## Exigences et modèles de mesure

3. Exigences officielles à préserver

B §1–9 prime sur les choix d’implémentation. MAE est un instrument expérimental indépendant de Neo-language, neutre envers les technologies, destiné à mesurer les coûts informatiques, documenter leurs calculs et comparer des solutions donnant des résultats équivalents. Le document initial constitue un nouveau départ remplaçant les orientations antérieures après validation. Le nom Mesure, Analyse et Évaluation est proposé/adopté pour le projet ; sa signification historique n’est pas confirmée. Le responsable a validé définitivement le cahier du dépôt le 3 décembre 2026.

Les six fonctions sont obligatoires ; une indisponibilité n’est pas une validation. Définir entrées, résultat attendu, équivalence, phases, ressources, conditions contrôlées, répétitions, variabilité, incertitudes et effet instrumental. Plusieurs exécutions identifiées sont autorisées. Les phases de conversion, transformation et recherche peuvent être distinguées par instrumentation ou autre méthode justifiée. Ne pas additionner des grandeurs incompatibles, ni compter deux fois une consommation, ni confondre gain et optimalité globale. Réutiliser les mécanismes de mesure existants lorsque pertinents. Le format, le langage et les technologies n’étaient pas imposés par le cahier ; les choix ultérieurs sont des décisions techniques. L’IA intégrée, la modification automatique et Neo-language sont hors exigences V1. L’utilisateur transmet manuellement le fichier à une IA externe ; ses propositions doivent être testées avant validation.

Validation du prototype : expérience contrôlée couvrant effectivement les six coûts avec résultats vérifiables ; export unique retraçant calculs et reproduction ; comparaison équivalente interprétable sans ambiguïté majeure. Seuils de précision et reproductibilité définis avant les essais officiels. Ordre B §8 : cahier, métriques/protocoles, instruments, architecture minimale, prototype et validation, export et interprétation externe. Les pilotes servent à caractériser les méthodes, non à valider rétroactivement des seuils.

4. F01 — Coût de stockage de l’information (I, A §6 ; B §2)

Exigences : volume occupé en octets, mémoire maximale, allocations et durée d’occupation lorsque mesurable ; distinguer logique, physique et persistant. Métriques proposées : mémoire moyenne, nombre d’allocations, volume cumulé, occupation cumulée en B·s. RSS (résidente), VMS (virtuelle), USS (propre au processus), PSS (part proportionnelle de mémoire partagée) : définitions natives et disponibilité à vérifier selon OS, ne pas assimiler ces métriques. Les allocations cumulées ne se déduisent pas de la variation RSS. Le maximum échantillonné n’est pas nécessairement le pic réel.

M_max = max(M_i) ; S ≈ somme pour i=0..n−2 de [(M_i+M_(i+1))/2] × (t_(i+1)−t_i) ; M_moy = S/T, T>0, période couverte cohérente. Échantillons ordonnés, unités B et s, intégration approximative ; ne pas interpoler silencieusement les lacunes. Complément proposé : A_cum = somme des tailles a_j des allocations effectivement observées, nombre N des événements définis. Ne pas confondre allocation, réservation virtuelle et occupation physique. Exemple historique synthétique : M=[20,40,100,80,40,20] aux secondes 0..5 ; S=280 B·s et moyenne=56 B si les valeurs sont en octets. Ce n’est pas une mesure réelle.

5. F02 — Coût de déplacement (I, A §6 ; B §2)

Volume transféré B, durée s, débit B/s, nombre d’opérations lorsque accessible, niveaux/interfaces : registres, caches, RAM, stockage, réseau, autres. V=C_fin−C_début ; D=V/T, T>0. Compteurs cumulatifs compatibles, même périmètre, unité et direction ; gérer réinitialisations et débordements. Distinguer octets demandés/logiques, comptabilisés par le système et physiquement transférés. Documenter lecture/écriture, interface, processus/système/composant, couverture, cache, compression et écritures différées lorsque pertinents. Une copie logique de 64 Mio ne démontre pas 64 Mio de trafic physique. Ne pas additionner des compteurs recouvrants.

6. F03 — Coût de transformation (I, A §6 ; B §2)

Durée réelle T=t_fin−t_début ; temps CPU T_CPU=T_utilisateur+T_système ; cycles, instructions et opérations pertinentes. Le temps CPU cumulé peut dépasser le temps réel en parallèle. Documenter événements matériels exacts (par exemple instructions retirées si c’est l’événement mesuré), périmètre et conditions ; distinguer instructions matérielles et opérations algorithmiques. IPC=instructions/cycles, indicateur facultatif, seulement si compteurs compatibles et cycles>0. Ne pas déduire un nombre exact d’instructions d’une durée. Définir les phases sémantiques et les opérations avant mesure.

7. F04 — Coût de conversion (I, A §6 ; B §2)

Changement de représentation sans modification du contenu logique selon critères d’équivalence. Vecteur de coûts (T, mémoire temporaire, V, E lorsque disponible, autres ressources), jamais score arbitraire. Identifier les phases et définir la mémoire temporaire : ne pas l’assimiler automatiquement à toute la RSS. Critères proposés : contenu, types, structure, tolérance numérique uniquement si autorisée. JSON/CSV : convention explicite pour null, chaîne vide, types numériques, échappement, structures non représentables. En cas d’échec d’équivalence conserver les coûts, mais ne pas déclarer la conversion réussie. Ces conventions détaillées sont des compléments de conception, non des résultats historiques mesurés.

8. F05 — Coût de recherche d’une meilleure solution (I, A §6 ; B §2)

Durée, nombre de candidats évalués, valides, mémoire, transferts, énergie et autres ressources. Distinguer candidats proposés, évalués, rejetés, répétitions, critère de sélection, solution retenue et exécution indépendante. MAE V1 n’a pas à générer lui-même les candidats. Séparer coûts de recherche et exécution. Rentabilité : N_compensation=ceil(C_recherche/(C_initial−C_optimisé)) ; ce seuil signifie compensation ou gain, pas nécessairement gain strict. Pour gain strict N_strict=floor(C_recherche/(C_initial−C_optimisé))+1 (complément mathématique). Coûts additifs, comparables, stables, coût de recherche non négatif, économie strictement positive ; mémoire maximale non additive. Calcul par grandeur, pas score global. Le meilleur candidat testé ne prouve pas l’optimalité globale.

9. F06 — Coût énergétique de l’ensemble (I, A §6 ; B §2)

Intitulé officiel conservé. Énergie en J, périmètres matériel et temporel explicites ; machine entière, composants, estimations, indisponibilité. E=C_fin−C_début ou E≈somme [(P_i+P_(i+1))/2]×(t_(i+1)−t_i) ; P_moy=E/T, T>0. Compteurs cohérents, unités converties, couverture documentée. Ne pas réinitialiser sans nécessité et autorisation. Débordement unique établi, module R connu : E=(R−C_début)+C_fin ; ne pas appliquer si reset ou nombre de tours ambigu. CPU+GPU n’est pas automatiquement la machine entière ; domaines parents/enfants peuvent se recouvrir.

Hiérarchie historique proposée : sélectionner d’abord le périmètre exact, puis mesure globale directe si recherchée et disponible, compteur matériel du domaine, intégration de puissance, estimation documentée, indisponibilité. La qualité réelle peut modifier le choix ; une mesure partielle ne remplace jamais une mesure globale. Une estimation doit conserver modèle, hypothèses et incertitudes. Référence indépendante non démontrée disponible. F06 est le risque critique : aucune preuve de mesure globale satisfaisante sans matériel supplémentaire. Ne pas affaiblir le cahier ni engager de dépense sans autorisation.

10. Registre métrologique et mathématique (I, A §7–8,24–25)

SCI-01 à SCI-12 conservées : unités normalisées, brut, périmètre, formules, incertitudes, absence de double comptage, équivalence, effet instrumental, pas de zéro fictif, pas de score arbitraire, définitions natives, couverture incomplète signalée. Unités B, s, ns, B·s, J, W, B/s, Hz, nombres entiers pour cycles/instructions/opérations/candidats. 1 Kio=1024 B ; 1 Mio=1048576 B ; 1 Gio=1073741824 B ; 1 Go=10^9 B ; 1 ms=10^-3 s ; 1 ns=10^-9 s ; 1 µJ=10^-6 J ; 1 mW=10^-3 W ; 1 Wh=3600 J ; 1 kWh=3600000 J. Pourcentages et rapports sans dimension ; incertitude absolue dans l’unité de sortie. Chaque conversion doit être traçable.

Formules statistiques à formaliser (notions historiques ; expressions détaillées proposées dans l’audit, non citation textuelle retrouvée) :
- Moyenne x̄=Σx_i/n, observations comparables.
- Écart-type expérimental s=sqrt(Σ(x_i−x̄)^2/(n−1)), n≥2.
- Incertitude type A de la moyenne u_A=s/sqrt(n) sous conditions appropriées, notamment indépendance. Ne supprime pas le biais.
- Type B : spécifications, résolution, étalonnage, modèles documentés. Pour arrondi uniforme ±q/2, u_B=q/sqrt(12), uniquement sous cette hypothèse.
- Contributions indépendantes déjà dans l’unité de sortie : u_c=sqrt(Σu_i²). Modèle général linéarisé y=f(x), c_i=∂f/∂x_i : u_c²=Σ_iΣ_j c_i c_j cov(x_i,x_j). Vérifier validité de l’approximation.
- U=k u_c ; documenter k et conditions de couverture, k=2 n’est pas automatiquement une garantie exacte à 95 %. - Δ=A−B ; u²(Δ)=u²(A)+u²(B)−2cov(A,B). Ne pas conclure sur simple chevauchement d’intervalles.
- Écart relatif signé (x−x_ref)/x_ref, référence non nulle ; distinguer absolu et relatif absolu.
- Gain pour coût à réduire G=100(C_A−C_B)/C_A, C_A non nul ; comparer équivalence, périmètre, couverture et incertitudes. Différence absolue possible.
- Surcoût O_T=100(T_B−T_A)/T_A, T_A>0 ; analogue pour C et énergie compatible.

Distinguer résolution, répétabilité, reproductibilité, variabilité, biais, incertitude, étalonnage et validation. L’écart-type des observations n’est pas l’incertitude totale. Registre recommandé : identifiant formule, variables, unités, domaine, cas invalides, provenance, hypothèses, incertitudes, statut et tests numériques. Référence GUM : https://doi.org/10.59161/JCGM100-2008E ; passages exacts à indexer.

11. Synchronisation et attribution (I, A §8, H/A01)

Horloge monotone commune time.monotonic_ns() pour durées ; UTC pour dates. Encadrer lecture par t0 et t1 ; milieu (t0+t1)/2 approximatif, demi-largeur (t1−t0)/2 caractérise l’encadrement logiciel, pas nécessairement l’incertitude du capteur (cache, fenêtre antérieure). Conserver horodatages natifs, fréquence, résolution, couverture et lacunes. Horloges distinctes : documenter correspondance et limites, ne pas supposer synchronisation parfaite. Multiplexage perf : C_estimé=C_observé×t_activé/t_exécuté ; conserver les trois données brutes et r=t_exécuté/t_activé si t_activé>0 ; pas de calcul si t_exécuté=0 ; résultat estimé. Pour phases simultanées : isoler les mesures, utiliser un compteur de périmètre approprié, attribuer via modèle estimatif justifié, ou conserver seulement le total. Ne jamais attribuer intégralement le même total à chaque phase puis additionner. Les formulations originales SYN-01 à SYN-08 ne sont pas intégralement récupérables.

## Implémentation D05

Le noyau `mae.metrics` utilise les `Reading`, capacités, incidents et enregistrements scellés existants. `series_from_run()` conserve la série cumulative et les diagnostics D03. Le bilan d'arrêt reste une référence à l'acquisition d'origine et ses lectures ne sont pas ajoutées une seconde fois. Une référence vers un résultat amont conserve sa valeur exacte et la provenance de ses observations. Les lectures exclues restent dans la trace avec leur provenance, sans contribuer à la valeur. Un zéro exige un calcul ou une observation admissible. Une valeur indisponible ou non applicable porte un motif explicite.

L'arithmétique interne utilise `Fraction`, avec des entiers natifs exacts et la valeur binaire exacte des lectures flottantes. Les résultats intégraux restent des entiers. Une valeur fractionnaire est restituée en `Decimal` à 34 chiffres significatifs, avec arrondi au plus proche et égalités vers le pair. Le rationnel complet reste dans la trace. Les conversions d'unités utilisent des facteurs exacts, consignés dans les entrées de trace. Les horodatages conservés sont exprimés en ns dans leur domaine natif. Quand un calcul nécessite un instant représentatif d'une acquisition encadrée, il utilise le milieu entier inférieur de ses deux bornes. Ces bornes restent disponibles pour la future évaluation de l'incertitude.

| Catégorie | Méthodes et limites de D05 |
|---|---|
| F01 | Volumes selon leur définition native, maximum des points présents, trapèzes en B·s et moyenne sur la seule durée couverte. La durée d'occupation exige des bornes établies. Les allocations se calculent sur des événements identifiés. Le maximum échantillonné qualifie les points observés. |
| F02 | Deltas de compteurs compatibles dans un même domaine et segment, puis débit en B/s avec durée positive. Les volumes logiques issus d'EXP-02/05/07 gardent leur provenance logicielle. La qualification physique exige une preuve propre à l'interface et à la direction. Les interfaces et directions restent distinctes. |
| F03 | Temps écoulé des marqueurs ou d'un compteur adapté, CPU natif ou somme utilisateur et système, événements matériels observés et opérations algorithmiques définies. L'IPC exige des fenêtres et périmètres compatibles et des cycles positifs. Une comparaison exige une preuve d'équivalence de même règle et version. |
| F04 | Vecteurs distincts pour l'aller et le retour, durées et tailles observées. Les coûts supplémentaires exigent une attribution explicite à une phase. Les fenêtres sont vérifiées dans le domaine de cette phase. Le contrôle tabulaire D04-B reste distinct de l'issue de l'exécution et les coûts partiels sont conservés. Une même preuve de coût ne peut être attribuée aux deux phases. |
| F05 | Inventaire D04-B des candidats, tentatives et retests. Les durées de recherche sont la somme des durées des runs distincts et ne couvrent pas les intervalles entre runs. Le calcul du seuil exige un coût additif, des retests indépendants équivalents, des références explicites de comparabilité et de stabilité et une économie positive. Le plafond de compensation et le seuil strict sont calculés par division entière du rationnel avant restitution. Ces seuils sont mathématiques. |
| F06 | Delta de compteur en J ou trapèzes de puissance en W·s, puis puissance moyenne sur la durée effectivement couverte. Le module et une borne d'incrément inférieure au module exigent une référence de continuité. Les estimations conservent leur modèle déclaré et leurs hypothèses. Le calcul global réel reste indisponible. Une preuve globale synthétique isolée peut tester la méthode. Aucun total n'est obtenu en additionnant des domaines potentiellement recouvrants. |

Les intégrations F01 et F06 exigent une limite de lacune explicite, donnée avec la configuration du calcul. Les paires appartenant à des segments distincts, présentant une rupture de séquence ou dépassant cette limite sont exclues. Une fenêtre demandée sert à qualifier la couverture et reste sans extrapolation. Après un incident, seuls les segments déjà déclarés admissibles par l'acquisition peuvent fournir une intégrale partielle. Pour un compteur, D05 écarte les séries avec incident ou lecture exclue. Les fenêtres recouvrantes, les resets ambigus et une preuve de continuité manquante bloquent les méthodes concernées.

Les limites de couverture, les hypothèses numériques et les motifs d'indisponibilité sont consignés dans les résultats. Les seuils de décision scientifique, l'évaluation de l'incertitude de discrétisation et du surcoût instrumental relèvent de la caractérisation et de la validation ultérieures. Aucun résultat de cette implémentation ne valide physiquement une fonction.

### Admissibilité des preuves après D05-R1

- **F05, comparabilité et stabilité.** `ComparisonEvidence` réunit le `SearchStudy` D04-B, le run qui encadre la période de recherche et les répétitions d'une évaluation de stabilité référencée. Les verdicts d'équivalence sont lus sur les runs et contrôlés contre leurs configurations, leurs règles et le SHA-256 commun du contenu de référence. Les définitions, méthodes, unités, périmètres et bases temporelles des coûts doivent correspondre. Les tentatives de référence et de retest ont des identifiants distincts, un plan vérifié et des bornes indépendantes après la recherche. Un lot de répétitions complet et rattaché à l'évaluation constitue un prérequis logiciel. L'appréciation métrologique de la stabilité relève de D06.
- **F05, totalité de la recherche.** Le coût utilisé pour les seuils doit couvrir une fenêtre de recherche complète dans un même domaine monotone. Le résultat de la phase `research_campaign` enregistre `search_attempt_ids` dans l'ordre observé. Ce manifeste est vérifié contre les tentatives et le plan D04-B, y compris les tentatives échouées ou rejetées. Les durées partielles par tentative restent disponibles même sans cette enveloppe. D04-B ne produit pas automatiquement une enveloppe et une correspondance des horloges. Dans ce cas les seuils restent indisponibles.
- **F02/F06, continuité et nature du compteur.** Une correction cyclique exige une preuve `CounterContinuity` rattachée au run, à la capacité, au segment, aux séquences et à la fenêtre complète de lecture. La spécification native documente le module et la vitesse maximale en unités natives par seconde. Le produit de cette borne par la durée de la fenêtre borne l'incrément. La séquence de débordement déclarée doit correspondre à la diminution observée, avec vérification de la plage native lorsqu'elle est fournie. F02 exige une `PhysicalTransferEvidence` liée au compteur, à sa version, à son interface et à sa direction pour qualifier un transfert physique. Les volumes logiques D04-B restent exploitables indépendamment.
- **F04, attribution.** Les événements D04-B de sortie CSV et JSON sont résolus dans les preuves du run pour leur phase respective. Les autres coûts exigent un résultat scellé de la phase qui rattache le coût à ses sources. Un événement non temporel doit être émis directement par la phase. Une mesure temporelle doit s'inscrire dans les bornes de la phase et résoudre ses lectures dans l'acquisition D03. La détection des réutilisations remonte aux références quantitatives à travers tous les calculs intermédiaires. Les métadonnées descriptives peuvent rester communes aux deux phases.
- **F03, comptage conjoint.** Le cumul CPU utilisateur et système et l'IPC exigent des définitions d'événements natives liées aux capacités, le même groupe de comptage, le même instrument et des conditions compatibles. Les durées activée et exécutée doivent couvrir la fenêtre commune. L'IPC utilise les instructions retirées et les cycles du cœur non arrêté. Le cumul CPU portable D03 reste directement exploitable.
- **Résultats et diagnostics.** La trace de version 2 contrôle l'identité des dépendances, leur valeur exacte et leur provenance. `MetricResult` vérifie la restitution de son rationnel et les domaines numériques applicables. Les intégrations identifient chaque paire acceptée ou rejetée. Un point appartient aux contributions dès qu'il participe à au moins un intervalle valide. Les points hors fenêtre, les lectures D03 exclues et leurs incidents restent consultables comme diagnostics.

### Réserves traitées en D05-R2

- **F05.** Les contrôles d'identité, de plan, de couverture et d'indépendance établissent l'admissibilité structurelle des répétitions. Une référence `stability_assessment` identifie le dossier examiné. Pour des coûts réels, la stabilité métrologique et le seuil restent indisponibles en D05. L'évaluation métrologique relève de D06. Le noyau restitue un seuil mathématique conditionnel pour le scénario synthétique à coûts constants, lorsque toutes les répétitions de chaque groupe donnent exactement le même rationnel. Cette égalité définit le scénario de calcul. La trace conserve l'hypothèse, les coûts utilisés et toutes les répétitions. Pour des répétitions synthétiques dispersées, le noyau laisse le seuil indisponible quelle que soit la paire soumise. Aucun seuil scientifique de dispersion n'est défini.
- **F02/F06.** D03 signale une baisse par `counter_reset_or_wrap` et conserve la lecture écartée. La cohérence du segment, de l'horloge et des séquences renseigne la continuité d'acquisition. La correction cyclique exige en plus un témoin de l'état du compteur. D05 accepte `CounterResetGeneration` pour un modèle synthétique où une capacité distincte enregistre chaque changement de génération lors d'une réinitialisation. La génération du modèle s'incrémente sans retour ni débordement. Les lectures qui encadrent strictement l'intervalle doivent garder la même génération dans le même domaine d'horloge. Les mesures du compteur et les observations du témoin restent dans la trace. La preuve du modèle, la cohérence du module et la borne d'incrément sont toutes requises. D03 ne fournit actuellement aucun témoin réel de cette nature. Une correction cyclique réelle reste indisponible et les compteurs monotones portables conservent leur chemin de calcul habituel.

## Conditions de validation

Les critères, niveaux de preuve et matrices de traçabilité sont centralisés dans [VALIDATION.md](VALIDATION.md). Les seuils doivent être fixés avant les essais officiels.

## Références et limites

GUM : https://doi.org/10.59161/JCGM100-2008E. Les formules proposées doivent faire l’objet de tests numériques et les instruments de caractérisations physiques. Les seuils restent à fixer avant les essais officiels.

## Complément vérifié — registre des incertitudes

Source : [JCGM 100:2008, version corrigée 2010](https://www.bipm.org/documents/20126/2071204/JCGM_100_2008_E.pdf), consultée le 03/12/2026. Les identifiants suivants sont proposés pour MAE, non des identifiants normatifs.

| ID | Formule | Référence précise |
|---|---|---|
| U01 | moyenne arithmétique | §4.2.1, équation (3) |
| U02 | variance expérimentale, écart-type = racine de la variance | §4.2.2, équation (4) |
| U03 | u_A = s/√n pour observations indépendantes | §4.2.3, équation (5) ; §4.2.7 pour corrélations temporelles |
| U04 | u_B = q/√12 si erreur uniforme sur une largeur q | §4.3.7, équation (7), adaptation algébrique |
| U05 | u_c² = Σ c_i² u_i² si entrées non corrélées | §5.1.2, équation (10) |
| U06 | u_c² = Σ_i Σ_j c_i c_j cov(x_i,x_j) | §5.2.2, équation (13) |
| U07 | U = k u_c | §6.2.1, équation (18) ; §6.3 et annexe G pour choix de k |
| U08 | u²(A−B) = u²(A)+u²(B)−2cov(A,B) | application de U06 avec coefficients +1 et −1 |

Les gains relatifs et surcoûts sont des définitions MAE, pas des formules normatives du GUM. Leur incertitude peut être propagée via U06 si le dénominateur est non nul et la linéarisation adaptée. Pour G=100(1−B/A), les sensibilités sont 100B/A² et −100/A. Si le dénominateur est mal déterminé ou proche de zéro, ne pas appliquer mécaniquement cette approximation.

Budget proposé : ID, mesurande, modèle, composantes A/B, sources, distributions, unités, coefficients de sensibilité, covariance, hypothèses, degrés de liberté si pertinents, u_c, k, U, couverture justifiée et limites. Une composante inconnue significative ne vaut pas zéro. Une incertitude incomplète doit être signalée ; aucune précision physique n'est certifiée par ce registre. Exemple synthétique : deux contributions indépendantes de 3 J et 4 J donnent u_c=5 J ; k=2 donne U=10 J sans garantir à lui seul une couverture de 95 %. Si covariance=6 J², l'incertitude d'une différence vaut √13 J. Ces exemples sont des références de test proposées, non des mesures.
