"""F01 — volumes, occupation et événements d'allocation observés."""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING

from mae.instruments.contracts import DatumKind, Scope, ScopeKind
from mae.metrics.model import (
    Category,
    Coverage,
    CoverageKind,
    MetricResult,
    RecordedValue,
    Reference,
    TraceInput,
    Window,
    normalize,
    recorded_metric,
    result,
)
from mae.metrics.series import NS_PER_SECOND, Series, integrate, midpoint, normal_values

if TYPE_CHECKING:
    from mae.experiments import ProtocolRun

CATEGORY = Category.STORAGE
STORAGE_KINDS = {"logical_memory", "rss", "vms", "uss", "pss", "persistent_storage"}


def storage_volume(
    evidence: RecordedValue | None, scope: Scope, kind: str = "logical_memory"
) -> MetricResult:
    if kind not in STORAGE_KINDS:
        raise ValueError("Grandeur de stockage inconnue")
    return recorded_metric(
        CATEGORY,
        kind,
        "Volume selon la définition de stockage déclarée",
        "B",
        evidence,
        scope,
    )


def sampled_maximum(series: Series) -> MetricResult:
    cap = series.capability
    reason, value, coverage = None, None, Coverage(requested=series.requested)
    contributing = set()
    try:
        values = normal_values(series, DatumKind.GAUGE, "B")
        if (
            cap.quantity not in STORAGE_KINDS
            and cap.quantity != "process_resident_memory"
        ):
            raise ValueError("Grandeur de stockage incompatible")
        domain = series.readings[0].clock_domain_id
        if domain is None or any(
            item.clock_domain_id != domain for item in series.readings
        ):
            raise ValueError("Domaine d'horloge inconnu ou incompatible")
        points = {}
        for index, (reading, measured) in enumerate(zip(series.readings, values)):
            time = midpoint(reading)
            point = Window(domain, time, time)
            if series.requested is None or series.requested.contains(point):
                contributing.add(index)
                points[time] = max(points.get(time, measured), measured)
        if not points:
            raise ValueError("Aucune lecture dans la fenêtre demandée")
        coverage = Coverage(
            CoverageKind.POINTS,
            tuple(Window(domain, t, t) for t in sorted(points)),
            series.requested,
        )
        value = max(points.values())
    except ValueError as error:
        reason = str(error)
    return result(
        CATEGORY,
        f"{cap.quantity}_sampled_maximum",
        cap.native_definition,
        "B",
        cap.scope,
        method="maximum_échantillonné",
        formula="max(M_i)",
        value=value,
        reason=reason,
        inputs=series.inputs("B", frozenset(contributing))
        + (
            TraceInput(
                "sélection_des_points",
                "1",
                "Seuls les points dans la fenêtre demandée sont utilisés.",
            ),
        ),
        coverage=coverage,
        limits=("Maximum des points disponibles. Pic réel inconnu.",),
    )


def occupancy(series: Series, *, max_gap_ns: int) -> tuple[MetricResult, MetricResult]:
    cap = series.capability
    reason, area, coverage, limits = (
        None,
        None,
        Coverage(requested=series.requested),
        (),
    )
    observations = series.inputs("B", frozenset())
    try:
        if (
            cap.quantity not in STORAGE_KINDS
            and cap.quantity != "process_resident_memory"
        ):
            raise ValueError("Grandeur de stockage incompatible")
        area, coverage, limits, observations = integrate(series, "B", max_gap_ns)
        if area is None:
            reason = "aucun_intervalle_admissible"
    except ValueError as error:
        reason = str(error)
    inputs = observations + (TraceInput("lacune_maximale", "ns", max_gap_ns),)
    common = dict(
        inputs=inputs,
        coverage=coverage,
        reason=reason,
        limits=limits,
        hypotheses=(
            "Approximation trapézoïdale entre lectures adjacentes admissibles.",
            "Horodatage représenté par le milieu entier inférieur de t0 et t1.",
        ),
        steps=(
            "Normaliser la jauge en B et les intervalles en s.",
            "Exclure les lacunes et sommer les trapèzes.",
        ),
    )
    cumulative = result(
        CATEGORY,
        f"{cap.quantity}_occupancy",
        cap.native_definition,
        "B·s",
        cap.scope,
        method="occupation_trapèzes",
        formula="Σ (M_i+M_(i+1))/2 × Δt_i",
        value=area,
        **common,
    )
    mean = result(
        CATEGORY,
        f"{cap.quantity}_mean",
        cap.native_definition,
        "B",
        cap.scope,
        method="occupation_moyenne",
        formula="S / Σ Δt_i",
        **common,
        value=None
        if area is None
        else area / Fraction(coverage.duration_ns, NS_PER_SECOND),
    )
    return cumulative, mean


