"""Lecture des instantanés D03 et contrôles communs de continuité."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from mae.instruments.contracts import DatumKind, Incident, InstrumentCapability, Reading
from mae.metrics.model import (
    Coverage,
    CoverageKind,
    Number,
    Reference,
    TraceInput,
    Window,
    normalize,
    rational,
    unit_factor,
)
from mae.models import DetectionStatus, PermissionStatus

if TYPE_CHECKING:
    from mae.experiment import RunRecord

NS_PER_SECOND = 10**9


@dataclass(frozen=True, slots=True)
class Series:
    run_id: str
    capability: InstrumentCapability
    readings: tuple[Reading, ...]
    excluded_readings: tuple[Reading, ...] = ()
    incidents: tuple[Incident, ...] = ()
    requested: Window | None = None
    accepted_segments: bool = False

    def __post_init__(self) -> None:
        if not self.run_id:
            raise ValueError("Run manquant")
        for field in ("readings", "excluded_readings", "incidents"):
            object.__setattr__(self, field, tuple(getattr(self, field)))

    def inputs(self, unit: str) -> tuple[TraceInput, ...]:
        entries = []
        for label, readings in (
            ("lecture", self.readings),
            ("lecture_exclue", self.excluded_readings),
        ):
            used = label == "lecture"
            for reading in readings:
                reference = raw_reference(self.run_id, reading)
                entries.extend(
                    (
                        TraceInput(
                            label,
                            self.capability.native_unit,
                            reading.value,
                            (reading.origin,),
                            reference,
                            used,
                        ),
                        TraceInput(
                            "t0",
                            "ns",
                            reading.t0_ns,
                            (reading.origin,),
                            reference,
                            used,
                        ),
                        TraceInput(
                            "t1",
                            "ns",
                            reading.t1_ns,
                            (reading.origin,),
                            reference,
                            used,
                        ),
                        TraceInput(
                            "domaine_horloge",
                            "1",
                            reading.clock_domain_id,
                            (reading.origin,),
                            reference,
                            used,
                        ),
                    )
                )
        entries.extend(
            TraceInput(
                f"incident_{issue.operation}",
                "1",
                issue.code,
                reference=Reference(
                    "capability",
                    self.capability.id,
                    self.run_id,
                    capability_id=self.capability.id,
                ),
            )
            for issue in self.incidents
        )
        return (*entries, unit_factor(self.capability.native_unit, unit))


def raw_reference(run_id: str, reading: Reading) -> Reference:
    # Le tuple sérialisé évite les collisions entre identifiants opaques.
    key = repr((run_id, reading.capability_id, reading.segment_id, reading.sequence))
    return Reference("raw", key, run_id, capability_id=reading.capability_id)


def series_from_run(
    run: RunRecord, capability_id: str, *, requested: Window | None = None
) -> Series | None:
    report = run.acquisition
    if report is None:
        return None
    if report.run_id != run.id or report.origin != run.origin:
        raise ValueError("Rapport d'acquisition étranger au run")
    for capture in report.captures:
        matches = [cap for cap in capture.capabilities if cap.id == capability_id]
        if not matches:
            continue
        (capability,) = matches
        if capability.environment_id != run.environment_id:
            raise ValueError("Capacité d'un autre environnement")
        readings = tuple(
            reading
            for reading in capture.readings
            if reading.capability_id == capability_id
        )
        excluded = tuple(
            reading
            for reading in capture.excluded_readings
            if reading.capability_id == capability_id
        )
        selected_ids = {item.id for item in capture.capabilities}
        incidents = tuple(
            issue
            for issue in capture.incidents
            if (
                not issue.capability_ids
                or not set(issue.capability_ids) <= selected_ids
                or capability_id in issue.capability_ids
            )
        )
        if report.interrupted:
            incidents += (Incident("acquisition", "interrupted"),)
        # StopReport référence déjà les lectures drainées présentes dans capture.readings.
        return Series(
            run.id,
            capability,
            readings,
            excluded,
            incidents,
            requested,
            accepted_segments=True,
        )
    return None


def midpoint(reading: Reading) -> int:
    return (reading.t0_ns + reading.t1_ns) // 2


def normal_values(series: Series, kind: DatumKind, unit: str) -> tuple[Fraction, ...]:
    cap = series.capability
    if (
        cap.kind != kind
        or cap.availability != DetectionStatus.VERIFIED
        or cap.permission != PermissionStatus.ALLOWED
    ):
        raise ValueError("Capacité incompatible ou non disponible")
    if not series.readings:
        raise ValueError("Lectures absentes")
    seen = set()
    values = []
    for reading in series.readings:
        key = (reading.segment_id, reading.sequence)
        if (
            key in seen
            or reading.capability_id != cap.id
            or reading.origin != cap.instrument.origin
        ):
            raise ValueError("Lecture dupliquée ou étrangère à la capacité")
        seen.add(key)
        if cap.native_range is not None:
            native = rational(reading.value)
            if (
                not rational(cap.native_range[0])
                <= native
                <= rational(cap.native_range[1])
            ):
                raise ValueError("Lecture hors plage native")
        values.append(normalize(reading.value, cap.native_unit, unit))
    return tuple(values)


def measured_window(first: Reading, last: Reading) -> Window:
    if first.clock_domain_id is None or first.clock_domain_id != last.clock_domain_id:
        raise ValueError("Domaines d'horloge incompatibles")
    return Window(first.clock_domain_id, midpoint(first), midpoint(last))


def window_coverage(
    windows: tuple[Window, ...], requested: Window | None, *, partial: bool = False
) -> Coverage:
    if not windows:
        return Coverage(requested=requested)
    if requested is not None:
        partial |= (
            windows[0].start_ns != requested.start_ns
            or windows[-1].end_ns != requested.end_ns
        )
    return Coverage(
        CoverageKind.PARTIAL if partial else CoverageKind.COMPLETE, windows, requested
    )


def integrate(
    series: Series, unit: str, max_gap_ns: int
) -> tuple[Fraction | None, Coverage, tuple[str, ...]]:
    if type(max_gap_ns) is not int or max_gap_ns <= 0:
        raise ValueError("Limite de lacune positive requise")
    values = normal_values(series, DatumKind.GAUGE, unit)
    if series.incidents and not series.accepted_segments:
        raise ValueError("Continuité des intervalles incertaine après incident")
    readings = series.readings
    domain = readings[0].clock_domain_id
    if domain is None or any(reading.clock_domain_id != domain for reading in readings):
        raise ValueError("Domaines d'horloge incompatibles")
    if series.requested is not None and series.requested.clock_domain_id != domain:
        raise ValueError("Fenêtre demandée d'un autre domaine")
    windows = []
    area = Fraction(0)
    limits = set()
    # L'ordre natif est la preuve d'ordre. Une inversion ou un recouvrement
    # des fenêtres de lecture bloque l'intégration plutôt que de retrier le brut.
    for i, (left, right) in enumerate(zip(readings, readings[1:])):
        if right.t0_ns < left.t1_ns:
            raise ValueError("Fenêtres de lecture inversées ou recouvrantes")
        window = measured_window(left, right)
        if series.requested is not None and not series.requested.contains(window):
            limits.add("Fenêtre hors demande exclue sans extrapolation.")
            continue
        if (
            right.segment_id != left.segment_id
            or right.sequence != left.sequence + 1
            or window.duration_ns > max_gap_ns
        ):
            limits.add("Lacune ou rupture exclue sans interpolation.")
            continue
        if not window.duration_ns:
            limits.add("Intervalle nul exclu.")
            continue
        windows.append(window)
        area += (values[i] + values[i + 1]) * Fraction(
            window.duration_ns, 2 * NS_PER_SECOND
        )
    if series.incidents or series.excluded_readings:
        limits.add("Incidents ou lectures exclues présents dans l'acquisition.")
    coverage = window_coverage(tuple(windows), series.requested, partial=bool(limits))
    return (area if windows else None), coverage, tuple(sorted(limits))


@dataclass(frozen=True, slots=True)
class CounterContinuity:
    """Preuve de continuité et d'une borne stricte sur l'incrément total."""

    evidence: Reference
    module: Number
    maximum_increment: Number


def delta(
    series: Series, unit: str, proof: CounterContinuity | None = None
) -> tuple[Fraction, Coverage]:
    values = normal_values(series, DatumKind.COUNTER, unit)
    readings = series.readings
    if len(readings) < 2 or series.incidents or series.excluded_readings:
        raise ValueError("Continuité du compteur non établie")
    first = readings[0]
    if any(
        item.segment_id != first.segment_id
        or not item.clock_domain_id
        or item.clock_domain_id != first.clock_domain_id
        for item in readings
    ):
        raise ValueError("Segment ou domaine de compteur incompatible")
    for left, right in zip(readings, readings[1:]):
        if right.t0_ns < left.t1_ns or right.sequence <= left.sequence:
            raise ValueError("Compteur désordonné")
        if right.sequence != left.sequence + 1 and proof is None:
            raise ValueError("Lacune de séquence sans preuve de continuité")
    wraps = sum(right < left for left, right in zip(values, values[1:]))
    change = values[-1] - values[0]
    if proof is not None:
        module = normalize(proof.module, series.capability.native_unit, unit)
        maximum = normalize(
            proof.maximum_increment, series.capability.native_unit, unit
        )
        if (
            not 0 <= maximum < module
            or any(value >= module for value in values)
            or wraps > 1
        ):
            raise ValueError("Module ou nombre de tours non admissible")
        if proof.evidence.run_id not in (
            None,
            series.run_id,
        ) or proof.evidence.capability_id not in (None, series.capability.id):
            raise ValueError("Preuve de continuité d'un autre compteur")
        change += wraps * module
        if not 0 <= change <= maximum:
            raise ValueError("Incrément incompatible avec la borne prouvée")
    elif wraps or series.capability.native_range is not None:
        raise ValueError("Reset ou débordement ambigu")
    window = measured_window(first, readings[-1])
    return change, window_coverage((window,), series.requested)


def counter_inputs(
    series: Series, unit: str, proof: CounterContinuity | None
) -> tuple[TraceInput, ...]:
    inputs = series.inputs(unit)
    if proof is None:
        return inputs
    unit = series.capability.native_unit
    return inputs + (
        TraceInput("module", unit, proof.module, reference=proof.evidence),
        TraceInput(
            "incrément_maximal", unit, proof.maximum_increment, reference=proof.evidence
        ),
    )
