from dataclasses import fields, replace
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from mae.acquisition import AcquisitionReport, InstrumentCapture
from mae.experiment import CheckOutcome, RunExecution, RunOutcome
from mae.experiment.contracts import OperationResult
from mae.experiments import Profile, Protocol, ProtocolSuite
from mae.instruments.contracts import (
    Batch,
    DatumKind,
    Incident,
    InstrumentCapability,
    InstrumentIdentity,
    Origin,
    Reading,
    Scope,
    ScopeKind,
    StopReport,
)
from mae.metrics import (
    Category,
    CounterContinuity,
    CounterResetGeneration,
    Coverage,
    CoverageKind,
    RecordedValue,
    Reference,
    Series,
    Status,
    Window,
    series_from_run,
)
from mae.metrics import f01_storage as storage
from mae.metrics import f02_transfer as transfer
from mae.metrics import f03_transformation as transform
from mae.metrics import f04_conversion as conversion
from mae.metrics import f05_optimization as search
from mae.metrics import f06_energy as energy
from mae.metrics.model import recorded_metric, result, upstream
from mae.models import (
    DetectionStatus,
    EnvironmentProfile,
    Observation,
    PermissionStatus,
)

S = 10**9
PROCESS = Scope(ScopeKind.PROCESS, "processus observé")
COMPONENT = Scope(ScopeKind.COMPONENT, "machine/soc/cpu")
MACHINE = Scope(ScopeKind.WHOLE_MACHINE, "machine")
SOFTWARE = Scope(ScopeKind.SOFTWARE, "opérations internes MAE")
BOUNDARY = transfer.TransferBoundary("eth0", "rx", "accounted")


def series(
    values,
    *,
    times=None,
    unit="B",
    kind=DatumKind.GAUGE,
    quantity="rss",
    scope=PROCESS,
    origin=Origin.SYNTHETIC,
    native_range=None,
    requested=None,
    run="run",
    segment="segment",
    domain="clock",
):
    instrument = InstrumentIdentity("instrument", "1", origin)
    capability = InstrumentCapability(
        f"cap-{quantity}",
        instrument,
        "fixture",
        quantity,
        f"native {quantity}",
        unit,
        kind,
        scope,
        DetectionStatus.VERIFIED,
        PermissionStatus.ALLOWED,
        "fixture",
        native_range=native_range,
    )
    times = list(range(0, len(values) * S, S)) if times is None else times
    readings = tuple(
        Reading(capability.id, segment, index, instant, instant, value, origin, domain)
        for index, (instant, value) in enumerate(zip(times, values, strict=True))
    )
    return Series(run, capability, readings, requested=requested)


def observed(
    value,
    unit,
    identifier="observation",
    *,
    scope=PROCESS,
    run="run",
    origin=Origin.SYNTHETIC,
    **kwargs,
):
    return RecordedValue(
        value, unit, scope, Reference("raw", identifier, run), origin, **kwargs
    )


def test_f01_documented_storage_vector_and_exact_trace():
    source = series([20, 40, 100, 80, 40, 20], requested=Window("clock", 0, 5 * S))
    maximum = storage.sampled_maximum(source)
    area, average = storage.occupancy(source, max_gap_ns=S)
    assert (maximum.value, area.value, average.value) == (100, 280, 56)
    assert maximum.coverage.kind == CoverageKind.POINTS
    assert (
        area.coverage.kind == CoverageKind.COMPLETE
        and area.coverage.duration_ns == 5 * S
    )
    assert area.trace.exact_value == 280 and area.unit == "B·s"
    assert area.trace.formula and area.trace.version and len(area.references) == 6
    assert all(
        ref.run_id == "run" and ref.capability_id == source.capability.id
        for ref in area.references
    )
    assert area.provenance == "synthetic"
    assert area == storage.occupancy(source, max_gap_ns=S)[0]


