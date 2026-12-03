"""F04 — vecteurs aller et retour et preuves d'équivalence D04-B."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mae.instruments.contracts import Scope, ScopeKind
from mae.metrics.f03_transformation import elapsed
from mae.metrics.model import (
    Category,
    MetricResult,
    RecordedValue,
    Reference,
    TraceInput,
    recorded_metric,
    result,
    upstream,
)
from mae.metrics.series import raw_reference

if TYPE_CHECKING:
    from mae.experiment import PhaseRecord, RunRecord
    from mae.experiments import ProtocolRun

CATEGORY = Category.CONVERSION
SCOPE = Scope(ScopeKind.SOFTWARE, "opérations internes MAE")
PROFILE = "mae.tabular-json-csv/1"


@dataclass(frozen=True, slots=True)
class PhaseCost:
    metric: MetricResult
    attribution: Reference


@dataclass(frozen=True, slots=True)
class ConversionCosts:
    forward: tuple[MetricResult, ...]
    reverse: tuple[MetricResult, ...]
    profile: str | None
    equivalent: bool | None
    equivalence_evidence: Reference | None
    run_outcome: str


_RESOURCES = {
    "temporary_memory": "B",
    "logical_transfer": "B",
    "accounted_transfer": "B",
    "physical_transfer": "B",
    "energy": "J",
    "cpu_time": "s",
    "algorithmic_operations": "operations",
}


def _attributed(
    cost: PhaseCost,
    phase: PhaseRecord,
    observed: dict,
    record: RunRecord,
) -> bool:
    metric, ref = cost.metric, cost.attribution
    leaves = metric.cost_sources
    if (
        not leaves
        or metric.trace.exact_value is None
        or any(
            leaf.run_id != record.id or leaf.phase_id not in (None, phase.id)
            for leaf in leaves
        )
    ):
        return False
    if ref.kind == "protocol_evidence":
        event = {"to_csv": "csv_output", "from_csv": "json_output"}[phase.key]
        if event not in observed or metric.quantity != "logical_transfer":
            return False
        index, details = observed[event]
        return (
            ref.id == f"{record.id}:evidence:{index}"
            and metric.trace.exact_value == details["bytes"]
            and metric.trace.provenance == (record.origin,)
            and leaves == {ref}
            and metric.scope == phase.scope
        )
    if ref.kind != "phase_result" or ref.id != phase.id:
        return False
    matches = [item.value for item in record.results if item.phase_id == phase.id]
    if len(matches) != 1 or not isinstance(matches[0], Mapping):
        return False
    evidence = matches[0].get("cost_attributions", ())
    if not isinstance(evidence, tuple):
        return False
    source_ids = tuple(sorted(leaf.id for leaf in leaves))
    for entry in evidence:
        if (
            not isinstance(entry, Mapping)
            or entry.get("metric_id") != metric.id
            or entry.get("sources") != source_ids
        ):
            continue
        if metric.coverage.windows:
            if entry.get("mode") != "window" or record.acquisition is None:
                return False
            native = {
                raw_reference(record.id, reading)
                for capture in record.acquisition.captures
                for reading in capture.readings
                if reading.clock_domain_id == record.clock_domain_id
                and phase.started_ns <= reading.t0_ns <= reading.t1_ns <= phase.ended_ns
                and any(
                    cap.id == reading.capability_id and cap.scope == metric.scope
                    for cap in capture.capabilities
                )
            }
            return leaves <= native
        # Un événement non temporel doit être attesté comme émission directe
        # de la phase. Les alias numériques d'un compteur global sont exclus.
        return (
            entry.get("mode") == "direct_event"
            and all(
                leaf.kind == "phase_event" and leaf.phase_id == phase.id
                for leaf in leaves
            )
            and metric.quantity not in ("energy", "cpu_time")
        )
    return False


def conversion_costs(
    run: ProtocolRun, *, resources: tuple[PhaseCost, ...] = ()
) -> ConversionCosts:
    if run.config.protocol.name not in ("EXP-04", "EXP-07"):
        raise ValueError("Protocole sans aller-retour tabulaire attendu")
    record = run.record
    observed = {}
    for index, event in enumerate(run.evidence):
        observed[event.kind] = (index, event.details)
    profile = observed.get("tabular_input", (None, {}))[1].get("profile")
    check = None
    proof = None
    if profile == PROFILE and "typed_round_trip" in observed:
        index, details = observed["typed_round_trip"]
        check = details["identical"]
        proof = Reference(
            "protocol_evidence", f"{record.id}:evidence:{index}", record.id
        )

    phases = {
        phase.key: phase
        for phase in record.phases
        if phase.key in ("to_csv", "from_csv")
    }
    claimed = {}
    by_phase = {}
    for cost in resources:
        metric, ref = cost.metric, cost.attribution
        phase = next((p for p in phases.values() if p.id == ref.phase_id), None)
        attributed = (
            phase is not None
            and ref.run_id == record.id
            and metric.run_ids == (record.id,)
        )
        if (
            not attributed
            or metric.quantity not in _RESOURCES
            or metric.unit != _RESOURCES[metric.quantity]
        ):
            raise ValueError("Attribution ou grandeur de conversion incompatible")
        if metric.coverage.windows and (
            phase.started_ns is None
            or phase.ended_ns is None
            or any(
                window.clock_domain_id != record.clock_domain_id
                or window.start_ns < phase.started_ns
                or window.end_ns > phase.ended_ns
                for window in metric.coverage.windows
            )
        ):
            raise ValueError("Fenêtre de coût hors de sa phase de conversion")
        keys = tuple(
            (item.kind, item.id, item.run_id, item.capability_id)
            for item in metric.cost_sources
        )
        if any(key in claimed and claimed[key] != phase.id for key in keys):
            raise ValueError("Même preuve de coût attribuée à plusieurs phases")
        if not _attributed(cost, phase, observed, record):
            raise ValueError("Attribution du coût non démontrée pour la phase")
        claimed.update(dict.fromkeys(keys, phase.id))
        if metric.quantity in by_phase.setdefault(phase.key, {}):
            raise ValueError("Grandeur dupliquée dans un vecteur de conversion")
        by_phase[phase.key][metric.quantity] = result(
            CATEGORY,
            metric.quantity,
            metric.definition,
            metric.unit,
            metric.scope,
            method="coût_attribué",
            formula="valeur du résultat amont",
            value=metric.trace.exact_value,
            reason=metric.reason,
            status=metric.status,
            coverage=metric.coverage,
            inputs=(
                upstream(metric, "coût_amont"),
                TraceInput("attribution", "1", ref.id, reference=ref),
            ),
        )

    def vector(
        phase_key: str, input_key: str, output_key: str
    ) -> tuple[MetricResult, ...]:
        phase = phases.get(phase_key)
        if phase is None:
            source = Reference("run", record.id, record.id)
            duration = result(
                CATEGORY,
                "elapsed_time",
                "Temps écoulé de la conversion",
                "s",
                SCOPE,
                method="temps_écoulé",
                formula="(t_fin-t_début)/10^9",
                reason="phase_absente",
                inputs=(TraceInput("run", "1", record.id, (record.origin,), source),),
            )
        else:
            duration = elapsed(record, phase.id, category=CATEGORY)
        sizes = []
        for quantity, key in (("input_size", input_key), ("output_size", output_key)):
            evidence = None
            if key in observed and phase is not None and phase.started_ns is not None:
                index, details = observed[key]
                reference = Reference(
                    "protocol_evidence",
                    f"{record.id}:evidence:{index}",
                    record.id,
                    phase.id,
                )
                evidence = RecordedValue(
                    details["bytes"], "B", phase.scope, reference, record.origin
                )
            sizes.append(
                recorded_metric(
                    CATEGORY,
                    quantity,
                    "Taille encodée de la représentation",
                    "B",
                    evidence,
                    phase.scope if phase else SCOPE,
                )
            )
        supplied = by_phase.get(phase_key, {})
        missing = tuple(
            recorded_metric(
                CATEGORY,
                quantity,
                "Ressource de conversion attribuable",
                unit,
                None,
                phase.scope if phase else SCOPE,
            )
            for quantity, unit in (
                ("temporary_memory", "B"),
                ("logical_transfer", "B"),
                ("energy", "J"),
            )
            if quantity not in supplied
        )
        return (duration, *sizes, *supplied.values(), *missing)

    return ConversionCosts(
        vector("to_csv", "tabular_input", "csv_output"),
        vector("from_csv", "csv_output", "json_output"),
        profile,
        check,
        proof,
        record.outcome.value,
    )
