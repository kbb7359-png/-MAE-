"""F03 — durées, événements et opérations dans leurs périmètres respectifs."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from mae.instruments.contracts import Scope, ScopeKind
from mae.metrics.model import (
    Category,
    Coverage,
    CoverageKind,
    MetricResult,
    RecordedValue,
    Reference,
    TraceInput,
    Window,
    derived_status,
    recorded_metric,
    result,
    upstream,
)
from mae.metrics.series import NS_PER_SECOND, Series, delta

if TYPE_CHECKING:
    from mae.experiment import CheckResult, RunRecord

CATEGORY = Category.TRANSFORMATION
EVENTS = {
    "elapsed_time_counter": ("elapsed_time", "s"),
    "process_cpu_time_counter": ("cpu_time", "s"),
    "cpu_user_time": ("cpu_user_time", "s"),
    "cpu_system_time": ("cpu_system_time", "s"),
    "cycles": ("cycles", "cycles"),
    "instructions": ("instructions", "instructions"),
}


def elapsed(
    run: RunRecord, phase_id: str | None = None, *, category: Category = CATEGORY
) -> MetricResult:
    scope = Scope(ScopeKind.SOFTWARE, "opérations internes MAE")
    start, end = run.started_ns, run.ended_ns
    if phase_id is not None:
        phase = next((p for p in run.phases if p.id == phase_id), None)
        if phase is None:
            raise ValueError("Phase étrangère au run")
        scope, start, end = phase.scope, phase.started_ns, phase.ended_ns
    reference = Reference(
        "phase" if phase_id else "run", phase_id or run.id, run.id, phase_id
    )
    window = (
        Window(run.clock_domain_id, start, end)
        if start is not None and end is not None
        else None
    )
    return result(
        category,
        "elapsed_time",
        "Temps écoulé entre marqueurs monotones",
        "s",
        scope,
        method="temps_écoulé",
        formula="(t_fin-t_début)/10^9",
        inputs=(
            TraceInput(
                "début",
                "ns",
                start,
                (run.origin,) if start is not None else (),
                reference,
            ),
            TraceInput(
                "fin", "ns", end, (run.origin,) if end is not None else (), reference
            ),
            TraceInput(
                "domaine_horloge", "1", run.clock_domain_id, reference=reference
            ),
        ),
        value=None if window is None else Fraction(window.duration_ns, NS_PER_SECOND),
        coverage=Coverage(CoverageKind.COMPLETE, (window,), window)
        if window
        else Coverage(),
        reason=None if window else "borne_monotone_absente",
    )


@dataclass(frozen=True, slots=True)
class CountingEvidence:
    specification: Reference
    native_definition: str
    event: str
    group: str
    privilege_scope: str
    window: Window
    enabled_ns: int
    running_ns: int


def _counting_inputs(
    series: Series, evidence: CountingEvidence, coverage: Coverage
) -> tuple[TraceInput, ...]:
    cap = series.capability
    ref = evidence.specification
    if (
        ref.kind != "native_event_definition"
        or ref.run_id != series.run_id
        or ref.capability_id != cap.id
        or evidence.native_definition != cap.native_definition
        or not evidence.group.strip()
        or evidence.privilege_scope not in ("user", "kernel", "user_and_kernel")
        or coverage.kind != CoverageKind.COMPLETE
        or coverage.windows != (evidence.window,)
        or type(evidence.enabled_ns) is not int
        or type(evidence.running_ns) is not int
        or not 0
        < evidence.running_ns
        == evidence.enabled_ns
        == evidence.window.duration_ns
    ):
        raise ValueError("Définition native ou conditions de comptage incompatibles")
    return (
        TraceInput("événement_natif", "1", evidence.event, reference=ref),
        TraceInput("groupe_de_comptage", "1", evidence.group, reference=ref),
        TraceInput(
            "instrument_de_comptage",
            "1",
            repr((cap.instrument.id, cap.instrument.version)),
            reference=ref,
        ),
        TraceInput(
            "privilèges_de_comptage", "1", evidence.privilege_scope, reference=ref
        ),
        TraceInput("temps_activé", "ns", evidence.enabled_ns, reference=ref),
        TraceInput("temps_exécuté", "ns", evidence.running_ns, reference=ref),
    )


def event_count(
    series: Series, *, counting: CountingEvidence | None = None
) -> MetricResult:
    capability = series.capability
    if capability.quantity not in EVENTS:
        raise ValueError("Événement CPU ou matériel non reconnu")
    quantity, unit = EVENTS[capability.quantity]
    reason, value, coverage = None, None, Coverage(requested=series.requested)
    conditions = ()
    try:
        value, coverage = delta(series, unit)
        if counting is not None:
            conditions = _counting_inputs(series, counting, coverage)
    except ValueError as error:
        reason = str(error)
        value = None
        if counting is not None:
            conditions = (
                TraceInput(
                    "comptage_rejeté",
                    "1",
                    repr(counting),
                    reference=counting.specification,
                    used=False,
                ),
            )
    return result(
        CATEGORY,
        quantity,
        capability.native_definition,
        unit,
        capability.scope,
        method="delta_événement",
        formula="C_fin - C_début après normalisation",
        inputs=series.inputs(unit, None if reason is None else frozenset())
        + conditions,
        value=value,
        reason=reason,
        coverage=coverage,
    )


def _aligned(left: MetricResult, right: MetricResult) -> bool:
    return (
        left.scope == right.scope
        and left.run_ids == right.run_ids
        and len(left.run_ids) == 1
        and left.coverage.windows == right.coverage.windows
        and bool(left.coverage.windows)
        and left.coverage.kind == right.coverage.kind == CoverageKind.COMPLETE
        and left.trace.provenance == right.trace.provenance
        and {ref.phase_id for ref in left.references if ref.phase_id is not None}
        == {ref.phase_id for ref in right.references if ref.phase_id is not None}
        and not set(left.references) & set(right.references)
    )


def _counted_together(
    left: MetricResult, right: MetricResult, left_event: str, right_event: str
) -> bool:
    fields = (
        "groupe_de_comptage",
        "instrument_de_comptage",
        "privilèges_de_comptage",
        "temps_activé",
        "temps_exécuté",
    )

    def profile(metric: MetricResult) -> dict:
        return {
            item.role: item.value
            for item in metric.trace.inputs
            if item.used
            and item.reference is not None
            and item.reference.kind == "native_event_definition"
        }

    a, b = profile(left), profile(right)
    return (
        _aligned(left, right)
        and a.get("événement_natif") == left_event
        and b.get("événement_natif") == right_event
        and all(key in a and a[key] == b.get(key) for key in fields)
        and (
            left_event != "cpu_user" or a["privilèges_de_comptage"] == "user_and_kernel"
        )
    )


def cpu_total(user: MetricResult, system: MetricResult) -> MetricResult:
    admissible = (
        user.quantity == "cpu_user_time"
        and system.quantity == "cpu_system_time"
        and user.unit == system.unit == "s"
        and _counted_together(user, system, "cpu_user", "cpu_system")
        and user.value is not None
        and system.value is not None
    )
    return result(
        CATEGORY,
        "cpu_time",
        "Cumul CPU utilisateur et système",
        "s",
        user.scope,
        method="cumul_cpu",
        formula="T_utilisateur + T_système",
        inputs=(upstream(user, "utilisateur"), upstream(system, "système")),
        coverage=user.coverage if admissible else Coverage(),
        value=user.trace.exact_value + system.trace.exact_value if admissible else None,
        reason=None if admissible else "composantes_cpu_incompatibles_ou_manquantes",
        status=derived_status(user, system),
    )


def operations(
    evidence: RecordedValue | None, scope: Scope, definition: str
) -> MetricResult:
    if not definition:
        raise ValueError("Définition des opérations algorithmiques requise")
    return recorded_metric(
        CATEGORY, "algorithmic_operations", definition, "operations", evidence, scope
    )


def ipc(instructions: MetricResult, cycles: MetricResult) -> MetricResult:
    admissible = (
        instructions.quantity == "instructions"
        and cycles.quantity == "cycles"
        and instructions.unit == "instructions"
        and cycles.unit == "cycles"
        and instructions.value is not None
        and cycles.value is not None
        and cycles.value > 0
        and _counted_together(
            instructions, cycles, "instructions_retired", "core_cycles_unhalted"
        )
    )
    return result(
        CATEGORY,
        "ipc",
        "Instructions par cycle sur fenêtre commune",
        "1",
        instructions.scope,
        method="ipc",
        formula="instructions / cycles",
        inputs=(upstream(instructions, "instructions"), upstream(cycles, "cycles")),
        value=instructions.trace.exact_value / cycles.trace.exact_value
        if admissible
        else None,
        reason=None if admissible else "compteurs_incompatibles_absents_ou_cycles_nuls",
        coverage=instructions.coverage if admissible else Coverage(),
        status=derived_status(instructions, cycles),
    )


def equivalent_comparison(left: CheckResult, right: CheckResult) -> bool:
    return left.rule == right.rule and left.outcome == right.outcome == "passed"
