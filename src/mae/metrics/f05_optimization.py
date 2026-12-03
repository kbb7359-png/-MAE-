"""F05 — inventaire de recherche et seuils exacts par coût additif."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mae.instruments.contracts import Scope, ScopeKind
from mae.metrics.f03_transformation import elapsed, equivalent_comparison
from mae.metrics.model import (
    Category,
    CoverageKind,
    MetricResult,
    Reference,
    TraceInput,
    derived_status,
    result,
    upstream,
)

if TYPE_CHECKING:
    from mae.experiment import CheckResult
    from mae.experiments import SearchStudy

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
    )


def search_duration(inventory: SearchInventory) -> MetricResult:
    costs = inventory.search_costs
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
    valid = (
        bool(costs)
        and len(costs) == len(set(run_ids)) == len(run_ids)
        and not overlap
        and all(
            cost.scope == SCOPE and cost.trace.exact_value is not None for cost in costs
        )
    )
    return result(
        CATEGORY,
        "elapsed_time",
        "Temps écoulé des runs de recherche",
        "s",
        SCOPE,
        method="temps_runs_recherche",
        formula="Σ T_run",
        inputs=tuple(upstream(metric, "run_recherche") for metric in costs),
        value=sum(metric.trace.exact_value for metric in costs) if valid else None,
        reason=None if valid else "runs_de_recherche_absents_incomplets_ou_recouvrants",
        limits=(
            "Somme des durées des tentatives. Les intervalles entre runs ne sont pas inclus.",
        ),
    )


@dataclass(frozen=True, slots=True)
class ComparisonEvidence:
    reference_equivalence: CheckResult
    optimized_equivalence: CheckResult
    reference_run: Reference
    independent_retest_run: Reference
    comparability: Reference | None
    stability: Reference | None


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
        (metric.quantity, metric.unit, metric.scope)
        != (initial.quantity, initial.unit, initial.scope)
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
    if evidence is None or not equivalent_comparison(
        evidence.reference_equivalence, evidence.optimized_equivalence
    ):
        return "équivalence_non_établie"
    if evidence.comparability is None or evidence.stability is None:
        return "comparabilité_ou_stabilité_non_établie"
    reference, retest = evidence.reference_run, evidence.independent_retest_run
    if (
        reference.kind != "run"
        or retest.kind != "run"
        or reference.id == retest.id
        or initial.run_ids != (reference.id,)
        or optimized.run_ids != (retest.id,)
        or not search.run_ids
        or {reference.id, retest.id} & set(search.run_ids)
    ):
        return "retest_indépendant_non_établi"
    if (
        search.trace.exact_value < 0
        or initial.trace.exact_value < 0
        or optimized.trace.exact_value < 0
    ):
        return "coût_négatif"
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
    if evidence is not None:
        inputs += (
            TraceInput(
                "équivalence_initiale",
                "1",
                f"{evidence.reference_equivalence.rule.name}@{evidence.reference_equivalence.rule.version}:{evidence.reference_equivalence.outcome}",
                reference=evidence.reference_run,
            ),
            TraceInput(
                "équivalence_retest",
                "1",
                f"{evidence.optimized_equivalence.rule.name}@{evidence.optimized_equivalence.rule.version}:{evidence.optimized_equivalence.outcome}",
                reference=evidence.independent_retest_run,
            ),
            TraceInput("comparabilité", "1", None, reference=evidence.comparability),
            TraceInput("stabilité", "1", None, reference=evidence.stability),
        )
    reason = _eligibility(search, initial, optimized, evidence)
    saving = None if reason else initial.trace.exact_value - optimized.trace.exact_value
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
            hypotheses=(
                "Coûts additifs, stables et comparables selon les références fournies.",
            ),
            limits=(
                "Seuil mathématique. La décision métrologique et l'incertitude relèvent de D06.",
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
