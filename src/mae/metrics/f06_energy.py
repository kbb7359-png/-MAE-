"""F06 — énergie par domaine et puissance moyenne sur les durées couvertes."""

from fractions import Fraction

from mae.instruments.contracts import Origin, Scope, ScopeKind
from mae.metrics.model import (
    Category,
    Coverage,
    CoverageKind,
    MetricResult,
    RecordedValue,
    Status,
    TraceInput,
    recorded_metric,
    result,
    upstream,
)
from mae.metrics.series import (
    NS_PER_SECOND,
    CounterContinuity,
    Series,
    counter_inputs,
    delta,
    integrate,
)

CATEGORY = Category.ENERGY
MACHINE = Scope(ScopeKind.WHOLE_MACHINE, "machine entière")


def _validate_source(series: Series, quantity: str) -> None:
    cap = series.capability
    if cap.quantity != quantity:
        raise ValueError("Grandeur énergétique incompatible")
    if (
        cap.scope.kind == ScopeKind.WHOLE_MACHINE
        and cap.instrument.origin != Origin.SYNTHETIC
    ):
        raise ValueError("Source globale réelle indisponible")
    if cap.scope.kind not in (ScopeKind.WHOLE_MACHINE, ScopeKind.COMPONENT):
        raise ValueError("Domaine énergétique matériel requis")


def energy_counter(
    series: Series, *, continuity: CounterContinuity | None = None
) -> MetricResult:
    cap = series.capability
    value, coverage, reason = None, Coverage(requested=series.requested), None
    try:
        _validate_source(series, "energy")
        value, coverage = delta(series, "J", continuity)
    except ValueError as error:
        reason = str(error)
    return result(
        CATEGORY,
        "energy",
        cap.native_definition,
        "J",
        cap.scope,
        method="delta_énergie",
        formula="C_fin - C_début; + R si débordement prouvé",
        value=value,
        coverage=coverage,
        reason=reason,
        inputs=counter_inputs(series, "J", continuity, used=reason is None),
        steps=(
            "Vérifier identité, horloge, segment et continuité.",
            "Appliquer le module documenté si admissible, puis exprimer en J.",
        ),
        limits=("Résultat limité au domaine matériel et à l'intervalle du compteur.",),
    )


def integrate_power(series: Series, *, max_gap_ns: int) -> MetricResult:
    cap = series.capability
    value, coverage, reason, limits = (
        None,
        Coverage(requested=series.requested),
        None,
        (),
    )
    observations = series.inputs("W", frozenset())
    try:
        _validate_source(series, "power")
        value, coverage, limits, observations = integrate(series, "W", max_gap_ns)
        if value is None:
            reason = "aucun_intervalle_admissible"
    except ValueError as error:
        reason = str(error)
    return result(
        CATEGORY,
        "energy",
        cap.native_definition,
        "J",
        cap.scope,
        method="intégrale_trapézoïdale_puissance",
        formula="Σ (P_i+P_(i+1))/2 × Δt_i",
        value=value,
        coverage=coverage,
        reason=reason,
        inputs=observations + (TraceInput("lacune_maximale", "ns", max_gap_ns),),
        hypotheses=(
            "Approximation trapézoïdale limitée aux paires adjacentes admissibles.",
            "Horodatage représenté par le milieu entier inférieur de t0 et t1.",
        ),
        steps=(
            "Normaliser la puissance en W.",
            "Additionner les trapèzes admissibles en J.",
        ),
        limits=limits,
    )


def average_power(energy: MetricResult) -> MetricResult:
    duration = Fraction(energy.coverage.duration_ns, NS_PER_SECOND)
    compatible = (
        energy.category == CATEGORY
        and energy.quantity == "energy"
        and energy.unit == "J"
    )
    valid = compatible and duration > 0 and energy.trace.exact_value is not None
    return result(
        CATEGORY,
        "average_power",
        energy.definition,
        "W",
        energy.scope,
        method="puissance_moyenne",
        formula="E / durée_couverte",
        value=energy.trace.exact_value / duration if valid else None,
        coverage=energy.coverage,
        reason=None if valid else "énergie_ou_durée_positive_indisponible",
        inputs=(
            upstream(energy, "énergie"),
            TraceInput("durée_couverte", "s", duration),
        ),
        status=Status.ESTIMATED
        if energy.status == Status.ESTIMATED
        else Status.CALCULATED,
    )


def estimated_energy(estimate: RecordedValue, definition: str) -> MetricResult:
    if not estimate.estimated or not estimate.method:
        raise ValueError("Preuve et modèle d'estimation requis")
    return recorded_metric(
        CATEGORY, "energy", definition, "J", estimate, estimate.scope
    )


def whole_machine_energy(*domains: MetricResult) -> MetricResult:
    """Indisponibilité réelle; accepte une preuve globale synthétique isolée."""
    if len(domains) == 1:
        candidate = domains[0]
        if (
            candidate.category == CATEGORY
            and candidate.quantity == "energy"
            and candidate.unit == "J"
            and candidate.provenance == "synthetic"
            and candidate.scope.kind == ScopeKind.WHOLE_MACHINE
            and candidate.status == Status.CALCULATED
            and candidate.coverage.kind == CoverageKind.COMPLETE
            and candidate.coverage.requested is not None
            and candidate.coverage.duration_ns > 0
        ):
            return candidate
    return result(
        CATEGORY,
        "energy",
        "Énergie de la machine entière",
        "J",
        MACHINE,
        method="énergie_globale",
        formula="observation globale directe ou intégrale globale admissible",
        reason="source_globale_sondée_et_autorisée_indisponible",
        inputs=tuple(upstream(metric, "domaine_proposé") for metric in domains),
        limits=(
            "Les domaines partiels, potentiellement recouvrants, ne sont pas agrégés.",
        ),
    )
