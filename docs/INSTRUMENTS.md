# Instruments et capacités

**Statut :** projet documentaire à valider. Aucun résultat physique établi. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source interne : dossier autonome de reprise du 3 décembre 2026, annexe C (audit), sections indiquées ci-dessous. Les références historiques ne constituent pas une preuve de consultation actuelle.

## Inventaire, sélection et modes

12. Instruments et adaptation (I, A §9–11, H/R03–R06)

Trois niveaux : socle portable Python standard + psutil ; instruments natifs OS ; instruments spécialisés fabricants. Inventaire de candidats, non liste de dépendances obligatoires. Détecter OS, architecture, matériel, versions, présence des instruments, permissions et capacité réelle par sondage ; vérifier cohérence ; choisir d’abord mesurande et périmètre puis qualité, résolution, fréquence, surcoût, permissions. Documenter sélection et rejet. Pas de présomption à partir du nom CPU ; pas d’élévation ou pilote automatique. PC utilisateur = banc d’essai, pas cible unique.

| Instrument | Apport | Limite / orientation |
| --- | --- | --- |
| Python standard | horloge, orchestration, calcul | pas de compteur physique universel ; socle |
| psutil | mémoire, CPU, I/O processus/système | définitions et disponibilité variables par OS ; retenu |
| hwloc | topologie | dépendance spécialisée, optionnelle |
| PAPI | événements matériels | compatibilité Windows/macOS non confirmée ; candidat |
| Windows Performance Counters | compteurs natifs | définitions et disponibilité variables |
| ETW | événements et traçage | intégration, pertes d’événements à caractériser |
| Windows EMI | énergie | matériel/pilotes compatibles nécessaires |
| Linux perf/perf_event_open | cycles/instructions/événements | permissions, multiplexage |
| Powercap/RAPL | énergie de domaines | pas automatiquement machine entière |
| hwmon | capteurs Linux | disponibilité et unités variables |
| macOS powermetrics | télémétrie | permissions, nature et périmètre à vérifier |
| Apple Instruments | profilage | automatisation/intégration à étudier |
| Intel PCM | compteurs Intel | matériel et accès compatibles ; optionnel |
| NVIDIA NVML | puissance/énergie GPU | fonctions et GPU compatibles ; optionnel |
| AMD ADLX | télémétrie AMD | couverture API et matériel à vérifier |
| pyJoules | acquisition énergétique | couverture matérielle/OS à vérifier |
| Joular Core | acquisition énergétique | compatibilité exacte, erreurs, zéros et recouvrements à vérifier |
| CodeCarbon | estimation énergétique | référence méthodologique, pas étalon physique global automatique |
| Perfetto/OpenTelemetry | concepts de traçage | non retenus comme dépendances obligatoires |

Les avantages/limites ci-dessus sont des orientations de recherche, non certifications. Ne pas affirmer que Joular renvoie toujours zéro ou supporte effectivement tous les OS : origine exacte non retrouvée. Matrice instrument–grandeur à produire : psutil RSS/CPU/I/O avec définition native ; perf/PAPI/PCM cycles et instructions avec événement exact ; ETW fournisseur/événement/pertes ; Powercap/RAPL domaine/unité ; NVML fonction supportée ; EMI interface ; powermetrics nature des valeurs ; CodeCarbon modèle ; référence indépendante énergie globale. Vérifier licences et versions avant intégration.

Registre de capacités proposé : instrument_id, version, quantity, native_definition, native_unit, scope, availability, permission_status, probe_result, resolution, sampling_constraints, limitations, selection_reason, rejection_reason. Optimisations historiques insuffisamment conservées : activation sélective, fréquence configurable, écriture par lots, calcul différé, chargement différé des instruments optionnels. Mesurer surcoût avant complexification ; aucun benchmark effectué.

Mode externe : observation sans modification si possible, pas de garantie d’identification sémantique. Mode coopératif : marqueurs explicites ID/catégorie/début/fin/périmètre/références brutes. Autres méthodes justifiées autorisées par B §3. Comparer programme seul, externe, coopératif ; ne pas soustraire automatiquement le surcoût.

## Énergie et périmètres

9. F06 — Coût énergétique de l’ensemble (I, A §6 ; B §2)

Intitulé officiel conservé. Énergie en J, périmètres matériel et temporel explicites ; machine entière, composants, estimations, indisponibilité. E=C_fin−C_début ou E≈somme [(P_i+P_(i+1))/2]×(t_(i+1)−t_i) ; P_moy=E/T, T>0. Compteurs cohérents, unités converties, couverture documentée. Ne pas réinitialiser sans nécessité et autorisation. Débordement unique établi, module R connu : E=(R−C_début)+C_fin ; ne pas appliquer si reset ou nombre de tours ambigu. CPU+GPU n’est pas automatiquement la machine entière ; domaines parents/enfants peuvent se recouvrir.

