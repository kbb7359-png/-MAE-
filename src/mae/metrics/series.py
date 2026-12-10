"""Lecture des instantanés D03 et contrôles communs de continuité."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from mae.instruments.contracts import (
    DatumKind,
    Incident,
    InstrumentCapability,
    Origin,
    Reading,
)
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

    def inputs(
        self, unit: str, contributing: frozenset[int] | None = None
    ) -> tuple[TraceInput, ...]:
        entries = []
        for label, readings in (
            ("lecture", self.readings),
            ("lecture_exclue", self.excluded_readings),
        ):
            for index, reading in enumerate(readings):
                used = label == "lecture" and (
                    contributing is None or index in contributing
                )
                reference = raw_reference(self.run_id, reading)
                entries.extend(
                    (
                        TraceInput(
                            label if used else "lecture_exclue",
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
) -> tuple[Fraction | None, Coverage, tuple[str, ...], tuple[TraceInput, ...]]:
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
    contributing = set()
    intervals = []
    # L'ordre natif est la preuve d'ordre. Une inversion ou un recouvrement
    # des fenêtres de lecture bloque l'intégration plutôt que de retrier le brut.
    for i, (left, right) in enumerate(zip(readings, readings[1:])):
        if right.t0_ns < left.t1_ns:
            raise ValueError("Fenêtres de lecture inversées ou recouvrantes")
        window = measured_window(left, right)
        rejection = None
        if series.requested is not None and not series.requested.contains(window):
            rejection = "Fenêtre hors demande exclue sans extrapolation."
        elif (
            right.segment_id != left.segment_id
            or right.sequence != left.sequence + 1
            or window.duration_ns > max_gap_ns
        ):
            rejection = "Lacune ou rupture exclue sans interpolation."
        elif not window.duration_ns:
            rejection = "Intervalle nul exclu."
        else:
            contributing.update((i, i + 1))
            windows.append(window)
            area += (values[i] + values[i + 1]) * Fraction(
                window.duration_ns, 2 * NS_PER_SECOND
            )
        if rejection:
            limits.add(rejection)
        endpoints = (
            raw_reference(series.run_id, left),
            raw_reference(series.run_id, right),
        )
        intervals.append(
            TraceInput(
                "intervalle_rejeté" if rejection else "intervalle_admissible",
                "1",
                repr((endpoints[1].id, window.start_ns, window.end_ns, rejection)),
                reference=endpoints[0],
                used=False,
            )
        )
    if series.incidents or series.excluded_readings:
        limits.add("Incidents ou lectures exclues présents dans l'acquisition.")
    coverage = window_coverage(tuple(windows), series.requested, partial=bool(limits))
    return (
        (area if windows else None),
        coverage,
        tuple(sorted(limits)),
        series.inputs(unit, frozenset(contributing)) + tuple(intervals),
    )


@dataclass(frozen=True, slots=True)
class CounterResetGeneration:
    """Témoin synthétique distinct, incrémenté à chaque réinitialisation du compteur cible."""

    model: Reference
    observations: Series


@dataclass(frozen=True, slots=True)
class CounterContinuity:
    """Preuve de continuité et d'une borne stricte sur l'incrément total."""

    evidence: Reference
    module: Number
    maximum_increment: Number
    window: Window | None = None
    segment_id: str | None = None
    sequences: tuple[int, int] | None = None
    wrap_sequence: int | None = None
    maximum_rate: Number | None = None
    specification: Reference | None = None
    reset_generation: CounterResetGeneration | None = None


def _exclude_counter_reset(
    series: Series, window: Window, witness: CounterResetGeneration | None
) -> None:
    cap = series.capability
    if witness is None or cap.instrument.origin != Origin.SYNTHETIC:
        raise ValueError(
            "Continuité de l'état du compteur non démontrée : réinitialisation non exclue"
        )
    model, source = witness.model, witness.observations
    monitor = source.capability
    if (
        model.kind != "synthetic_reset_generation"
        or model.run_id != series.run_id
        or model.capability_id != cap.id
        or model.phase_id is not None
        or source.run_id != series.run_id
        or monitor.id == cap.id
        or monitor.instrument != cap.instrument
        or monitor.scope != cap.scope
        or monitor.quantity != "counter_reset_generation"
        or monitor.native_unit != "1"
        or monitor.native_range is not None
        or source.incidents
        or source.excluded_readings
    ):
        raise ValueError("Témoin de génération incompatible avec le compteur")
    values = normal_values(source, DatumKind.COUNTER, "1")
    observations = source.readings
    first, last = observations[0], observations[-1]
    if (
        len(observations) < 2
        or first.t1_ns >= window.start_ns
        or last.t0_ns <= window.end_ns
        or any(
            reading.clock_domain_id != window.clock_domain_id
            or reading.segment_id != first.segment_id
            or type(reading.value) is not int
            for reading in observations
        )
        or any(
            right.sequence != left.sequence + 1 or right.t0_ns < left.t1_ns
            for left, right in zip(observations, observations[1:])
        )
    ):
        raise ValueError(
            "Témoin de génération sans bornes continues autour de l'intervalle"
        )
    if any(value != values[0] for value in values):
        raise ValueError(
            "Génération du compteur modifiée : réinitialisation possible ou observée"
        )


def _counter_bound(
    series: Series,
    unit: str,
    proof: CounterContinuity,
    wraps: tuple[int, ...],
    values: tuple[Fraction, ...],
) -> tuple[Fraction, Fraction]:
    first, last = series.readings[0], series.readings[-1]
    bracket = Window(first.clock_domain_id, first.t0_ns, last.t1_ns)
    cap = series.capability
    if (
        proof.evidence.kind != "counter_continuity"
        or proof.evidence.run_id != series.run_id
        or proof.evidence.capability_id != cap.id
        or proof.evidence.phase_id is not None
        or proof.window != bracket
        or proof.segment_id != first.segment_id
        or proof.sequences != (first.sequence, last.sequence)
        or proof.specification is None
        or proof.specification.kind != "counter_specification"
        or proof.specification.capability_id != cap.id
        or proof.specification.run_id not in (None, series.run_id)
        or proof.maximum_rate is None
    ):
        raise ValueError("Preuve de continuité incomplète ou étrangère au compteur")
    native_unit = cap.native_unit
    module = normalize(proof.module, native_unit, unit)
    maximum = normalize(proof.maximum_increment, native_unit, unit)
    rate = rational(proof.maximum_rate)
    native_bound = rate * Fraction(bracket.duration_ns, NS_PER_SECOND)
    if (
        rate < 0
        or native_bound > rational(proof.maximum_increment)
        or not 0 <= maximum < module
        or any(value >= module for value in values)
        or wraps != (() if proof.wrap_sequence is None else (proof.wrap_sequence,))
    ):
        raise ValueError("Débordement, module ou borne d'incrément non démontrés")
    if cap.native_range is not None:
        low, high = map(rational, cap.native_range)
        native_module = rational(proof.module)
        compatible = high + 1 == native_module and all(
            type(r.value) is int for r in series.readings
        )
        if low != 0 or not compatible:
            raise ValueError("Module incohérent avec la plage native")
    _exclude_counter_reset(series, bracket, proof.reset_generation)
    bound = native_bound * unit_factor(native_unit, unit).value
    return module, bound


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
    wraps = tuple(
        reading.sequence
        for reading, left, right in zip(readings[1:], values, values[1:])
        if right < left
    )
    change = values[-1] - values[0]
    if proof is not None:
        module, bound = _counter_bound(series, unit, proof, wraps, values)
        change += len(wraps) * module
        if not 0 <= change <= bound:
            raise ValueError("Incrément incompatible avec la borne prouvée")
    elif wraps or series.capability.native_range is not None:
        raise ValueError("Reset ou débordement ambigu")
    window = measured_window(first, readings[-1])
    return change, window_coverage((window,), series.requested)


def counter_inputs(
    series: Series, unit: str, proof: CounterContinuity | None, *, used: bool = True
) -> tuple[TraceInput, ...]:
    inputs = series.inputs(unit, None if used else frozenset())
    if proof is None:
        return inputs
    native_unit = series.capability.native_unit
    witness = proof.reset_generation
    if witness is not None:
        inputs += (
            TraceInput(
                "modèle_du_témoin_de_génération",
                "1",
                witness.model.id,
                reference=witness.model,
                used=used,
            ),
            *tuple(
                TraceInput(
                    f"génération_{item.role}",
                    item.unit,
                    item.value,
                    item.origins,
                    item.reference,
                    used=False,
                )
                for item in witness.observations.inputs(
                    "1", None if used else frozenset()
                )
            ),
        )
    return inputs + (
        TraceInput("module", native_unit, proof.module, reference=proof.specification),
        TraceInput(
            "incrément_maximal",
            native_unit,
            proof.maximum_increment,
            reference=proof.evidence,
        ),
        TraceInput(
            "débit_natif_maximal",
            f"{native_unit}/s",
            proof.maximum_rate,
            reference=proof.specification,
        ),
        TraceInput("segment_continu", "1", proof.segment_id, reference=proof.evidence),
        TraceInput(
            "fenêtre_et_séquences",
            "1",
            repr((proof.window, proof.sequences, proof.wrap_sequence)),
            reference=proof.evidence,
        ),
    )
