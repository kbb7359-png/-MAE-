# Sécurité

**Statut :** référence documentaire intégrée, en revue ; conception non implémentée. Le [cahier des charges](../CAHIER_DES_CHARGES.md) prime.

Source : dossier de reprise du 3 décembre 2026, annexe A (sections reprises ci-dessous) et annexe C (audit).

## Sécurité

MAE doit fonctionner localement par défaut.

Principes :

- Exécuter uniquement des programmes autorisés.
- Ne pas télécharger ou exécuter automatiquement du code non vérifié.
- Ne pas élever automatiquement les privilèges.
- Ne pas installer automatiquement des pilotes.
- Ne pas transmettre automatiquement les données.
- Limiter les durées et ressources des expériences.
- Vérifier les dépendances.
- Appliquer le principe du moindre privilège.
- Examiner les rapports avant publication.
- Ne pas publier de secrets, chemins personnels ou informations sensibles inutiles.

MAE ne doit pas être présenté comme un environnement de sécurité isolé ou une sandbox.

Le PC du responsable ne doit pas devenir un runner GitHub Actions public auto-hébergé.

---

## Contrôles proposés

Avant exécution : vérifier programme, arguments, périmètre et limites de ressources. En cas d’interruption : arrêter les acquisitions et libérer les ressources ; signaler les données incomplètes. Avant export ou publication : examiner les données sensibles et préserver la traçabilité scientifique sans divulgation inutile. Aucune transmission automatique. Les mécanismes précis et tests de sécurité restent à définir. Voir [DEPENDANCES.md](DEPENDANCES.md) et [EXPORT.md](EXPORT.md).