def occupation_duration(
    window: Window | None, evidence: Reference, scope: Scope, origin
) -> MetricResult:
    return result(
        CATEGORY,
        "occupation_duration",
        "Durée d'occupation aux deux bornes établies",
        "s",
        scope,
        method="borne_occupation",
        formula="(t_fin-t_début)/10^9",
        value=None if window is None else Fraction(window.duration_ns, NS_PER_SECOND),
        inputs=(
            TraceInput(
                "début", "ns", window.start_ns if window else None, (origin,), evidence
            ),
            TraceInput(
                "fin", "ns", window.end_ns if window else None, (origin,), evidence
            ),
        ),
        coverage=Coverage(CoverageKind.COMPLETE, (window,), window)
        if window
        else Coverage(),
        reason=None if window else "bornes_occupation_absentes",
    )


def allocations(
    events: tuple[RecordedValue, ...],
    scope: Scope,
    *,
    observed_empty: Reference | None = None,
    empty_origin=None,
) -> tuple[MetricResult, MetricResult]:
    reason, values = None, ()
    inputs = tuple(event.trace_input("allocation") for event in events)
    if observed_empty is not None and empty_origin is not None and not events:
        inputs = (
            TraceInput(
                "inventaire_vide_observé",
                "allocations",
                0,
                (empty_origin,),
                observed_empty,
            ),
        )
    try:
        if not inputs:
            raise ValueError("Événements d'allocation absents")
        if len({event.evidence for event in events}) != len(events) or any(
            event.scope != scope or event.estimated for event in events
        ):
            raise ValueError("Événements d'allocation incompatibles ou dupliqués")
        values = tuple(normalize(event.value, event.unit, "B") for event in events)
    except ValueError as error:
        reason = str(error)
    return tuple(
        result(
            CATEGORY,
            quantity,
            definition,
            unit,
            scope,
            method="événements_allocation",
            formula=formula,
            inputs=inputs,
            value=value if reason is None else None,
            reason=reason,
            limits=(
                "Inventaire des événements observés, couverture exhaustive non déduite.",
            ),
        )
        for quantity, definition, unit, formula, value in (
            (
                "allocation_count",
                "Nombre d'allocations observées",
                "allocations",
                "nombre(a_j)",
                len(values),
            ),
            (
                "allocation_bytes",
                "Volume cumulé des allocations observées",
                "B",
                "Σ a_j",
                sum(values),
            ),
        )
    )


def logical_volume_from_protocol(run: ProtocolRun) -> MetricResult:
    record = run.record
    scope = Scope(ScopeKind.SOFTWARE, "opérations internes MAE")
    for index, item in enumerate(run.evidence):
        if item.kind == "logical_allocation":
            phase = next(
                (p for p in record.phases if p.key in ("allocate", "load")), None
            )
            ref = Reference(
                "protocol_evidence",
                f"{record.id}:evidence:{index}",
                record.id,
                phase.id if phase else None,
            )
            return storage_volume(
                RecordedValue(item.details["bytes"], "B", scope, ref, record.origin),
                scope,
            )
    return storage_volume(None, scope)
