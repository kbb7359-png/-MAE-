"""F05 — inventaire de recherche et seuils exacts par coût additif."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import zip_longest
from typing import TYPE_CHECKING

from mae.experiment import RunRole, schedule_attempts
from mae.instruments.contracts import Origin, Scope, ScopeKind
from mae.metrics.f03_transformation import elapsed, equivalent_comparison
from mae.metrics.model import (
    Category,
    Coverage,
    CoverageKind,
    MetricResult,
    Reference,
    TraceInput,
    Window,
    derived_status,
    result,
    upstream,
)
from mae.metrics.series import NS_PER_SECOND, raw_reference

if TYPE_CHECKING:
    from mae.experiment import RunRecord
    from mae.experiments import ProtocolRun, SearchStudy

CATEGORY = Category.SEARCH
SCOPE = Scope(ScopeKind.SOFTWARE, "opérations internes MAE")
ADDITIVE = {
    "elapsed_time": "s",
    "cpu_time": "s",
    "logical_transfer": "B",
    "accounted_transfer": "B",
    "physical_transfer": "B",
    "energy": "J",
    "cycles": "cycles",
    "instructions": "instructions",
    "algorithmic_operations": "operations",
    "allocation_count": "allocations",
    "allocation_bytes": "B",
    "logical_memory_occupancy": "B·s",
    "rss_occupancy": "B·s",
}


@dataclass(frozen=True, slots=True)
class SearchInventory:
    proposed: tuple[str, ...]
    evaluated: tuple[str, ...]
    valid: tuple[str, ...]
    rejected: tuple[str, ...]
    failed: tuple[str, ...]
    repetition_runs: tuple[tuple[str, tuple[str, ...]], ...]
    criterion: str | None
    candidate_for_retest: str | None
    reference_runs: tuple[str, ...]
    retest_runs: tuple[str, ...]
    reason: str
    search_costs: tuple[MetricResult, ...]
    reference_costs: tuple[MetricResult, ...]
    retest_costs: tuple[MetricResult, ...]
    study: SearchStudy | None = None


def search_inventory(study: SearchStudy) -> SearchInventory:
    evidence = tuple(study.candidates)
    evaluated = tuple(item for item in evidence if item.runs)
    valid = tuple(
        item.candidate_id for item in evaluated if item.median_twice_ns is not None
    )
    failed = tuple(
        item.candidate_id
        for item in evaluated
        if any(run.record.outcome != "completed" for run in item.runs)
    )
    rejected = tuple(
        item.candidate_id
        for item in evaluated
        if item.candidate_id not in valid and item.candidate_id not in failed
    )
    return SearchInventory(
        tuple(item.candidate_id for item in evidence),
        tuple(item.candidate_id for item in evaluated),
        valid,
        rejected,
        failed,
        tuple(
            (item.candidate_id, tuple(run.record.id for run in item.runs))
            for item in evidence
        ),
        evidence[0].configuration.parameters.get("comparison") if evidence else None,
        study.candidate_for_retest,
        tuple(run.record.id for run in study.reference_runs),
        tuple(run.record.id for run in study.retest_runs),
        study.reason,
        tuple(elapsed(run.record, category=CATEGORY) for run in study.search_runs),
        tuple(elapsed(run.record, category=CATEGORY) for run in study.reference_runs),
        tuple(elapsed(run.record, category=CATEGORY) for run in study.retest_runs),
        study,
    )


def _attempts_complete(study: SearchStudy) -> bool:
    candidates = {item.candidate_id: item.configuration for item in study.candidates}
    if not candidates or len(candidates) != len(study.candidates):
        return False
    attempts = (run.record.attempt for run in study.search_runs)
    try:
        aligned = all(
            expected == actual
            for expected, actual in zip_longest(schedule_attempts(candidates), attempts)
        )
    except ValueError:
        return False
    actual_inventory = {candidate: [] for candidate in candidates}
    for run in study.search_runs:
        candidate = run.record.attempt.candidate_id
        if candidate not in candidates or run.config != candidates[candidate]:
            return False
        actual_inventory[candidate].append(run.record)
    return aligned and all(
        tuple(actual_inventory[item.candidate_id])
        == tuple(run.record for run in item.runs)
        for item in study.candidates
    )


def search_duration(inventory: SearchInventory) -> MetricResult:
    costs = inventory.search_costs
    recorded = (
        {run.record.id: run.record for run in inventory.study.search_runs}
        if inventory.study is not None
        else {}
    )
    run_ids = [run_id for metric in costs for run_id in metric.run_ids]
    per_clock = {}
    for metric in costs:
        for window in metric.coverage.windows:
            per_clock.setdefault(window.clock_domain_id, []).append(window)
    overlap = any(
        right.start_ns < left.end_ns
        for windows in per_clock.values()
        for ordered in (sorted(windows, key=lambda window: window.start_ns),)
        for left, right in zip(ordered, ordered[1:])
    )
    observed = tuple(cost for cost in costs if cost.trace.exact_value is not None)
    valid = (
        bool(costs)
        and len(costs) == len(set(run_ids)) == len(run_ids)
        and not overlap
        and all(
            cost.scope == SCOPE and cost.quantity == "elapsed_time" and cost.unit == "s"
            for cost in costs
        )
        and all(
            len(cost.run_ids) == 1
            and cost.run_ids[0] in recorded
            and (
                cost.trace.exact_value is None
                or _bound_cost(cost, recorded[cost.run_ids[0]], whole_run=True)
            )
            for cost in costs
        )
    )
    complete = (
        valid
        and len(observed) == len(costs)
        and inventory.study is not None
        and run_ids == [run.record.id for run in inventory.study.search_runs]
        and _attempts_complete(inventory.study)
    )
    limits = [
        "Somme des durées des tentatives. Les intervalles entre runs ne sont pas inclus."
    ]
    if not complete:
        limits.append(
            "Inventaire incomplet ou coût manquant pour certaines tentatives."
        )
    return result(
        CATEGORY,
        "search_attempts_elapsed_time",
        "Temps écoulé des runs de recherche",
        "s",
        SCOPE,
        method="temps_runs_recherche",
        formula="Σ T_run",
        inputs=tuple(upstream(metric, "run_recherche") for metric in costs),
        value=sum(metric.trace.exact_value for metric in observed)
        if valid and observed
        else None,
        reason=None
        if valid and observed
        else "runs_de_recherche_absents_incomplets_ou_recouvrants",
        coverage=Coverage(CoverageKind.PARTIAL) if valid and observed else Coverage(),
        limits=tuple(limits),
    )


@dataclass(frozen=True, slots=True)
class StabilityEvidence:
    assessment: Reference
    reference_costs: tuple[MetricResult, ...]
    optimized_costs: tuple[MetricResult, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "reference_costs", tuple(self.reference_costs))
        object.__setattr__(self, "optimized_costs", tuple(self.optimized_costs))


@dataclass(frozen=True, slots=True)
class ComparisonEvidence:
    study: SearchStudy
    research_period: RunRecord
    stability: StabilityEvidence | None = None


@dataclass(frozen=True, slots=True)
class Compensation:
    savings: MetricResult
    compensation_runs: MetricResult
    strict_gain_runs: MetricResult


def _eligibility(
    search: MetricResult,
    initial: MetricResult,
    optimized: MetricResult,
    evidence: ComparisonEvidence | None,
) -> str | None:
    if any(metric.trace.exact_value is None for metric in (search, initial, optimized)):
        return "coût_absent"
    if ADDITIVE.get(initial.quantity) != initial.unit:
        return "coût_non_additif"
    if any(
        _cost_signature(metric) != _cost_signature(initial)
        for metric in (search, optimized)
    ):
        return "coûts_incompatibles"
    if (
        not initial.trace.provenance
        or any(
            metric.trace.provenance != initial.trace.provenance
            for metric in (search, optimized)
        )
        or len(initial.trace.provenance) > 1
    ):
        return "provenances_incompatibles"
    if (
        initial.coverage.kind != CoverageKind.COMPLETE
        or optimized.coverage.kind != CoverageKind.COMPLETE
    ):
        return "couverture_exécution_insuffisante"
    if (
        search.trace.exact_value < 0
        or initial.trace.exact_value < 0
        or optimized.trace.exact_value < 0
    ):
        return "coût_négatif"
    if not isinstance(evidence, ComparisonEvidence):
        return "comparabilité_ou_stabilité_non_établie"
    reason = _validate_study(search, initial, optimized, evidence)
    if reason is not None:
        return reason
    # L'admissibilité de l'étude et son évaluation référencée ne démontrent
    # pas la stabilité métrologique. D05 ne résout ici que le modèle à coûts
    # constants sur un jeu synthétique, sans fixer de tolérance de dispersion.
    if initial.trace.provenance != (Origin.SYNTHETIC,):
        return "stabilité_métrologique_non_établie"
    if any(
        cost.trace.exact_value != selected.trace.exact_value
        for selected, repetitions in (
            (initial, evidence.stability.reference_costs),
            (optimized, evidence.stability.optimized_costs),
        )
        for cost in repetitions
    ):
        return "coûts_synthétiques_non_constants"
    return None


def _cost_signature(metric: MetricResult) -> tuple:
    return (
        metric.quantity,
        metric.definition,
        metric.unit,
        metric.scope,
        metric.trace.method,
        metric.trace.version,
        metric.trace.formula,
    )


def _window(run: RunRecord) -> Window | None:
    if run.started_ns is not None and run.ended_ns is not None:
        return Window(run.clock_domain_id, run.started_ns, run.ended_ns)
    return None


def _bound_cost(
    metric: MetricResult, run: RunRecord, *, whole_run: bool = False
) -> bool:
    window = _window(run)
    covered = metric.coverage.windows
    if (
        metric.run_ids != (run.id,)
        or metric.trace.provenance != (run.origin,)
        or window is None
        or metric.coverage.kind != CoverageKind.COMPLETE
        or not covered
        or (
            whole_run
            and (covered[0].start_ns, covered[-1].end_ns)
            != (window.start_ns, window.end_ns)
        )
        or not all(window.contains(part) for part in covered)
    ):
        return False
    leaves = metric.cost_sources
    if metric.trace.method == "temps_écoulé" and metric.quantity == "elapsed_time":
        if len(leaves) != 1 or metric.trace.exact_value != Fraction(
            metric.coverage.duration_ns, NS_PER_SECOND
        ):
            return False
        leaf = next(iter(leaves))
        if leaf == Reference("run", run.id, run.id):
            return covered == (window,)
        phase = next((p for p in run.phases if p.id == leaf.phase_id), None)
        return (
            not whole_run
            and phase is not None
            and leaf == Reference("phase", phase.id, run.id, phase.id)
            and phase.key == "copy"
            and (covered[0].start_ns, covered[-1].end_ns)
            == (phase.started_ns, phase.ended_ns)
        )
    acquisition = run.acquisition
    if acquisition is None:
        return False
    native = {
        raw_reference(run.id, reading)
        for capture in acquisition.captures
        for reading in capture.readings
    }
    return bool(leaves) and leaves <= native


def _execution_basis(metric: MetricResult, run: RunRecord) -> str | None:
    if not _bound_cost(metric, run):
        return None
    windows = metric.coverage.windows
    envelope = (windows[0].start_ns, windows[-1].end_ns)
    if envelope == (run.started_ns, run.ended_ns) and not any(
        ref.phase_id for ref in metric.cost_sources
    ):
        return "run"
    phase = next((p for p in run.phases if p.key == "copy"), None)
    if phase is not None and envelope == (phase.started_ns, phase.ended_ns):
        return "copy"
    return None


def _conditions(run: ProtocolRun) -> tuple:
    config = run.config
    controlled = {
        name: value
        for name, value in config.parameters.items()
        if name not in ("buffer", "purpose")
    }
    return (
        run.record.environment_id,
        run.record.origin,
        config.protocol,
        config.operations,
        config.inputs,
        config.expected,
        config.equivalence,
        config.instruments,
        config.limits,
        controlled,
    )


def _verified_copy(run: ProtocolRun) -> str | None:
    record, config = run.record, run.config
    if (
        record.config_id != config.id
        or record.origin != config.origin
        or record.outcome != "completed"
        or record.equivalence.rule != config.equivalence
        or record.equivalence.outcome != "passed"
        or tuple(check.rule for check in record.acceptance)
        != config.acceptance_criteria
        or any(check.outcome != "passed" for check in record.acceptance)
    ):
        return None
    if config.protocol.name not in ("EXP-05", "EXP-07") or not (
        len(config.operations) == 1 and config.operations[0].name == "mae.copy"
    ):
        return None
    phases = {phase.id for phase in record.phases if phase.key == config.result_phase}
    for item in record.results:
        if item.phase_id not in phases or not hasattr(item.value, "get"):
            continue
        digest = item.value.get("reference_sha256")
        if (
            isinstance(digest, str)
            and len(digest) == 64
            and all(char in "0123456789abcdef" for char in digest)
            and item.value.get("source_sha256")
            == item.value.get("destination_sha256")
            == digest
            and item.value.get("source_size")
            == item.value.get("destination_size")
            == config.parameters.get("size")
        ):
            return digest
    return None


def _campaign_marker(period: RunRecord, attempts: list[RunRecord]) -> bool:
    """L'enveloppe rattache explicitement l'inventaire au run de recherche."""
    marker = next(
        (phase for phase in period.phases if phase.key == "research_campaign"), None
    )
    if (
        marker is None
        or period.outcome != "completed"
        or (marker.started_ns, marker.ended_ns) != (period.started_ns, period.ended_ns)
    ):
        return False
    witness = next(
        (item.value for item in period.results if item.phase_id == marker.id), None
    )
    return isinstance(witness, Mapping) and witness.get("search_attempt_ids") == tuple(
        run.id for run in attempts
    )


def _independent_repetitions(
    baseline: tuple[ProtocolRun, ...], retests: tuple[ProtocolRun, ...]
) -> bool:
    configs = {
        runs[0].record.attempt.candidate_id: runs[0].config
        for runs in (baseline, retests)
    }
    if len(configs) != 2 or None in configs:
        return False
    try:
        observed = {run.record.attempt for run in (*baseline, *retests)}
        if len(observed) != len(baseline) + len(retests):
            return False
        return (
            all(attempt in observed for attempt in schedule_attempts(configs))
            and all(
                sum(run.record.attempt.role == "pilot" for run in runs) >= 2
                and all(run.config == runs[0].config for run in runs)
                for runs in (baseline, retests)
            )
            and len(observed)
            == sum(
                sum(config.repetition.count(role) for role in RunRole)
                for config in configs.values()
            )
        )
    except ValueError:
        return False


def _validate_study(
    search: MetricResult,
    initial: MetricResult,
    optimized: MetricResult,
    evidence: ComparisonEvidence,
) -> str | None:
    study, period, stability = (
        evidence.study,
        evidence.research_period,
        evidence.stability,
    )
    campaign = _window(period)
    if (
        campaign is None
        or not _bound_cost(search, period, whole_run=True)
        or not _attempts_complete(study)
    ):
        return "couverture_recherche_insuffisante"
    attempts = [item.record for item in study.search_runs]
    attempt_windows = [_window(item) for item in attempts]
    attempt_ids = {item.id for item in attempts}
    if (
        not attempts
        or not _campaign_marker(period, attempts)
        or len(attempt_ids) != len(attempts)
        or period.id in attempt_ids
        or any(w is None or not campaign.contains(w) for w in attempt_windows)
        or any(
            right.start_ns < left.end_ns
            for left, right in zip(attempt_windows, attempt_windows[1:])
        )
        or any(
            item.environment_id != period.environment_id or item.origin != period.origin
            for item in attempts
        )
    ):
        return "tentatives_de_recherche_incomplètes_ou_recouvrantes"
    baseline, retests = study.reference_runs, study.retest_runs
    if not baseline or not retests or not study.candidate_for_retest:
        return "retest_indépendant_non_établi"
    selected = next(
        (
            candidate
            for candidate in study.candidates
            if candidate.candidate_id == study.candidate_for_retest
        ),
        None,
    )
    compared = (*baseline, *retests)
    ids = {run.record.id for run in compared}
    if (
        selected is None
        or selected.median_twice_ns is None
        or len(ids) != len(compared)
        or ids & (attempt_ids | {period.id})
        or any(
            (window := _window(run.record)) is None
            or window.clock_domain_id != campaign.clock_domain_id
            or window.start_ns < campaign.end_ns
            for run in compared
        )
        or not _independent_repetitions(baseline, retests)
    ):
        return "retest_indépendant_non_établi"
    compared_windows = sorted(
        (_window(run.record) for run in compared), key=lambda window: window.start_ns
    )
    if any(
        right.start_ns < left.end_ns
        for left, right in zip(compared_windows, compared_windows[1:])
    ):
        return "retest_indépendant_non_établi"
    prototype = baseline[0]
    if (
        any(
            _conditions(run) != _conditions(prototype)
            for run in (*compared, *study.search_runs)
        )
        or prototype.record.environment_id != period.environment_id
        or any(
            run.config.parameters.get("purpose") != "independent_reference"
            or run.config.parameters.get("buffer")
            != run.config.parameters.get("baseline_buffer")
            for run in baseline
        )
        or any(
            run.config.parameters.get("purpose") != "independent_retest"
            or run.config.parameters.get("buffer")
            != selected.configuration.parameters.get("buffer")
            for run in retests
        )
    ):
        return "conditions_de_comparaison_incompatibles"
    digests = [_verified_copy(run) for run in (*compared, *selected.runs)]
    if (
        None in digests
        or len(set(digests)) != 1
        or not equivalent_comparison(
            prototype.record.equivalence, retests[0].record.equivalence
        )
    ):
        return "équivalence_non_établie"
    if stability is None or stability.assessment != Reference(
        "stability_assessment", stability.assessment.id, period.id
    ):
        return "stabilité_non_établie"
    bases = set()
    for submitted, repeats, selected_metric in (
        (stability.reference_costs, baseline, initial),
        (stability.optimized_costs, retests, optimized),
    ):
        expected = {run.record.id: run.record for run in repeats}
        supplied = {
            cost.run_ids[0]: cost for cost in submitted if len(cost.run_ids) == 1
        }
        if (
            len(expected) < 2
            or len(supplied) != len(submitted)
            or supplied.keys() != expected.keys()
            or selected_metric not in submitted
            or any(
                _cost_signature(cost) != _cost_signature(selected_metric)
                or cost.trace.exact_value is None
                for run_id, cost in supplied.items()
            )
        ):
            return "stabilité_ou_rattachement_des_coûts_non_établi"
        bases.update(
            _execution_basis(cost, expected[run_id])
            for run_id, cost in supplied.items()
        )
    if len(bases) != 1 or None in bases:
        return "périmètre_des_exécutions_incompatible"
    return None


def compensation(
    search: MetricResult,
    initial: MetricResult,
    optimized: MetricResult,
    evidence: ComparisonEvidence | None = None,
) -> Compensation:
    inputs = (
        upstream(search, "recherche"),
        upstream(initial, "initial"),
        upstream(optimized, "optimisé"),
    )
    if isinstance(evidence, ComparisonEvidence):
        inputs += tuple(
            TraceInput(
                "tentative_de_recherche",
                "1",
                run.record.outcome.value,
                reference=Reference("run", run.record.id, run.record.id),
            )
            for run in evidence.study.search_runs
        )
        inputs += tuple(
            TraceInput(
                "équivalence_exécution",
                "1",
                run.record.equivalence.outcome.value,
                reference=Reference("run", run.record.id, run.record.id),
            )
            for run in (*evidence.study.reference_runs, *evidence.study.retest_runs)
        )
        if evidence.stability is not None:
            inputs += (
                TraceInput(
                    "stabilité", "1", None, reference=evidence.stability.assessment
                ),
            )
            inputs += tuple(
                upstream(cost, "répétition")
                for cost in (
                    *evidence.stability.reference_costs,
                    *evidence.stability.optimized_costs,
                )
            )
    reason = _eligibility(search, initial, optimized, evidence)
    saving = None if reason else initial.trace.exact_value - optimized.trace.exact_value
    hypotheses = (
        (
            "Scénario synthétique conditionnel à coûts constants. Chaque répétition d'un même groupe fournit exactement le coût utilisé.",
        )
        if reason is None
        else ()
    )
    difference = result(
        CATEGORY,
        "cost_savings",
        initial.definition,
        initial.unit,
        initial.scope,
        method="économie_absolue",
        formula="C_initial - C_optimisé",
        value=saving,
        reason=reason,
        inputs=inputs,
        status=derived_status(initial, optimized),
        hypotheses=hypotheses,
    )
    compensation_runs, strict_runs = None, None
    if saving is not None:
        if saving > 0:
            ratio = search.trace.exact_value / saving
            floor, remainder = divmod(ratio.numerator, ratio.denominator)
            compensation_runs, strict_runs = floor + bool(remainder), floor + 1
        else:
            reason = "économie_non_positive"
    bounds = tuple(
        result(
            CATEGORY,
            quantity,
            definition,
            "operations",
            initial.scope,
            method=quantity,
            formula=formula,
            value=value,
            reason=reason,
            inputs=(upstream(search, "recherche"), upstream(difference, "économie")),
            status=derived_status(search, initial, optimized),
            hypotheses=hypotheses,
            limits=(
                "Seuil mathématique conditionnel. La stabilité métrologique, l'incertitude et la validation scientifique relèvent de D06.",
            ),
        )
        for quantity, definition, formula, value in (
            (
                "compensation_runs",
                "Nombre d'exécutions pour compenser la recherche",
                "ceil(C_recherche / Delta)",
                compensation_runs,
            ),
            (
                "strict_gain_runs",
                "Nombre d'exécutions pour un gain strict",
                "floor(C_recherche / Delta) + 1",
                strict_runs,
            ),
        )
    )
    return Compensation(difference, *bounds)
