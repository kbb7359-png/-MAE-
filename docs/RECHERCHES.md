# Recherches, sources et traçabilité

**Statut :** référence documentaire intégrée, en revue ; conception non implémentée. Aucun résultat physique établi. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source interne : dossier autonome de reprise du 3 décembre 2026, annexe C (audit), sections indiquées ci-dessous. Les références historiques ne constituent pas une preuve de consultation actuelle.

## État actuel et mode de lecture

Les seize documents sont intégrés sur la branche dédiée. Les registres O01–O37 et C01–C14 ci-dessous sont historiques, non des instructions actives. Les corrections C01–C05 sont documentées dans DEPENDANCES, PROTOCOLES, METROLOGIE et DECISIONS ; C06–C14 sont des clarifications réparties dans les références opérationnelles. Les omissions historiques non récupérables restent signalées (O07, O20, O21, O26, O30) ; licences, versions et preuves physiques restent ouvertes. Les références A, B, H et P désignent des sources historiques, dont certaines ne sont pas présentes dans le dépôt ; leur disponibilité intégrale n’est pas garantie. Ne pas reconstituer les pièces manquantes ni considérer ce registre comme une preuve de clôture individuelle.

## Archive — état et méthode

Les sections numérotées ci-dessous restituent l’audit historique du dossier de reprise, et non un état actualisé des travaux. Les statuts du tableau concernent le prompt maître avant consolidation.

1. Bilan et méthode

Le prompt maître est une base solide, mais ne suffit pas seul à garantir la conservation intégrale des recherches. Les six fonctions, les décisions principales, les sept protocoles, les neuf modules, les douze sections JSON et les seize documents sont présents. Les lacunes portent surtout sur les justifications, les références précises, les conditions mathématiques, les contrats d’interface et les preuves encore inexistantes. Le présent rapport restitue les informations récupérables et distingue les compléments nouveaux des conclusions historiques.

Sources internes : A = « Texte collé.txt », prompt maître, 45 sections, 1779 lignes, relu dans le fichier local ; B = « MAE_V1_Cahier_des_charges.txt », version initiale à valider, sections 1–9, relue intégralement ; H = historique accessible, notamment synthèse des recherches R01–R11, audits A01–A03, décisions déléguées et spécifications expérimentales ; P = rapport d’audit précédent, accessible sauf sa fin tronquée. Les références A §n et B §n permettent de retrouver les passages. H et P ne remplacent pas une source scientifique originale. Lors de cet audit historique, aucun lien externe n’avait été reconsulté. Les liens sont des références documentaires récupérées, non des attestations d’accessibilité actuelle. L’état distant GitHub n’avait pas été vérifié lors de cet audit historique. Voir le CHANGELOG pour les vérifications ultérieures.

Statuts : C = présent et complet pour la transmission ; I = présent mais incomplet ; A = absent ; E = incorrect ; X = contradictoire ; NV = impossible à vérifier. La complétude documentaire n’est pas une validation physique. Une spécification restant à concevoir n’est pas nécessairement une omission historique. Aucun pourcentage arbitraire de couverture n’est attribué.

2. Couverture par domaine