def test_f01_partial_cover_no_interpolation_or_real_peak():
    source = series(
        [0, 4, 10, 14], times=[0, S, 5 * S, 6 * S], requested=Window("clock", 0, 8 * S)
    )
    area, average = storage.occupancy(source, max_gap_ns=S)
    assert area.value == 14 and average.value == 7
    assert (
        area.coverage.kind == CoverageKind.PARTIAL
        and area.coverage.duration_ns == 2 * S
    )
    assert len(area.coverage.windows) == 2 and any(
        "Lacune" in limit for limit in area.limits
    )
    assert storage.sampled_maximum(source).value == 14
    assert storage.occupancy(source, max_gap_ns=S // 2)[0].status == Status.UNAVAILABLE


def test_f01_allocations_duration_units_and_missing_data():
    count, total = storage.allocations(
        (observed(0, "B", "A"), observed(2, "Kio", "B")), PROCESS
    )
    assert (count.value, total.value) == (2, 2048)
    assert storage.allocations((), PROCESS)[0].value is None
    empty = Reference("event_inventory", "empty", "run")
    assert (
        storage.allocations(
            (), PROCESS, observed_empty=empty, empty_origin=Origin.REAL
        )[0].value
        == 0
    )
    duplicates = (observed(12, "B"), observed(12, "B"))
    assert storage.allocations(duplicates, PROCESS)[0].status == Status.UNAVAILABLE
    assert storage.storage_volume(observed(57, "s"), PROCESS).value is None
    assert (
        storage.storage_volume(observed(1, "B", scope=COMPONENT), PROCESS).value is None
    )
    assert storage.storage_volume(observed(0, "B"), PROCESS).status == Status.MEASURED
    duration = storage.occupation_duration(
        Window("clock", 2**80, 2**80 + 1), empty, PROCESS, Origin.SYNTHETIC
    )
    assert duration.value == Decimal("0.000000001")


@pytest.mark.parametrize(
    "values, unit, reason",
    [([-1, 0], "B", "domaine"), ([1, 2], "W", "Unité"), ([1], "B", "intervalle")],
)
def test_f01_refuses_invalid_or_insufficient_data(values, unit, reason):
    outcome, _ = storage.occupancy(series(values, unit=unit), max_gap_ns=S)
    assert (
        outcome.status == Status.UNAVAILABLE
        and reason in outcome.reason
        and outcome.references
    )


def test_f02_exact_large_counter_and_zero_duration():
    source = series(
        [2**100 + 13, 2**100 + 18],
        quantity="rx_bytes",
        kind=DatumKind.COUNTER,
        times=[2**90, 2**90 + 2],
    )
    volume, rate = transfer.transfer_counter(source, BOUNDARY)
    assert volume.value == 5 and rate.value == 2_500_000_000
    assert rate.references[0].id == volume.id
    assert volume.scope == PROCESS and "eth0/rx" in volume.definition
    instant = series([3, 3], times=[1, 1], quantity="rx_bytes", kind=DatumKind.COUNTER)
    volume, rate = transfer.transfer_counter(instant, BOUNDARY)
    assert volume.value == 0 and rate.value is None and rate.reason == "durée_nulle"
    physical = transfer.TransferBoundary("eth0", "rx", "physical")
    assert transfer.transfer_counter(source, physical)[0].value is None


def test_f02_rejects_resets_segments_directions_and_marks_partial():
    source = series([90, 10], quantity="rx_bytes", kind=DatumKind.COUNTER)
    reset = transfer.transfer_counter(source, BOUNDARY)[0]
    assert reset.value is None and "ambigu" in reset.reason
    changed = replace(source.readings[1], value=92, segment_id="new")
    assert (
        transfer.transfer_counter(
            replace(source, readings=(source.readings[0], changed)), BOUNDARY
        )[0].value
        is None
    )
    wrong = transfer.TransferBoundary("eth0", "tx", "accounted")
    assert transfer.transfer_counter(source, wrong)[0].value is None
    partial = series(
        [2, 9],
        quantity="rx_bytes",
        kind=DatumKind.COUNTER,
        requested=Window("clock", 0, 2 * S),
    )
    volume, _ = transfer.transfer_counter(partial, BOUNDARY)
    assert volume.value == 7 and volume.coverage.kind == CoverageKind.PARTIAL


def test_f02_physical_qualification_is_bound_to_native_interface():
    scope = Scope(ScopeKind.INTERFACE, "port-1")
    native = series([7, 9], quantity="rx_bytes", kind=DatumKind.COUNTER, scope=scope)
    capability = native.capability
    spec = Reference(
        "native_transfer_definition",
        "octets reçus au niveau physique",
        native.run_id,
        capability_id=capability.id,
    )
    evidence = transfer.PhysicalTransferEvidence(
        spec,
        capability.native_definition,
        capability.native_unit,
        "port-1",
        "rx",
        capability.instrument.id,
        capability.instrument.version,
        "wire_octets",
    )
    boundary = transfer.TransferBoundary("port-1", "rx", "physical", evidence)
    metric, _ = transfer.transfer_counter(native, boundary)
    assert (
        metric.value == 2
        and metric.quantity == "physical_transfer"
        and spec in metric.references
    )
    for bad in (
        Reference("note", "generic"),
        replace(evidence, interface="foreign"),
        replace(evidence, direction="tx"),
        replace(evidence, native_definition="octets de copie"),
        replace(evidence, layer="os_accounted"),
        replace(evidence, specification=replace(spec, run_id="another")),
        replace(evidence, specification=replace(spec, capability_id="another")),
    ):
        rejected, _ = transfer.transfer_counter(native, replace(boundary, evidence=bad))
        assert rejected.value is None and "physique" in rejected.reason


def counted(native, event, **changes):
    window = Window(
        native.readings[0].clock_domain_id,
        native.readings[0].t0_ns,
        native.readings[-1].t0_ns,
    )
    evidence = transform.CountingEvidence(
        Reference(
            "native_event_definition",
            f"description-{event}",
            native.run_id,
            capability_id=native.capability.id,
        ),
        native.capability.native_definition,
        event,
        "same-counting-group",
        "user_and_kernel",
        window,
        window.duration_ns,
        window.duration_ns,
    )
    return transform.event_count(native, counting=replace(evidence, **changes))


def test_f03_cpu_can_exceed_elapsed_and_ipc_requires_compatible_events():
    kwargs = dict(unit="ns", kind=DatumKind.COUNTER)
    user = counted(series([0, 2 * S], quantity="cpu_user_time", **kwargs), "cpu_user")
    system = counted(
        series([0, 3 * S], quantity="cpu_system_time", **kwargs), "cpu_system"
    )
    total = transform.cpu_total(user, system)
    assert total.value == 5 and total.coverage.duration_ns == S
    cycle_series = series(
        [0, 2], unit="cycles", quantity="cycles", kind=DatumKind.COUNTER
    )
    instruction_series = series(
        [0, 7], unit="instructions", quantity="instructions", kind=DatumKind.COUNTER
    )
    ticks = counted(cycle_series, "core_cycles_unhalted")
    instructions = counted(instruction_series, "instructions_retired")
    assert transform.ipc(instructions, ticks).value == Decimal("3.5")
    assert transform.ipc(transform.event_count(instruction_series), ticks).value is None
    assert (
        transform.ipc(counted(instruction_series, "decoded_instructions"), ticks).value
        is None
    )
    assert (
        transform.ipc(
            counted(
                instruction_series, "instructions_retired", privilege_scope="kernel"
            ),
            ticks,
        ).value
        is None
    )
    assert (
        transform.ipc(
            counted(instruction_series, "instructions_retired", group="foreign"), ticks
        ).value
        is None
    )
    assert (
        counted(instruction_series, "instructions_retired", running_ns=S // 2).value
        is None
    )
    assert (
        counted(
            instruction_series,
            "instructions_retired",
            native_definition="another counter",
        ).value
        is None
    )
    assert (
        transform.cpu_total(
            user,
            counted(
                series([0, 3 * S], quantity="cpu_system_time", **kwargs), "other_event"
            ),
        ).value
        is None
    )
    wrong_clock = transform.event_count(
        series(
            [0, 2],
            unit="cycles",
            quantity="cycles",
            kind=DatumKind.COUNTER,
            domain="other",
        )
    )
    zero = transform.event_count(
        series([0, 0], unit="cycles", quantity="cycles", kind=DatumKind.COUNTER)
    )
    assert (
        transform.ipc(instructions, wrong_clock).status
        == transform.ipc(instructions, zero).status
        == Status.UNAVAILABLE
    )
    assert (
        transform.operations(
            observed(15, "operations"), PROCESS, "comparaisons de clés"
        ).value
        == 15
    )


def test_mixed_provenance_preserved_when_calculation_refused():
    real = transform.event_count(
        series(
            [0, 1],
            kind=DatumKind.COUNTER,
            quantity="cpu_user_time",
            unit="s",
            origin=Origin.REAL,
        )
    )
    synthetic = transform.event_count(
        series([0, 1], kind=DatumKind.COUNTER, quantity="cpu_system_time", unit="s")
    )
    combined = transform.cpu_total(real, synthetic)
    assert combined.value is None and combined.provenance == "mixed"
    assert real.provenance == "real" and synthetic.provenance == "synthetic"
    assert set(combined.trace.provenance) == {Origin.REAL, Origin.SYNTHETIC}


def test_f06_power_integration_normalization_and_partial_data():
    source = series(
        [1000, 3000, 2000, 4000],
        unit="mW",
        quantity="power",
        scope=COMPONENT,
        times=[0, S, 4 * S, 5 * S],
        requested=Window("clock", 0, 5 * S),
    )
    joules = energy.integrate_power(source, max_gap_ns=S)
    assert joules.value == 5 and joules.status == Status.CALCULATED
    assert (
        joules.coverage.kind == CoverageKind.PARTIAL
        and joules.coverage.duration_ns == 2 * S
    )
    assert energy.average_power(joules).value == Decimal("2.5")
    assert energy.whole_machine_energy(joules, joules).value is None
    zero = series([0, 0], unit="W", quantity="power", scope=COMPONENT)
    assert energy.average_power(energy.integrate_power(zero, max_gap_ns=S)).value == 0


def cyclic_proof(source, *, wrap_sequence=1, rate=99, maximum=99):
    first, last = source.readings[0], source.readings[-1]
    proof_ref = Reference(
        "counter_continuity", "proof", source.run_id, capability_id=source.capability.id
    )
    specification = Reference(
        "counter_specification",
        "native-specification",
        capability_id=source.capability.id,
    )
    monitor = series(
        [7, 7],
        times=[first.t0_ns - 1, last.t1_ns + 1],
        unit="1",
        quantity="counter_reset_generation",
        kind=DatumKind.COUNTER,
        scope=source.capability.scope,
        run=source.run_id,
        domain=first.clock_domain_id,
        segment="reset-monitor",
    )
    witness = CounterResetGeneration(
        Reference(
            "synthetic_reset_generation",
            "non-wrapping test generation",
            source.run_id,
            capability_id=source.capability.id,
        ),
        monitor,
    )
    return CounterContinuity(
        proof_ref,
        1000,
        maximum,
        Window(first.clock_domain_id, first.t0_ns, last.t1_ns),
        first.segment_id,
        (first.sequence, last.sequence),
        wrap_sequence,
        rate,
        specification,
        witness,
    )


def test_f06_wrap_requires_single_bounded_increment_and_compatible_clock():
    source = series(
        [950, 30],
        unit="µJ",
        quantity="energy",
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
        native_range=(0, 999),
    )
    proof = cyclic_proof(source)
    proof_ref = proof.evidence
    corrected = energy.energy_counter(source, continuity=proof)
    assert corrected.value == Decimal(
        "0.00008"
    ) and corrected.trace.exact_value == Fraction(1, 12500)
    assert proof_ref in corrected.references
    assert (
        energy.energy_counter(
            source, continuity=CounterContinuity(Reference("note", "any"), 1000, 99)
        ).value
        is None
    )
    assert (
        energy.energy_counter(
            source, continuity=replace(proof, window=Window("clock", 0, 2 * S))
        ).value
        is None
    )
    assert (
        energy.energy_counter(
            source, continuity=replace(proof, segment_id="foreign")
        ).value
        is None
    )
    assert (
        energy.energy_counter(
            source, continuity=replace(proof, wrap_sequence=None)
        ).value
        is None
    )
    assert (
        energy.energy_counter(source, continuity=replace(proof, module=1024)).value
        is None
    )
    assert (
        energy.energy_counter(
            source,
            continuity=replace(proof, evidence=replace(proof_ref, run_id="foreign")),
        ).value
        is None
    )
    for bad in (
        None,
        replace(proof, maximum_increment=1000),
        replace(proof, maximum_increment=79),
    ):
        assert energy.energy_counter(source, continuity=bad).value is None
    reset = replace(source, incidents=(Incident("sample", "reset"),))
    assert energy.energy_counter(reset, continuity=proof).value is None
    other_clock = replace(source.readings[1], clock_domain_id="other")
    assert (
        energy.energy_counter(
            replace(source, readings=(source.readings[0], other_clock)),
            continuity=proof,
        ).value
        is None
    )
    many = series(
        [950, 30, 940, 30],
        unit="µJ",
        quantity="energy",
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
    )
    assert energy.energy_counter(many, continuity=proof).value is None


@pytest.mark.parametrize(
    "quantity,unit,expected",
    [
        ("energy", "µJ", Decimal("0.00008")),
        ("rx_bytes", "B", 80),
    ],
)
def test_cyclic_counter_requires_state_evidence_in_addition_to_temporal_continuity(
    quantity, unit, expected
):
    source = series(
        [950, 30],
        unit=unit,
        quantity=quantity,
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
        native_range=(0, 999),
    )
    proof = cyclic_proof(source)

    def measure(observations, continuity):
        if quantity == "energy":
            return energy.energy_counter(observations, continuity=continuity)
        return transfer.transfer_counter(observations, BOUNDARY, continuity=continuity)[
            0
        ]

    # Les mêmes valeurs se produisent par un tour unique ou par un reset
    # suivi de 30 unités. La borne reste compatible avec ces deux scénarios.
    assert (950 + 80) % 1000 == 0 + 30
    ambiguous = measure(source, replace(proof, reset_generation=None))
    assert ambiguous.value is None and "réinitialisation non exclue" in ambiguous.reason
    assert {
        item.value for item in ambiguous.trace.inputs if item.role == "lecture_exclue"
    } == {950, 30}
    corrected = measure(source, proof)
    assert corrected.value == expected and corrected.provenance == "synthetic"
    assert proof.reset_generation.model in corrected.references

    witness = proof.reset_generation
    monitor = witness.observations
    reset = replace(
        monitor, readings=(monitor.readings[0], replace(monitor.readings[1], value=8))
    )
    rejected = measure(
        source, replace(proof, reset_generation=replace(witness, observations=reset))
    )
    assert (
        rejected.value is None and "Génération du compteur modifiée" in rejected.reason
    )
    assert any(
        item.value == 8
        and item.role == "génération_lecture_exclue"
        and not item.used
        and item.reference.capability_id == monitor.capability.id
        for item in rejected.trace.inputs
    )

    reported = replace(
        source, incidents=(Incident("sample", "reset", (source.capability.id,)),)
    )
    assert measure(reported, proof).value is None
    foreign = replace(witness, model=replace(witness.model, capability_id="foreign"))
    assert measure(source, replace(proof, reset_generation=foreign)).value is None
    short = replace(
        monitor,
        readings=(monitor.readings[0], replace(monitor.readings[-1], t0_ns=S, t1_ns=S)),
    )
    assert (
        measure(
            source,
            replace(proof, reset_generation=replace(witness, observations=short)),
        ).value
        is None
    )
    assert (
        measure(source, replace(proof, maximum_rate=79, maximum_increment=79)).value
        is None
    )
    assert (
        measure(source, replace(proof, maximum_rate=1080, maximum_increment=1080)).value
        is None
    )
    multiple = series(
        [950, 30, 940, 30],
        unit=unit,
        quantity=quantity,
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
        native_range=(0, 999),
    )
    assert measure(multiple, cyclic_proof(multiple, rate=33)).value is None


def test_real_cyclic_counter_cannot_reuse_a_synthetic_reset_witness():
    source = series(
        [950, 30],
        unit="µJ",
        quantity="energy",
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
        native_range=(0, 999),
        origin=Origin.REAL,
    )
    rejected = energy.energy_counter(source, continuity=cyclic_proof(source))
    assert rejected.value is None and "réinitialisation non exclue" in rejected.reason
    assert any(
        item.origins == (Origin.REAL,) and not item.used
        for item in rejected.trace.inputs
    )


def test_f06_real_global_is_unavailable_and_estimates_stay_estimated():
    source = series(
        [2, 4],
        unit="W",
        quantity="power",
        scope=MACHINE,
        requested=Window("clock", 0, S),
    )
    simulated = energy.integrate_power(source, max_gap_ns=S)
    assert energy.whole_machine_energy(simulated) == simulated and simulated.value == 3
    real = series([2, 4], unit="W", quantity="power", scope=MACHINE, origin=Origin.REAL)
    unavailable = energy.integrate_power(real, max_gap_ns=S)
    assert unavailable.value is None and unavailable.provenance is None
    assert any(
        item.origins == (Origin.REAL,) and not item.used
        for item in unavailable.trace.inputs
    )
    coverage = Coverage(CoverageKind.COMPLETE, (Window("clock", 0, S),))
    estimate = observed(
        1,
        "Wh",
        scope=COMPONENT,
        estimated=True,
        method="modèle_externe/1",
        hypotheses=("Hypothèse de test à puissance constante",),
        coverage=coverage,
    )
    metric = energy.estimated_energy(estimate, "estimation documentée")
    assert (
        metric.value == 3600 and energy.average_power(metric).status == Status.ESTIMATED
    )
    assert energy.whole_machine_energy(metric).value is None


def test_series_integrals_exclude_invalid_diagnostics_and_clock_overlap():
    source = series([20, 40], requested=Window("clock", 0, S))
    excluded = replace(source.readings[1], sequence=2, origin=Origin.REAL)
    retained = replace(
        source,
        excluded_readings=(excluded,),
        incidents=(Incident("sample", "origin_mismatch"),),
        accepted_segments=True,
    )
    result = storage.occupancy(retained, max_gap_ns=S)[0]
    assert (
        result.value == 30
        and result.coverage.kind == CoverageKind.PARTIAL
        and result.provenance == "synthetic"
    )
    assert any(
        item.role == "lecture_exclue" and not item.used for item in result.trace.inputs
    )
    unresolved = storage.occupancy(
        replace(retained, accepted_segments=False), max_gap_ns=S
    )[0]
    assert unresolved.value is None and unresolved.references
    overlaps = replace(source.readings[0], t1_ns=S + 1)
    assert (
        storage.occupancy(
            replace(source, readings=(overlaps, source.readings[1])), max_gap_ns=S
        )[0].value
        is None
    )


def test_f01_and_f06_mark_only_contributing_points_and_record_rejected_intervals():
    pattern = [20, 40, 100]
    source = series(pattern, times=[0, S, 7 * S])
    partial = storage.occupancy(source, max_gap_ns=S)[0]
    assert partial.value == 30
    assert {
        item.value
        for item in partial.trace.inputs
        if item.role == "lecture" and item.used
    } == {20, 40}
    assert any(item.value == 100 and not item.used for item in partial.trace.inputs)
    assert (
        sum(item.role == "intervalle_admissible" for item in partial.trace.inputs) == 1
    )
    assert sum(item.role == "intervalle_rejeté" for item in partial.trace.inputs) == 1
    maximum = storage.sampled_maximum(replace(source, requested=Window("clock", 0, S)))
    assert maximum.value == 40 and any(
        item.value == 100 and not item.used for item in maximum.trace.inputs
    )
    native = series(
        pattern, quantity="power", unit="W", scope=COMPONENT, times=[0, S, 7 * S]
    )
    joules = energy.integrate_power(native, max_gap_ns=S)
    assert joules.value == 30 and joules.coverage.kind == CoverageKind.PARTIAL
    assert any(item.value == 40 and item.used for item in joules.trace.inputs)
    assert any(item.value == 100 and not item.used for item in joules.trace.inputs)


def test_metric_rejects_contradictory_values_domains_identities_and_dependencies():
    valid = recorded_metric(
        Category.STORAGE, "rss", "octets", "B", observed(2**90, "B"), PROCESS
    )
    assert valid.value == valid.trace.exact_value == 2**90
    for changed in (0, Decimal(2**90), float(2**90), None):
        with pytest.raises(ValueError):
            replace(valid, value=changed)
    with pytest.raises(ValueError, match="Identité"):
        replace(valid, id="metric-foreign")
    with pytest.raises(ValueError, match="Identité"):
        replace(valid.trace, exact_value=Fraction(21))
    with pytest.raises(ValueError, match="Dépendance"):
        replace(upstream(valid, "coût"), dependency=None)
    with pytest.raises(ValueError, match="négative"):
        result(
            Category.ENERGY,
            "energy",
            "énergie",
            "J",
            COMPONENT,
            method="test",
            formula="-1",
            value=-1,
        )
    with pytest.raises(ValueError, match="entière"):
        result(
            Category.TRANSFORMATION,
            "cycles",
            "cycles",
            "cycles",
            PROCESS,
            method="test",
            formula="x",
            value=Fraction(1, 2),
        )
    rounded = result(
        Category.ENERGY,
        "energy",
        "énergie",
        "J",
        COMPONENT,
        method="test",
        formula="1/3",
        value=Fraction(1, 3),
    )
    assert rounded.value == Decimal("0.3333333333333333333333333333333333")
    assert rounded.trace.exact_value == Fraction(1, 3)


def _timed(source, label, start, duration):
    record = source.record
    ids = {phase.id: f"{label}:{phase.key}" for phase in record.phases}
    phases = tuple(
        replace(
            phase,
            id=ids[phase.id],
            run_id=label,
            parent_id=ids.get(phase.parent_id),
            started_ns=start,
            ended_ns=start + duration,
        )
        for phase in record.phases
    )
    values = tuple(
        replace(item, phase_id=ids[item.phase_id]) for item in record.results
    )
    record = replace(
        record,
        id=label,
        clock_domain_id="campaign-clock",
        started_ns=start,
        ended_ns=start + duration,
        phases=phases,
        results=values,
    )
    return replace(source, execution=RunExecution(record, None))


@pytest.fixture
def copy_campaign(suite, environment, monkeypatch):
    from mae.experiments.workloads import Work

    copy = Work.copy_file

    def timed_copy(self, ctx, src, dst, size):
        copy(self, ctx, src, dst, size)
        for _ in range(size.bit_length() * 20):
            self.clock()

    monkeypatch.setattr(Work, "copy_file", timed_copy)
    study = suite.search(environment)
    assert (
        study.candidate_for_retest
        and len(study.reference_runs) == len(study.retest_runs) == 1
    )
    return study


def compensation_case(study, research, initial, optimized, *, repeats=None):
    # Scénario numérique synthétique. Tous les marqueurs sont posés dans la
    # même horloge contrôlée pour vérifier les relations d'indépendance.
    attempts = tuple(
        _timed(run, f"search-{i}", 0, 0) for i, run in enumerate(study.search_runs)
    )
    groups = tuple(
        replace(
            item,
            runs=tuple(
                run
                for run in attempts
                if run.record.attempt.candidate_id == item.candidate_id
            ),
        )
        for item in study.candidates
    )
    ref = study.reference_runs[0]
    retest = study.retest_runs[0]
    end = research * S
    initial_repeat, optimized_repeat = (
        repeats if repeats is not None else (initial, optimized)
    )
    reference = (
        _timed(ref, "reference-0", end, initial * S),
        _timed(ref, "reference-1", end + initial * S, initial_repeat * S),
    )
    retest_start = end + (initial + initial_repeat) * S
    retested = (
        _timed(retest, "retest-0", retest_start, optimized * S),
        _timed(retest, "retest-1", retest_start + optimized * S, optimized_repeat * S),
    )

    def pilots(runs):
        config = replace(
            runs[0].config, repetition=replace(runs[0].config.repetition, pilots=2)
        )
        return tuple(
            replace(
                run,
                config=config,
                execution=RunExecution(
                    replace(
                        run.record,
                        attempt=replace(
                            run.record.attempt, config_id=config.id, index=index
                        ),
                    ),
                    None,
                ),
            )
            for index, run in enumerate(runs)
        )

    reference, retested = pilots(reference), pilots(retested)
    campaign = _timed(ref, "entire-research-period", 0, end).record
    marker = replace(campaign.phases[0], key="research_campaign")
    campaign = replace(
        campaign,
        phases=(marker, *campaign.phases[1:]),
        results=(
            OperationResult(
                marker.id,
                {"search_attempt_ids": tuple(run.record.id for run in attempts)},
            ),
        ),
    )
    refs = tuple(transform.elapsed(run.record) for run in reference)
    optimized_costs = tuple(transform.elapsed(run.record) for run in retested)
    evidence = search.ComparisonEvidence(
        replace(
            study,
            search_runs=attempts,
            candidates=groups,
            reference_runs=reference,
            retest_runs=retested,
        ),
        campaign,
        search.StabilityEvidence(
            Reference("stability_assessment", "repeat-fixture", campaign.id),
            refs,
            optimized_costs,
        ),
    )
    return (transform.elapsed(campaign), refs[0], optimized_costs[0]), evidence


@pytest.mark.parametrize(
    "cost,economy,compensated,strict",
    [
        (100, 10, 10, 11),
        (105, 10, 11, 11),
        (0, 10, 0, 1),
        (10**90, 10**45, 10**45, 10**45 + 1),
        (10**90 - 1, 10**45, 10**45, 10**45),
        (10**90 + 1, 10**45, 10**45 + 1, 10**45 + 1),
    ],
)
def test_f05_exact_integer_thresholds_and_boundary_cases(
    copy_campaign, cost, economy, compensated, strict
):
    bundle, proof = compensation_case(copy_campaign, cost, 2 * economy, economy)
    with localcontext() as context:
        context.prec = 7
        outcome = search.compensation(*bundle, proof)
    assert outcome.savings.value == economy
    assert (outcome.compensation_runs.value, outcome.strict_gain_runs.value) == (
        compensated,
        strict,
    )
    assert outcome.savings.id in {
        ref.id for ref in outcome.compensation_runs.references
    }
    assert {run.record.id for run in proof.study.search_runs} <= set(
        outcome.strict_gain_runs.run_ids
    )
    assert any(
        "conditionnel" in item for item in outcome.strict_gain_runs.trace.hypotheses
    )
    assert outcome.strict_gain_runs.provenance == "synthetic"


def test_f05_dispersed_repetitions_do_not_allow_arbitrary_pair_selection(copy_campaign):
    bundle, proof = compensation_case(copy_campaign, 100, 20, 10, repeats=(200, 150))
    same_structure = search._validate_study(*bundle, proof)
    assert same_structure is None
    refs = proof.stability.reference_costs
    opt = proof.stability.optimized_costs
    expected_repetitions = {cost.id for cost in (*refs, *opt)}
    for pair in ((refs[0], opt[0]), (refs[1], opt[1])):
        calculation = search.compensation(bundle[0], *pair, proof)
        assert calculation.savings.value is None
        assert calculation.compensation_runs.value is None
        assert calculation.strict_gain_runs.reason == "coûts_synthétiques_non_constants"
        assert not calculation.strict_gain_runs.trace.hypotheses
        assert expected_repetitions <= {
            ref.id for ref in calculation.savings.references
        }


def test_f05_structure_alone_does_not_certify_real_cost_stability(
    copy_campaign, monkeypatch
):
    _, proof = compensation_case(copy_campaign, 100, 20, 10)

    def admit_structure(*args):
        # Isoler le garde-fou métrologique après les vérifications structurelles.
        assert args[-1] is proof
        return None

    monkeypatch.setattr(search, "_validate_study", admit_structure)
    coverage = Coverage(CoverageKind.COMPLETE, (Window("clock", 0, S),))
    costs = tuple(
        recorded_metric(
            Category.SEARCH,
            "elapsed_time",
            "Coût observé de référence",
            "s",
            observed(value, "s", key, origin=Origin.REAL, coverage=coverage),
            PROCESS,
        )
        for key, value in (("campaign", 100), ("reference", 20), ("optimized", 10))
    )
    calculation = search.compensation(*costs, proof)
    assert calculation.strict_gain_runs.value is None
    assert calculation.strict_gain_runs.reason == "stabilité_métrologique_non_établie"


def test_f05_constant_synthetic_costs_give_same_threshold_when_repetition_changes(
    copy_campaign,
):
    bundle, proof = compensation_case(copy_campaign, 100, 20, 10)
    for initial, optimized in zip(
        proof.stability.reference_costs, proof.stability.optimized_costs, strict=True
    ):
        outcome = search.compensation(bundle[0], initial, optimized, proof)
        assert (outcome.compensation_runs.value, outcome.strict_gain_runs.value) == (
            10,
            11,
        )
        inputs = {
            item.role: item.reference.id
            for item in outcome.savings.trace.inputs
            if item.role in ("initial", "optimisé")
        }
        assert inputs == {"initial": initial.id, "optimisé": optimized.id}


@pytest.mark.parametrize("initial, optimized", [(10, 10), (10, 12)])
def test_f05_keeps_nonpositive_savings_but_has_no_threshold(
    copy_campaign, initial, optimized
):
    bundle, evidence = compensation_case(copy_campaign, 100, initial, optimized)
    outcome = search.compensation(*bundle, evidence)
    assert outcome.savings.value == initial - optimized
    assert (
        outcome.compensation_runs.value is None
        and outcome.strict_gain_runs.reason == "économie_non_positive"
    )


def test_f05_requires_compatible_additive_costs_equivalence_stability_and_retest(
    copy_campaign,
):
    bundle, evidence = compensation_case(copy_campaign, 100, 20, 10)
    assert search.compensation(*bundle).savings.value is None
    other = result(
        Category.SEARCH,
        bundle[2].quantity,
        "Définition scientifique distincte",
        "s",
        SOFTWARE,
        method=bundle[2].trace.method,
        formula=bundle[2].trace.formula,
        value=10,
        inputs=bundle[2].trace.inputs,
        coverage=bundle[2].coverage,
    )
    assert (
        search.compensation(bundle[0], bundle[1], other, evidence).savings.reason
        == "coûts_incompatibles"
    )
    for stability in (
        None,
        replace(evidence.stability, assessment=Reference("note", "generic")),
        replace(evidence.stability, reference_costs=evidence.stability.optimized_costs),
    ):
        assert (
            search.compensation(
                *bundle, replace(evidence, stability=stability)
            ).savings.value
            is None
        )
    study = evidence.study
    wrong = study.retest_runs[0]
    failed = replace(
        wrong,
        execution=RunExecution(
            replace(
                wrong.record,
                equivalence=replace(
                    wrong.record.equivalence, outcome=CheckOutcome.FAILED
                ),
            ),
            None,
        ),
    )
    bad = replace(
        evidence, study=replace(study, retest_runs=(failed, study.retest_runs[1]))
    )
    assert search.compensation(*bundle, bad).savings.reason == "équivalence_non_établie"
    reused = replace(evidence, study=replace(study, retest_runs=study.reference_runs))
    assert (
        search.compensation(*bundle, reused).savings.reason
        == "retest_indépendant_non_établi"
    )
    assert (
        search.compensation(
            *bundle, replace(evidence, research_period=study.search_runs[0].record)
        ).savings.value
        is None
    )
    missing = recorded_metric(
        Category.SEARCH, "elapsed_time", "absent", "s", None, SOFTWARE
    )
    assert (
        search.compensation(missing, *bundle[1:], evidence).savings.reason
        == "coût_absent"
    )
    peak = recorded_metric(
        Category.STORAGE,
        "rss_sampled_maximum",
        "peak",
        "B",
        observed(100, "B"),
        PROCESS,
    )
    assert (
        search.compensation(peak, peak, peak, evidence).savings.reason
        == "coût_non_additif"
    )


def test_f05_incomplete_search_exposes_partial_attempt_cost_but_no_threshold(
    copy_campaign,
):
    bundle, evidence = compensation_case(copy_campaign, 100, 20, 10)
    study = replace(evidence.study, search_runs=evidence.study.search_runs[:-1])
    inventory = search.search_inventory(study)
    partial = search.search_duration(inventory)
    assert partial.value == 0 and partial.coverage.kind == CoverageKind.PARTIAL
    assert any("incomplet" in text for text in partial.limits)
    assert (
        search.compensation(
            *bundle, replace(evidence, study=study)
        ).compensation_runs.reason
        == "couverture_recherche_insuffisante"
    )
    assert (
        search.compensation(partial, *bundle[1:], evidence).compensation_runs.value
        is None
    )
    missing_coverage = result(
        Category.SEARCH,
        bundle[0].quantity,
        bundle[0].definition,
        "s",
        SOFTWARE,
        method=bundle[0].trace.method,
        formula=bundle[0].trace.formula,
        inputs=bundle[0].trace.inputs,
        value=100,
    )
    assert (
        search.compensation(
            missing_coverage, *bundle[1:], evidence
        ).compensation_runs.value
        is None
    )


@pytest.fixture
def environment():
    absent = Observation(DetectionStatus.UNKNOWN, "fixture", reason="non_sondé")
    values = dict.fromkeys((f.name for f in fields(EnvironmentProfile)), absent)
    values.update(
        id="fixture", observed_at=datetime(2026, 12, 3, tzinfo=UTC), mechanisms=()
    )
    return EnvironmentProfile(**values)


@pytest.fixture
def suite(tmp_path):
    tick = 0

    def clock():
        nonlocal tick
        tick += S // 1000
        return tick

    def wait(seconds):
        nonlocal tick
        tick += round(seconds * S)

    return ProtocolSuite(Profile.REDUCED, workspace=tmp_path, clock=clock, wait=wait)


def test_d04_storage_copy_and_elapsed_bridges(suite, environment):
    run = suite.run(suite.configurations(Protocol.STORAGE)["4096"], environment)
    value = storage.logical_volume_from_protocol(run)
    assert (
        value.value == 4096 and value.references[0].phase_id == run.record.phases[1].id
    )
    copied = suite.run(suite.configurations(Protocol.MOVEMENT)["257"], environment)
    logical = transfer.logical_copy_from_protocol(copied)
    assert logical.value == 257 and logical.quantity == "logical_transfer"
    measured = transform.elapsed(copied.record, logical.references[0].phase_id)
    assert (
        measured.value > 0
        and measured.trace.inputs[2].value == copied.record.clock_domain_id
    )


def test_d03_cumulative_readings_include_drain_only_once(suite, environment):
    run = suite.run(suite.configurations(Protocol.ENERGY)["energy"], environment).record
    native = series(
        [2, 5],
        unit="J",
        quantity="energy",
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
        run=run.id,
    )
    stop = StopReport("close", Batch((native.readings[-1],)), True)
    capture = InstrumentCapture(
        native.capability.instrument.id,
        (native.capability,),
        None,
        native.readings,
        (),
        (),
        (),
        True,
        stop,
    )
    report = AcquisitionReport(run.id, Origin.SYNTHETIC, (capture,), True, False)
    bridge = series_from_run(replace(run, acquisition=report), native.capability.id)
    assert bridge.readings == native.readings and len(bridge.readings) == 2
    assert energy.energy_counter(bridge).value == 3
    assert series_from_run(run, native.capability.id) is None


def test_f04_reuses_typed_equivalence_and_preserves_cost_if_conversion_fails(
    suite, environment, monkeypatch
):
    from mae.experiments import conversion as profile

    config = suite.configurations(Protocol.CONVERSION)["8"]
    run = suite.run(config, environment)
    costs = conversion.conversion_costs(run)
    assert costs.equivalent is True and costs.profile == profile.PROFILE
    assert costs.forward[0].value > 0 and costs.reverse[0].value > 0
    assert costs.forward[2].value == costs.reverse[1].value
    assert (
        next(
            item for item in costs.forward if item.quantity == "temporary_memory"
        ).value
        is None
    )
    monkeypatch.setattr(profile, "csv_to_json", lambda *_: b"[]")
    unequal = conversion.conversion_costs(suite.run(config, environment))
    assert unequal.equivalent is False and unequal.reverse[2].value == 2

    def abort(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(profile, "csv_to_json", abort)
    interrupted = conversion.conversion_costs(suite.run(config, environment))
    assert interrupted.equivalent is None and interrupted.run_outcome == "interrupted"
    assert interrupted.forward[2].value > 0 and interrupted.reverse[0].value is None


def test_f04_refuses_implicit_attribution_and_double_counting(suite, environment):
    run = suite.run(suite.configurations(Protocol.CONVERSION)["8"], environment)
    forward, reverse = (
        next(p for p in run.record.phases if p.key == key)
        for key in ("to_csv", "from_csv")
    )
    evidence = observed(2, "J", "whole-run-total", run=run.record.id, scope=COMPONENT)
    energy_cost = energy.estimated_energy(
        replace(
            evidence, estimated=True, method="modèle", hypotheses=("Domaine dédié",)
        ),
        "énergie du composant",
    )
    with pytest.raises(ValueError, match="Attribution"):
        conversion.conversion_costs(
            run,
            resources=(
                conversion.PhaseCost(
                    energy_cost,
                    Reference("phase_attribution", "loose", run.record.id, forward.id),
                ),
            ),
        )

    def measured(key, phase):
        index, item = next(
            (i, item) for i, item in enumerate(run.evidence) if item.kind == key
        )
        ref = Reference(
            "protocol_evidence",
            f"{run.record.id}:evidence:{index}",
            run.record.id,
            phase.id,
        )
        value = RecordedValue(
            item.details["bytes"], "B", phase.scope, ref, run.record.origin
        )
        return recorded_metric(
            Category.MOVEMENT,
            "logical_transfer",
            "octets émis",
            "B",
            value,
            phase.scope,
        ), ref

    direct, forward_ref = measured("csv_output", forward)
    reverse_metric, reverse_ref = measured("json_output", reverse)
    good = conversion.conversion_costs(
        run,
        resources=(
            conversion.PhaseCost(direct, forward_ref),
            conversion.PhaseCost(reverse_metric, reverse_ref),
        ),
    )
    assert any(
        item.quantity == "logical_transfer" and item.value == direct.value
        for item in good.forward
    )
    assert any(
        item.quantity == "logical_transfer" and item.value == reverse_metric.value
        for item in good.reverse
    )

    def derived(metric, method):
        # Une référence descriptive commune n'entre pas dans les feuilles de coût.
        from mae.metrics import TraceInput

        return result(
            Category.MOVEMENT,
            "logical_transfer",
            "octets émis",
            "B",
            metric.scope,
            method=method,
            formula="x",
            inputs=(
                upstream(metric, "coût"),
                TraceInput(
                    "description",
                    "1",
                    "profil commun",
                    reference=Reference("protocol_evidence", "metadata"),
                ),
            ),
            value=metric.trace.exact_value,
        )

    a = conversion.PhaseCost(derived(direct, "first intermediary"), forward_ref)
    b = conversion.PhaseCost(
        derived(derived(direct, "second intermediary"), "third intermediary"),
        reverse_ref,
    )
    with pytest.raises(ValueError, match="plusieurs phases"):
        conversion.conversion_costs(run, resources=(a, b))
    conversion.conversion_costs(
        run,
        resources=(
            a,
            conversion.PhaseCost(derived(reverse_metric, "distinct"), reverse_ref),
        ),
    )
    with pytest.raises(ValueError, match="plusieurs phases"):
        conversion.conversion_costs(
            run,
            resources=(
                conversion.PhaseCost(direct, forward_ref),
                conversion.PhaseCost(direct, reverse_ref),
            ),
        )


def test_f04_allows_non_temporal_direct_phase_event_with_sealed_witness(
    suite, environment
):
    run = suite.run(suite.configurations(Protocol.CONVERSION)["8"], environment)
    phase = next(p for p in run.record.phases if p.key == "to_csv")
    observed_event = Reference(
        "phase_event", "emitted-operations", run.record.id, phase.id
    )
    value = RecordedValue(
        4, "operations", phase.scope, observed_event, run.record.origin
    )
    metric = transform.operations(value, phase.scope, "Émissions observées")
    attribution = Reference("phase_result", phase.id, run.record.id, phase.id)
    with pytest.raises(ValueError, match="non démontrée"):
        conversion.conversion_costs(
            run, resources=(conversion.PhaseCost(metric, attribution),)
        )
    witness = OperationResult(
        phase.id,
        {
            "cost_attributions": (
                {
                    "metric_id": metric.id,
                    "sources": (observed_event.id,),
                    "mode": "direct_event",
                },
            )
        },
    )
    record = replace(run.record, results=(*run.record.results, witness))
    linked = replace(run, execution=RunExecution(record, None))
    costs = conversion.conversion_costs(
        linked, resources=(conversion.PhaseCost(metric, attribution),)
    )
    assert (
        next(
            item for item in costs.forward if item.quantity == "algorithmic_operations"
        ).value
        == 4
    )


def test_f04_checks_temporal_cost_against_accepted_native_readings(suite, environment):
    run = suite.run(suite.configurations(Protocol.CONVERSION)["8"], environment)
    phase = next(p for p in run.record.phases if p.key == "to_csv")
    native = series(
        [2, 5],
        unit="J",
        quantity="energy",
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
        run=run.record.id,
        domain=run.record.clock_domain_id,
        times=[phase.started_ns, phase.ended_ns],
    )
    metric = energy.energy_counter(native)
    capture = InstrumentCapture(
        native.capability.instrument.id,
        (native.capability,),
        None,
        native.readings,
        (),
        (),
        (),
        True,
    )
    report = AcquisitionReport(run.record.id, Origin.SYNTHETIC, (capture,), True, False)
    witness = OperationResult(
        phase.id,
        {
            "cost_attributions": (
                {
                    "metric_id": metric.id,
                    "sources": tuple(sorted(leaf.id for leaf in metric.cost_sources)),
                    "mode": "window",
                },
            )
        },
    )
    ref = Reference("phase_result", phase.id, run.record.id, phase.id)
    cost = conversion.PhaseCost(metric, ref)
    record = replace(run.record, results=(*run.record.results, witness))
    incomplete = replace(run, execution=RunExecution(record, None))
    with pytest.raises(ValueError, match="non démontrée"):
        conversion.conversion_costs(incomplete, resources=(cost,))
    linked = replace(
        run, execution=RunExecution(replace(record, acquisition=report), None)
    )
    vector = conversion.conversion_costs(linked, resources=(cost,)).forward
    assert next(item for item in vector if item.quantity == "energy").value == 3


def test_f05_inventory_keeps_search_separate_and_rejects_duplicate_attempts(
    suite, environment
):
    inventory = search.search_inventory(suite.search(environment))
    assert len(inventory.proposed) == len(inventory.evaluated) == 6
    assert all(len(run_ids) == 1 for _, run_ids in inventory.repetition_runs)
    duration = search.search_duration(inventory)
    assert duration.value > 0 and len(duration.run_ids) == 6
    assert (
        search.search_duration(
            replace(inventory, search_costs=inventory.search_costs * 2)
        ).value
        is None
    )


def test_f05_counts_failed_attempts_and_rejects_overlapping_or_unlinked_campaigns(
    copy_campaign,
):
    bundle, proof = compensation_case(copy_campaign, 100, 20, 10)
    unlinked = replace(
        proof, research_period=replace(proof.research_period, results=())
    )
    assert search.compensation(*bundle, unlinked).compensation_runs.value is None
    study = proof.study
    first, second, *remaining = study.search_runs
    failed = _timed(first, first.record.id, 0, 10 * S)
    failed = replace(
        failed,
        execution=RunExecution(
            replace(failed.record, outcome=RunOutcome.FAILED, reason="fixture"), None
        ),
    )
    later = tuple(_timed(run, run.record.id, 10 * S, 0) for run in (second, *remaining))
    attempts = (failed, *later)
    groups = tuple(
        replace(
            group,
            runs=tuple(
                run
                for run in attempts
                if run.record.attempt.candidate_id == group.candidate_id
            ),
        )
        for group in study.candidates
    )
    measured = replace(study, search_runs=attempts, candidates=groups)
    inventory = search.search_inventory(measured)
    assert failed.record.attempt.candidate_id in inventory.failed
    assert search.search_duration(inventory).value == 10
    rec = _timed(later[0], later[0].record.id, S, 10 * S)
    overlaps = replace(measured, search_runs=(failed, rec, *later[1:]))
    assert search.search_duration(search.search_inventory(overlaps)).value is None


def test_not_applicable_has_an_explicit_reason():
    metric = result(
        Category.TRANSFORMATION,
        "ipc",
        "Instructions par cycle",
        "1",
        SOFTWARE,
        method="ipc",
        formula="instructions / cycles",
        status=Status.NOT_APPLICABLE,
        reason="hors_périmètre",
    )
    assert (
        metric.status == Status.NOT_APPLICABLE
        and metric.value is None
        and metric.reason == "hors_périmètre"
    )