Hiérarchie historique proposée : sélectionner d’abord le périmètre exact, puis mesure globale directe si recherchée et disponible, compteur matériel du domaine, intégration de puissance, estimation documentée, indisponibilité. La qualité réelle peut modifier le choix ; une mesure partielle ne remplace jamais une mesure globale. Une estimation doit conserver modèle, hypothèses et incertitudes. Référence indépendante non démontrée disponible. F06 est le risque critique : aucune preuve de mesure globale satisfaisante sans matériel supplémentaire. Ne pas affaiblir le cahier ni engager de dépense sans autorisation.

## Sources techniques

- Python : https://docs.python.org/3.13/library/time.html
- psutil : https://psutil.readthedocs.io/
- Powercap : https://docs.kernel.org/power/powercap/powercap.html
- NVML : https://developer.nvidia.com/management-library-nvml

Les versions, permissions et capacités effectives seront contrôlées avant intégration. Aucun instrument ne constitue à lui seul une preuve de mesure globale.


## Matrice préliminaire de sondage
| Instrument | Grandeur candidate | Contrôle avant utilisation |
|---|---|---|
| psutil | RSS/VMS/USS/PSS, CPU, I/O | définition native, OS, permissions |
| perf/PAPI/PCM | cycles, instructions | événement exact, couverture, multiplexage |
| ETW | événements | fournisseur, pertes |
| Powercap/RAPL | énergie de domaine | unité, domaine, débordement |
| NVML | puissance/énergie GPU | fonction supportée et périmètre |
| EMI | énergie | interface et matériel |
| powermetrics | télémétrie | nature, unité et périmètre |
| CodeCarbon | estimation | modèle et hypothèses |
| Référence indépendante | énergie globale | disponibilité, étalonnage et périmètre |
Cette matrice est un plan de contrôle, pas une preuve de compatibilité. Chaque sélection ou rejet effectif sera consigné après sondage.


## Complément vérifié — compteurs énergétiques et continuité

Sources consultées le 03/12/2026 : [Linux Power Capping Framework](https://docs.kernel.org/power/powercap/powercap.html), sections Terminology et attributs de zones ; [NVML Device Queries vR610](https://docs.nvidia.com/deploy/nvml-api/group__nvmlDeviceQueries.html), nvmlDeviceGetTotalEnergyConsumption et nvmlDeviceGetPowerUsage. Powercap expose des zones hiérarchiques et des compteurs energy_uj / max_energy_range_uj. NVML fournit sur les GPU compatibles un cumul en mJ depuis le dernier rechargement du pilote. Aucun de ces compteurs ne prouve à lui seul la couverture globale.

Règles d'acquisition proposées pour MAE :

- Identifier appareil, zone, parent, unité, version, génération du compteur, horodatage et intervalle de lecture. Ne pas additionner parent et sous-zone sans démontrer l'absence de recouvrement. Lire uniquement ; ne pas réinitialiser ni modifier les limites de puissance.
- Pour un compteur cyclique de période R confirmée par sa documentation, Δ=(C1−C0) modulo R uniquement si la continuité est établie et l'énergie maximale possible sur l'intervalle est strictement inférieure à R. Si une borne de puissance fiable Pmax existe, choisir Δt tel que Pmax×Δt<R (unités cohérentes et marge pour retard). Un plafond configuré n'est pas automatiquement une borne physique. Une baisse seule ne prouve pas un débordement ; un reset peut aussi produire une hausse apparente. Sans garantie de continuité, ne pas corriger arbitrairement.
- Exemple synthétique : R=1000 µJ, C0=950, C1=30, continuité et incrément <R démontrés : Δ=80 µJ. Sans ces conditions, résultat de l'intervalle indisponible. Convertir en J après calcul entier.
- En cas de permission perdue, timeout, pilote rechargé, changement d'identité, compteur incohérent, veille ou interruption : conserver lectures valides, code d'erreur, bornes temporelles, segments et raison de rupture. Ne pas relier deux générations. Re-sonder avant reprise. Un cumul continu peut couvrir un trou d'échantillonnage seulement si identité, continuité, débordements et périmètre restent démontrés ; il ne reconstitue pas la puissance instantanée ni les phases internes.
- Pour puissance échantillonnée : identifier fenêtre native, fréquence réelle et méthode d'intégration. Ne pas interpoler silencieusement les trous ; définir une durée maximale admissible après pilotes. Une extrapolation justifiée est estimée. Documenter couverture temporelle et matérielle séparément.
- Arrêter proprement l'acquisition et libérer les ressources même après erreur ; conserver rapport partiel si possible. Aucun zéro fictif. Une expérience incomplète ne valide pas F06. Voir VALIDATION.md pour les tests proposés.