| Domaine | Statut | Localisation et motif |
| --- | --- | --- |
| Objectifs, neutralité, indépendance | C | A §5, B §1,5,6 |
| Statut historique du cahier et du nom | A | B §1,9, absent de A |
| Exigences F01–F06 | I | A §6, B §2 ; intitulé F06 et distinction exigences/propositions |
| Métriques, unités, formules | I | A §6–8,24–25 ; conditions et registre incomplets |
| Métrologie, incertitudes | I | A §8 ; formules détaillées et références par affirmation |
| Synchronisation | I | A §8 ; couverture et conditions de multiplexage |
| Instruments et sélection | I | A §9–11 ; matrice, sémantique native et motifs de rejet |
| Sources | I | A §34 ; quatre URL historiques récupérables absentes |
| Décisions et alternatives | I | A §12,32 ; historique et justification à étoffer |
| Architecture et responsabilités | C | A §14,17–18 ; conception générale conservée |
| Interfaces et données | I | A §15–16,23 ; contrats non finalisés |
| Protocoles | I | A §19–21 ; chronologie EXP-07 ambiguë |
| Export | I | A §22–27 ; schéma définitif et tests non réalisés |
| Validation | I | A §20,26,29,33,35 ; seuils et preuves ouverts |
| Sécurité | C | A §28 ; mécanismes à implémenter |
| Dépendances et licences | I/E | A §12–13 ; neuf règles sous huit identifiants |
| Distribution | I | A §36 ; gratuité, compatibilité et signature à vérifier |
| Alpha/Bêta/V1.0 | C | A §35 ; objectifs, pas résultats |
| Organisation documentaire | C | A §30–31 ; seize documents |
| Responsabilités et autorisations | I/X | A §2,40,43,45 ; mission documentaire désormais confiée à ChatGPT et non Codex |
| Risques | I | A §37 ; critères de résolution à préciser |
| Exhaustivité historique | NV | réponses anciennes et résultats web non intégralement accessibles |

## Historique et références

20. Historique de recherche récupérable (H, A §38)

Ancien indicateur 52/64=81,25 % à un stade intermédiaire, pas progression globale ni validation. R01 cadrage 6/6 ; R02 théorie 6/6 ; R03 adaptation 6/6 ; R04 instruments 6/6 ; R05 énergie 6/6 ; R06 instrumentation 5/5 ; R07 métrologie/protocoles 4/6 (seuils, faisabilité physique ouverts) ; R08 technologies 2/5 (licences, performances/dépendances, approbation alors ouverte, choix ensuite délégué) ; R09 architecture 4/6 (interfaces/export alors ouverts) ; R10 tests/sécurité/roadmap 6/6 ; R11 consolidation 1/6. Somme 52/64. Ne pas recalculer arbitrairement après décisions ultérieures. Liste originale exacte des 64 items NV. A01 synchronisation, multiplexage, topologie, définitions natives ; A02 dépendances, licences, performance ; A03 consolidation, risques et choix. Sept étapes ultérieures : orientations, spécifications six coûts, sept protocoles, interfaces, export, consolidation, missions Codex. A §38 rapporte six traitées sur sept, soit 85,7 % des étapes de conception uniquement. 7/7 protocoles conçus, 0/7 exécutés, 0/6 validées physiquement, 16 documents prévus, 15 décisions, documentation non intégralement inscrite, aucun code ni dépense supplémentaire au moment historique. Ne pas interpréter comme état distant actuel.

21. Registre des références originales

Présentes dans A §34 (liens relus dans le fichier, contenu distant non reconsulté) : SRC-01 JCGM publications — https://www.bipm.org/en/committees/jc/jcgm/publications — métrologie. SRC-02 GUM JCGM 100:2008 — https://doi.org/10.59161/JCGM100-2008E — incertitudes. SRC-03 Python 3.13 — https://docs.python.org/3.13/ — langage/stdlib. SRC-04 dataclasses — https://docs.python.org/3.13/library/dataclasses.html — modèles. SRC-05 typing — https://docs.python.org/3.13/library/typing.html — contrats. SRC-06 psutil — https://psutil.readthedocs.io/ — mesures. SRC-07 plateformes psutil — https://psutil.io/platform/ — compatibilité. SRC-08 Microsoft Performance Counters — https://learn.microsoft.com/en-us/windows/win32/perfctrs/about-performance-counters SRC-09 Microsoft ETW — https://learn.microsoft.com/en-us/windows/win32/etw/event-tracing-portal SRC-10 Linux Powercap — https://docs.kernel.org/power/powercap/powercap.html SRC-11 hwloc — https://www.open-mpi.org/projects/hwloc/ SRC-12 Intel PCM — https://github.com/intel/pcm SRC-13 NVIDIA NVML — https://developer.nvidia.com/management-library-nvml SRC-14 CodeCarbon — https://docs.codecarbon.io/ SRC-15 Perfetto — https://perfetto.dev/docs/ SRC-16 OpenTelemetry — https://opentelemetry.io/docs/ SRC-17 RFC 8259 — https://www.rfc-editor.org/rfc/rfc8259 SRC-18 JSON Schema 2020-12 — https://json-schema.org/draft/2020-12 SRC-19 GitHub Actions — https://docs.github.com/en/actions SRC-20 Apache 2.0 — https://www.apache.org/licenses/LICENSE-2.0

