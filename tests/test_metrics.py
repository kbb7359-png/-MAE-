from dataclasses import fields, replace
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from mae.acquisition import AcquisitionReport, InstrumentCapture
from mae.experiment import CheckOutcome, CheckResult, VersionedRef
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
from mae.metrics.model import recorded_metric, result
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


def test_f03_cpu_can_exceed_elapsed_and_ipc_requires_compatible_events():
    kwargs = dict(unit="ns", kind=DatumKind.COUNTER)
    user = transform.event_count(series([0, 2 * S], quantity="cpu_user_time", **kwargs))
    system = transform.event_count(
        series([0, 3 * S], quantity="cpu_system_time", **kwargs)
    )
    total = transform.cpu_total(user, system)
    assert total.value == 5 and total.coverage.duration_ns == S
    ticks = transform.event_count(
        series([0, 2], unit="cycles", quantity="cycles", kind=DatumKind.COUNTER)
    )
    instructions = transform.event_count(
        series(
            [0, 7], unit="instructions", quantity="instructions", kind=DatumKind.COUNTER
        )
    )
    assert transform.ipc(instructions, ticks).value == Decimal("3.5")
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


def test_f06_wrap_requires_single_bounded_increment_and_compatible_clock():
    source = series(
        [950, 30],
        unit="µJ",
        quantity="energy",
        kind=DatumKind.COUNTER,
        scope=COMPONENT,
        native_range=(0, 999),
    )
    proof_ref = Reference(
        "instrument_documentation", "proof", "run", capability_id=source.capability.id
    )
    proof = CounterContinuity(proof_ref, 1000, 99)
    corrected = energy.energy_counter(source, continuity=proof)
    assert corrected.value == Decimal(
        "0.00008"
    ) and corrected.trace.exact_value == Fraction(1, 12500)
    assert proof_ref in corrected.references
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
    assert unavailable.value is None and unavailable.provenance == "real"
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


def costs(
    search_value,
    initial,
    optimized,
    *,
    quantity="elapsed_time",
    unit="s",
    origin=Origin.SYNTHETIC,
):
    return tuple(
        recorded_metric(
            Category.SEARCH,
            quantity,
            quantity,
            unit,
            observed(
                value,
                unit,
                key,
                run=key,
                origin=origin,
                coverage=Coverage(CoverageKind.COMPLETE, (Window(key, 0, S),)),
            ),
            PROCESS,
        )
        if value is not None
        else recorded_metric(Category.SEARCH, quantity, quantity, unit, None, PROCESS)
        for key, value in (
            ("research", search_value),
            ("initial", initial),
            ("retest", optimized),
        )
    )


def eligible():
    version = VersionedRef("typed", "1")
    passed = CheckResult(version, CheckOutcome.PASSED)
    return search.ComparisonEvidence(
        passed,
        passed,
        Reference("run", "initial"),
        Reference("run", "retest"),
        Reference("comparison", "reference-conditions"),
        Reference("stability", "repeats"),
    )


@pytest.mark.parametrize(
    "cost, economy, compensated, strict",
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
    cost, economy, compensated, strict
):
    with localcontext() as context:
        context.prec = 7
        outcome = search.compensation(*costs(cost, 2 * economy, economy), eligible())
    assert outcome.savings.value == economy
    assert (
        outcome.compensation_runs.value == compensated
        and outcome.strict_gain_runs.value == strict
    )
    assert outcome.savings.id in {
        ref.id for ref in outcome.compensation_runs.references
    }


@pytest.mark.parametrize("initial, optimized", [(10, 10), (10, 12)])
def test_f05_keeps_nonpositive_savings_but_has_no_threshold(initial, optimized):
    outcome = search.compensation(*costs(100, initial, optimized), eligible())
    assert outcome.savings.value == initial - optimized
    assert (
        outcome.compensation_runs.value is None
        and outcome.strict_gain_runs.reason == "économie_non_positive"
    )


def test_f05_requires_compatible_additive_costs_equivalence_stability_and_retest():
    bundle = costs(100, 20, 10)
    assert (
        search.compensation(*bundle).compensation_runs.reason
        == "équivalence_non_établie"
    )
    failed = replace(
        eligible(),
        optimized_equivalence=CheckResult(
            VersionedRef("typed", "1"), CheckOutcome.FAILED
        ),
    )
    assert search.compensation(*bundle, failed).savings.value is None
    assert (
        search.compensation(*bundle, replace(eligible(), stability=None)).savings.value
        is None
    )
    assert (
        search.compensation(
            *bundle,
            replace(eligible(), independent_retest_run=Reference("run", "initial")),
        ).savings.value
        is None
    )
    assert (
        search.compensation(*costs(None, 20, 10), eligible()).savings.reason
        == "coût_absent"
    )
    assert (
        search.compensation(
            *costs(100, 20, 10, quantity="rss_sampled_maximum", unit="B"), eligible()
        ).savings.reason
        == "coût_non_additif"
    )
    assert (
        search.compensation(
            bundle[0], bundle[1], replace(bundle[2], scope=COMPONENT), eligible()
        ).savings.reason
        == "coûts_incompatibles"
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
    evidence = observed(2, "J", "same-total", run=run.record.id, scope=COMPONENT)
    cost = energy.estimated_energy(
        replace(
            evidence,
            estimated=True,
            method="partition explicitée",
            hypotheses=("Domaine dédié",),
        ),
        "énergie du composant",
    )
    a = conversion.PhaseCost(
        cost, Reference("phase_attribution", "a", run.record.id, forward.id)
    )
    b = conversion.PhaseCost(
        cost, Reference("phase_attribution", "b", run.record.id, reverse.id)
    )
    assert (
        next(
            item
            for item in conversion.conversion_costs(run, resources=(a,)).forward
            if item.quantity == "energy"
        ).status
        == Status.ESTIMATED
    )
    with pytest.raises(ValueError, match="plusieurs phases"):
        conversion.conversion_costs(run, resources=(a, b))
    with pytest.raises(ValueError, match="Attribution"):
        conversion.conversion_costs(
            run,
            resources=(
                replace(a, attribution=Reference("run", run.record.id, run.record.id)),
            ),
        )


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
