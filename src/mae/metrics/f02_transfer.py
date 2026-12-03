"""F02 — transfert logique et deltas par interface et direction."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from mae.instruments.contracts import Scope, ScopeKind
from mae.metrics.model import (
    Category,
    Coverage,
    MetricResult,
    Reference,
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
)

if TYPE_CHECKING:
    from mae.experiments import ProtocolRun


@dataclass(frozen=True, slots=True)
class PhysicalTransferEvidence:
    specification: Reference
    native_definition: str
    native_unit: str
    interface: str
    direction: str
    instrument_id: str
    instrument_version: str
    # Seul le compteur d'octets au niveau physique qualifie cette mesure.
    layer: str


@dataclass(frozen=True, slots=True)
class TransferBoundary:
    interface: str
    direction: str
    accounting: str
    evidence: PhysicalTransferEvidence | Reference | None = None

    def __post_init__(self) -> None:
        if (
            not self.interface
            or self.direction not in ("read", "write", "rx", "tx")
            or self.accounting not in ("logical", "accounted", "physical")
        ):
            raise ValueError("Interface, direction ou nature du volume invalide")


def transfer_counter(
    series: Series,
    boundary: TransferBoundary,
    *,
    continuity: CounterContinuity | None = None,
) -> tuple[MetricResult, MetricResult]:
    capability = series.capability
    evidence = boundary.evidence
    reference = (
        evidence.specification
        if isinstance(evidence, PhysicalTransferEvidence)
        else evidence
    )
    reason, amount = None, None
    coverage = Coverage(requested=series.requested)
    try:
        if capability.quantity not in (
            "interface_bytes",
            "transferred_bytes",
            f"{boundary.direction}_bytes",
        ):
            raise ValueError("Compteur de transfert incompatible avec la direction")
        if boundary.accounting == "physical" and (
            not isinstance(evidence, PhysicalTransferEvidence)
            or reference.kind != "native_transfer_definition"
            or reference.run_id != series.run_id
            or reference.capability_id != capability.id
            or reference.phase_id is not None
            or evidence.layer
            != (
                "wire_octets" if boundary.direction in ("rx", "tx") else "medium_octets"
            )
            or (evidence.interface, evidence.direction)
            != (boundary.interface, boundary.direction)
            or (evidence.native_definition, evidence.native_unit)
            != (capability.native_definition, capability.native_unit)
            or (evidence.instrument_id, evidence.instrument_version)
            != (capability.instrument.id, capability.instrument.version)
            or capability.scope != Scope(ScopeKind.INTERFACE, boundary.interface)
            or capability.quantity != f"{boundary.direction}_bytes"
        ):
            raise ValueError("Preuve du périmètre physique absente ou incompatible")
        if reference is not None and (
            reference.run_id not in (None, series.run_id)
            or reference.capability_id not in (None, capability.id)
        ):
            raise ValueError("Preuve d'interface étrangère au compteur")
        amount, coverage = delta(series, "B", continuity)
    except ValueError as error:
        reason = str(error)
    description = f"{boundary.accounting}/{boundary.interface}/{boundary.direction}: {capability.native_definition}"
    definition = (
        TraceInput("interface", "1", boundary.interface),
        TraceInput("direction", "1", boundary.direction),
        TraceInput("volume", "1", boundary.accounting, reference=reference),
    )
    if isinstance(evidence, PhysicalTransferEvidence):
        definition += (
            TraceInput(
                "spécification_native", "1", repr(evidence), reference=reference
            ),
        )
    volume = result(
        Category.MOVEMENT,
        f"{boundary.accounting}_transfer",
        description,
        "B",
        capability.scope,
        method="delta_transfert",
        formula="C_fin - C_début; + R si débordement prouvé",
        value=amount,
        reason=reason,
        coverage=coverage,
        inputs=counter_inputs(series, "B", continuity, used=reason is None)
        + definition,
        limits=("Chaque interface et chaque direction sont rapportées séparément.",),
    )
    duration = Fraction(coverage.duration_ns, NS_PER_SECOND)
    return volume, result(
        Category.MOVEMENT,
        "transfer_rate",
        description,
        "B/s",
        capability.scope,
        method="débit_transfert",
        formula="V / T",
        coverage=coverage,
        inputs=(
            upstream(volume, "volume"),
            TraceInput("durée_couverte", "s", duration),
        ),
        value=amount / duration if amount is not None and duration > 0 else None,
        reason=reason or ("durée_nulle" if not duration else None),
    )


def logical_copy_from_protocol(run: ProtocolRun) -> MetricResult:
    record = run.record
    scope = Scope(ScopeKind.SOFTWARE, "opérations internes MAE")
    definition = "Octets logiques acceptés par le flux d'écriture Python"
    for index, item in enumerate(run.evidence):
        if item.kind == "logical_copy":
            phase = next((p for p in record.phases if p.key == "copy"), None)
            ref = Reference(
                "protocol_evidence",
                f"{record.id}:evidence:{index}",
                record.id,
                phase.id if phase else None,
            )
            limit = (
                (
                    "Copie incomplète. Le volume décrit les écritures confirmées avant l'arrêt.",
                )
                if not item.details["streams_closed_normally"]
                else ()
            )
            return result(
                Category.MOVEMENT,
                "logical_transfer",
                definition,
                "B",
                scope,
                method="écritures_logicielles_observées",
                formula="Σ octets acceptés par les écritures",
                value=item.details["bytes_written"],
                inputs=(
                    TraceInput(
                        "écritures",
                        "B",
                        item.details["bytes_written"],
                        (record.origin,),
                        ref,
                    ),
                ),
                limits=limit
                + ("Trafic physique et persistance non documentés par ce volume.",),
            )
    return recorded_metric(
        Category.MOVEMENT, "logical_transfer", definition, "B", None, scope
    )