Quatre références historiques H absentes de A §34, à réintégrer comme références récupérées à vérifier : SRC-R01 https://doi.org/10.1177/10943420241303884 — publication associée à PAPI ; titre/auteurs/conclusions exacts NV. SRC-R02 https://www.open-mpi.org/projects/hwloc/doc/v2.11.2/ — documentation versionnée. SRC-R03 https://docs.codecarbon.io/3.3/explanation/methodology/ — méthodologie. SRC-R04 https://docs.codecarbon.io/latest/explanation/accuracy/ — précision, accessibilité actuelle NV.

URL originales précises non retrouvées : Windows EMI, perf_event_open, hwmon, powermetrics, Apple Instruments, AMD ADLX, pyJoules, Joular Core, Ruff, pytest, pip-audit, PyInstaller, jsonschema, gratuité Actions. Ne pas inventer de lien historique. Vérifier au moment pertinent, en identifiant toute nouvelle recherche comme telle. Registre recommandé : ID, titre exact, auteur/organisme, URL/DOI, version, date publication/consultation réelle, passage et affirmation soutenue, limites, statut. Les URL générales ne prouvent pas toutes les affirmations.

## Registre de consolidation

22. Registre des omissions et corrections

Chaque ligne renvoie au complément autonome du présent rapport. A = absent, I = incomplet, NV = non vérifiable ; distinguer travaux futurs et pertes historiques. O01 A statut initial cahier → §3 ; O02 A nouveau départ → §3 ; O03 A origine historique nom → §3 ; O04 I plusieurs runs identifiés → §3,15 ; O05 I réutilisation instruments → §3,12 ; O06 I historique Python → §13 ; O07 NV comparatifs langages → §13 ; O08 I justifications décisions → §13 ; O09 I matrice instruments → §12 ; O10 I définitions natives mémoire → §4 ; O11 I hiérarchie énergie → §9 ; O12 I motifs rejet instruments → §12 ; O13 A chargement différé → §12 ; O14 A écriture par lots → §12 ; O15 A calcul différé → §12 ; O16 I activation sélective → §12 ; O17 I registre formules → §4–11 ; O18 I incertitudes → §10 ; O19 I couverture multiplexage → §11 ; O20 NV règles SYN originales → §11 ; O21 NV règles ARC originales → §14 ; O22–25 A quatre références → §21 ; O26 NV autres URL originales → §21 ; O27 A licence Ruff vérifiée → §18 (travail ouvert) ; O28 I autorisations de phase → §19 ; O29 I gratuité distribution → §18 ; O30 NV liste exacte 64 tâches → §20 ; O31 I heure PR1 → §19 ; O32 I association source/affirmation → §21 ; O33 I exemple synthétique mémoire → §4 ; O34 I modèle incertitude → §16 ; O35 I conditions de comparaison et résultat attendu → §3,10,15 ; O36 I tests lisibilité humaine/IA → §16–17 ; O37 X nouvelle mission documentaire → §19.

