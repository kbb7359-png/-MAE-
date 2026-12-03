# Protocoles expérimentaux MAE V1

Statut : référence documentaire intégrée, en revue, aucun essai physique attesté. Référence normative : CAHIER_DES_CHARGES.md. Source : dossier de reprise, prompt maître §19–21 et audit §15. Les paramètres ci-dessous sont pilotes, non des seuils définitifs.

## Tronc commun

Pour chaque expérience : définir objectif, hypothèse éventuelle, mesurande, périmètre, entrées déterministes, résultat attendu, référence indépendante si disponible, équivalence, variables contrôlées, instruments et permissions, fréquence, phases, critères d'arrêt et d'acceptation. Préparer, configurer, établir les références, échauffer, acquérir, répéter, calculer, valider, exporter. Prévoir trois échauffements si pertinents et dix répétitions pilotes par configuration, ordre alterné ou randomisé. Conserver les valeurs aberrantes et échecs avec justification. Après pilotes, justifier le nombre de répétitions et figer les seuils avant les essais officiels. Identifier chaque run, phase, instrument et donnée brute. Consigner matériel, OS, versions, paramètres, état initial, conditions de charge, caches, couverture, interruptions et incertitudes. Arrêter en cas de risque système ou de dépassement des limites autorisées. Ne pas transformer une indisponibilité en zéro.

## EXP-01 — Stockage (F01)

Allouer 16, 32 et 64 Mio, toucher effectivement les pages, conserver cinq secondes par palier puis libérer. Enregistrer allocations logiques, occupation mémoire accessible, durée et périmètre. Référence logique : taille exacte des blocs. Vérifier la taille et la libération logique ; caractériser séparément RSS et autres grandeurs natives disponibles, sans assimiler mémoire logique et physique. Documenter partage, allocation paresseuse et fréquence d'échantillonnage. Un maximum échantillonné n'est pas nécessairement le maximum réel.

## EXP-02 — Déplacement (F02)

Créer des fichiers déterministes de 1, 16 et 64 Mio et les copier. Vérifier taille et SHA-256 source/destination. Mesurer volume, durée, débit et interface ; définir la fin de copie, notamment la distinction entre retour logiciel et persistance physique. Documenter caches, compteurs natifs et périmètres. L'identité du contenu valide l'équivalence, pas la quantité de trafic physique. Ne pas additionner des compteurs recouvrants.

## EXP-03 — Transformation (F03)

Comparer une boucle de somme de 1 à N avec N(N+1)/2 en arithmétique entière exacte, pour N = 10 000, 100 000, 1 000 000 et 10 000 000. Référence : résultat mathématique exact. Vérifier l'égalité avant toute comparaison. Mesurer durée, temps CPU, cycles, instructions et opérations définies selon disponibilité. Ne pas supposer la supériorité mesurée de la formule ni confondre opérations algorithmiques et instructions matérielles.

## EXP-04 — Conversion (F04)

Convertir JSON tabulaire typé vers CSV puis revenir au JSON, avec 1 000, 10 000 et 100 000 enregistrements déterministes. Définir schéma, encodage, conventions de null et chaîne vide, types et valeurs. Vérifier l'équivalence des champs, types et valeurs après retour. Mesurer séparément les phases, tailles et ressources disponibles ; documenter pertes ou conversions non réversibles.

## EXP-05 — Recherche d'optimisation (F05)

Comparer six tailles de tampon de copie : 4, 16, 64, 256 Kio, 1 et 4 Mio. Critère initial : durée, à contenu équivalent. Fixer fichier, conditions de cache et méthode de comparaison avant essais. Identifier candidats prévus, réellement évalués, valides, échoués et répétitions ; comptabiliser les ressources de recherche. Retester indépendamment le candidat retenu et comparer à la référence initiale. Appliquer les seuils de compensation et de gain strict définis dans METROLOGIE.md seulement si coûts comparables, additifs, stables et économie positive. Ne pas additionner des pics mémoire ni prétendre à une optimalité globale.

## EXP-06 — Énergie (F06)

Observer quatre phases de 30 secondes : repos initial, activité CPU, repos intermédiaire, activité mémoire. Démarrer l'acquisition avant les phases et l'arrêter après. Relever énergie, puissance, horodatages, domaines, couverture et cohérence des compteurs ; documenter résolution, interruptions et éventuels débordements. Utiliser une référence indépendante appropriée si disponible. Distinguer machine entière, domaines matériels et estimations. Sans référence appropriée, tester acquisition et calcul mais ne pas garantir la précision physique. Sans couverture globale démontrée, F06 demeure non validée.

## EXP-07 — Expérience intégrée

Générer des données déterministes ; charger en mémoire (F01), copier (F02), traiter mathématiquement (F03), convertir JSON vers CSV (F04), rechercher une configuration (F05), exécuter indépendamment la solution retenue et vérifier l'équivalence. Acquérir l'énergie (F06) avant, pendant et après les phases pertinentes, ou répartir les mesures sur plusieurs runs identifiés. Ne pas attribuer intégralement un même total à plusieurs phases simultanées. Produire un JSON autonome couvrant les six fonctions, y compris les indisponibilités. Vérifier sa lisibilité humaine puis son interprétation par une IA externe, par transmission manuelle uniquement. Correction C02 : l'acquisition énergétique ne doit pas commencer après les opérations. L'expérience intégrée ne remplace pas les validations physiques individuelles.

## Surcoût instrumental

Comparer A (programme seul), B (observation externe), C (instrumentation coopérative), à conditions et résultats équivalents. Pour T_A > 0, surcoût temporel B/A = 100 × (T_B − T_A)/T_A ; procéder de même pour C et pour l'énergie si les périmètres sont compatibles. Conserver valeurs brutes, répétitions et incertitudes. Ne pas soustraire automatiquement le surcoût. Les marqueurs coopératifs doivent identifier phases et périmètres. Ajuster fréquence et activation des instruments après caractérisation, sans perte silencieuse.

## Preuves attendues

Configurations, entrées et références, résultats attendus et observés, traces, calculs, incertitudes, équivalence, limitations, rapports d'échec et export unique. Voir VALIDATION.md pour la matrice et les critères de passage. Aucun protocole déclaré réussi à ce stade.