Corrections : C01 E neuf règles DEP sous huit ID (§18) ; C02 ambiguïté acquisition énergie EXP-07 (§15) ; C03 intitulé F06 (§9) ; C04 seuil compensation vs gain strict (§8) ; C05 historique Python (§13) ; C06 distinguer métriques proposées et obligations (§3–10) ; C07 pilotes vs essais officiels (§17) ; C08 modèle incertitude (§16) ; C09 statuts scientifiques (§16) ; C10 compatibilité conditionnelle (§12,18) ; C11 limites historiques (§1,25) ; C12 délégation vs autorisation (§19) ; C13 nom proposé vs origine (§3) ; C14 X attribution documentaire ChatGPT/Codex (§19). Plusieurs corrections sont des clarifications, non erreurs factuelles avérées. A §24 contient déjà une convention envisagée pour grands entiers et A §23 des références vérifiables : ne pas les déclarer absentes. A §8 contient déjà s/sqrt(n), covariance, mise à l’échelle et couverture ; les compléments sont conditions/formules détaillées, non disparition totale.

23. Risques, problèmes ouverts et vérifications

Criticité qualitative proposée, non probabilité mesurée. Critique : énergie globale et référence indépendante (démontrer périmètre et méthode, sinon blocage). Élevés : compteurs cycles/instructions et permissions (sondage réel), incertitudes (références), double comptage (périmètres), logique/physique (définitions), équivalence (critères), surcoût (A/B/C), multiplexage (couverture), resets/débordements (détection), différences OS (normalisation), budget (contrôle), perte historique (docs). Moyens à élevés : dépendances/licences (audit), volume export et IA (essais), exécutables et avertissements (tests). Aucune garantie de résolution actuelle.

À vérifier avant consolidation : version officielle cahier, AGENTS, README, état dépôt, références manquantes seulement si nécessaires, cohérence des décisions. Avant intégration de chaque dépendance : version, licence directe/transitive, vulnérabilités, compatibilité Python/OS, coût. Fondations : contrats, unités, erreurs, schéma, traçabilité. Alpha : sondages et acquisitions, faux instruments, calculs et tests logiciels. Pilotes : précision, résolution, couverture, fréquence, répétitions, surcoût, référence énergétique. Avant validation officielle : seuils et protocole figés. Bêta : essais réels et corrections. Avant V1.0 : six coûts, preuve intégrée, export humain/IA, distribution, SBOM, compatibilité, gratuité, signature/avertissements. Ne pas exiger toutes les preuves avant prototype : certaines dépendent de son existence.

## Affectation documentaire

24. Affectation aux seize documents officiels

Racine : README.md (objectif, usage, statut, compatibilités) ; AGENTS.md (workflow, autorisations, règles Codex) ; CAHIER_DES_CHARGES.md (préserver texte officiel, aucune modification non autorisée) ; LICENSE (Apache 2.0 retenue, vérification) ; CHANGELOG.md (historique réel, PR1 sous réserve vérification). Dans docs/ : RECHERCHES.md (§1,12,13,20–22, sources et limites) ; METROLOGIE.md (§4–11, formules et incertitudes) ; ARCHITECTURE.md (§12,14,16, modules et contrats) ; INSTRUMENTS.md (§4–12, matrice capacités) ; PROTOCOLES.md (§15, conditions et références) ; EXPORT.md (§16, schéma et règles) ; VALIDATION.md (§3,15–17, matrice preuves) ; DECISIONS.md (§13, historique et alternatives) ; SECURITE.md (§18) ; DEPENDANCES.md (§18, versions/licences) ; ROADMAP.md (§19–20,23, phases et risques).

DOC-01 à DOC-10 conservées : justifier décisions, vérifiabilité, formules, provenance, limitations, mise à jour lors changements fonctionnels, pas de résultat inventé, pas de succès non exécuté, simulations distinctes, priorité cahier. Un emplacement principal par connaissance, renvois plutôt que copies ; evidence/ pour preuves publiables, données sensibles/volumineuses locales. Chaque document distingue exigence, décision, proposition, hypothèse, source, simulation et preuve. La nouvelle conversation doit consolider les seize documents avant développement Codex, vérifier l’état réel du dépôt et obtenir les autorisations applicables. Ne pas répéter toutes les recherches ni inventer des preuves pour remplir les documents.

25. Limites et conclusion

Le prompt maître a été rouvert directement et comparé au cahier local. Les anciennes recherches ne sont accessibles que partiellement, notamment via synthèse historique et audit précédent. Je ne peux pas confirmer l’intégralité des comparatifs, des citations originales, des règles SYN/ARC ni des 64 tâches. La fin de l’ancien rapport était tronquée ; le présent rapport est une nouvelle consolidation autonome, pas une prétendue reproduction mot à mot de cette fin. Aucun test physique, benchmark, audit complet des licences ou contrôle distant n’a été réalisé. Les formules détaillées, conventions de données, contrats supplémentaires, criticités et renumérotation explicitement qualifiés de propositions sont des compléments de cet audit, pas des décisions historiques inventées. Les décisions déléguées restent révisables sur preuve sans affaiblir le cahier.

Conclusion : prompt maître + cahier officiel + présent rapport constituent une base suffisante pour commencer la consolidation des seize documents, sous réserve de vérification des versions officielles et de traitement explicite des points ouverts. Ils ne garantissent pas la récupération de 100 % de l’historique, ni la faisabilité physique intégrale. Le prochain travail utile est de consolider les documents en distinguant les statuts, puis préparer les missions Codex selon les dépendances et critères de passage. Aucune modification GitHub ni développement n’a été effectué dans cette mission.

Fin des extraits de l’audit historique.

## Règle de lecture

Les sources externes recensées restent à associer à des passages précis et à des versions lorsque nécessaire. Les conclusions historiques non récupérables ne sont pas reconstituées. Les registres O01–O37 et C01–C14 servent de liste de contrôle, pas de preuve de correction effective.

## Repères de consultation ciblée

Les liens suivants identifient les passages à contrôler avant implémentation ; ils ne constituent pas une nouvelle vérification exhaustive.

- [GUM JCGM 100:2008](https://doi.org/10.59161/JCGM100-2008E), sections 4 et 5 : incertitudes types et propagation, y compris corrélations.
- [Python time.monotonic_ns](https://docs.python.org/3.13/library/time.html#time.monotonic_ns) : horodatage monotone.
- [psutil Process.memory_info](https://psutil.readthedocs.io/en/latest/#psutil.Process.memory_info) : définitions des métriques mémoire.
- [Linux Powercap](https://docs.kernel.org/power/powercap/powercap.html) : zones et compteurs énergétiques.
- [RFC 8259, section 6](https://www.rfc-editor.org/rfc/rfc8259#section-6) : nombres JSON et interopérabilité.
- [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) : spécification du schéma.

Les versions exactes, passages et conditions d’application restent à confirmer pour les instruments effectivement intégrés.

## Recherche complémentaire du 03/12/2026

- [JCGM 100:2008](https://www.bipm.org/documents/20126/2071204/JCGM_100_2008_E.pdf), §4.2, 4.3.7, 5.1.2, 5.2.2, 6.2–6.3 et annexe G : références du registre U01–U08 dans METROLOGIE.md.
- [Linux Powercap](https://docs.kernel.org/power/powercap/powercap.html), Terminology et attributs des zones : périmètres hiérarchiques, compteurs et plage ; règles de continuité proposées dans INSTRUMENTS.md.
- [NVML vR610](https://docs.nvidia.com/deploy/nvml-api/group__nvmlDeviceQueries.html), nvmlDeviceGetTotalEnergyConsumption : cumul GPU depuis rechargement du pilote, disponibilité conditionnelle ; pas une mesure globale.
- [JCGM 106:2012](https://www.bipm.org/documents/20126/2071204/JCGM_106_2012_E.pdf), §8.3.2–8.3.3 : décision de conformité avec marge ; adaptation proposée dans VALIDATION.md.

Ces recherches documentaires ne certifient ni les capteurs de l'utilisateur, ni les seuils, ni les licences des versions effectivement intégrées. Les compléments MAE sont des propositions de conception, pas des résultats expérimentaux.
