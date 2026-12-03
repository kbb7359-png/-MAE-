from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from mae.experiment import (
    Attempt,
    CheckOutcome,
    ExperimentConfig,
    ExperimentEngine,
    InstrumentBinding,
    InstrumentPlan,
    OfficialAuthorization,
    Operation,
    Order,
    PhasePlan,
    PhaseState,
    RepetitionPlan,
    ResourceLimit,
    ResourceMode,
    RunLimits,
    RunOutcome,
    RunRole,
    VersionedRef,
    schedule_attempts,
)
from mae.instruments import base, portable
from mae.instruments.base import Instrument
from mae.instruments.contracts import (
    Batch,
    DatumKind,
    Incident,
    InstrumentCapability,
    InstrumentError,
    InstrumentIdentity,
    InstrumentState,
    Origin,
    ProbeReport,
    Reading,
    Scope,
    ScopeKind,
)
from mae.models import (
    DetectionStatus,
    EnvironmentProfile,
    Observation,
    PermissionStatus,
)

OP = VersionedRef("bounded", "1")
EQUAL = VersionedRef("typed_equal", "1")
STOP = VersionedRef("should_stop", "2")
ACCEPT = VersionedRef("accept_result", "1")
SOURCE = VersionedRef("fixture-clock", "1")
SCOPE = Scope(ScopeKind.SOFTWARE, "fixture")


class Clock:
    def __init__(self):
        self.tick = 0

    def __call__(self):
        self.tick += 1
        return self.tick


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(base, "monotonic_ns", clock)
    return clock


@pytest.fixture
def profile():
    unknown = Observation(DetectionStatus.UNKNOWN, "fixture", reason="not_measured")
    fields = dict.fromkeys(
        (
            "os_name",
            "os_version",
            "system_architecture",
            "process_bits",
            "python_platform",
            "python_implementation",
            "python_version",
            "mae_version",
            "processor",
            "usable_logical_cpus",
            "memory",
            "execution_context",
        ),
        unknown,
    )
    return EnvironmentProfile(
        id="profile",
        observed_at=datetime(2026, 12, 3, tzinfo=UTC),
        mechanisms=(),
        **fields,
    )


@pytest.fixture
def config():
    return ExperimentConfig(
        experiment=VersionedRef("arithmetic-fixture", "0.1"),
        protocol=VersionedRef("fixture-only", "1"),
        objective="Vérifier une opération déterministe bornée",
        operations=(OP,),
        inputs={"value": 4},
        parameters={"offset": 3},
        expected=7,
        equivalence=EQUAL,
        phases=(PhasePlan("work", "transformation", SCOPE, OP),),
        result_phase="work",
        repetition=RepetitionPlan(pilots=1),
        limits=RunLimits(duration_ns=1000, max_operations=1, max_samples=0),
    )


def fail(context):
    raise RuntimeError("operation failed")


def validate(config):
    if (
        type(config.inputs.get("value")) is not int
        or type(config.parameters.get("offset")) is not int
    ):
        raise ValueError("Deux entiers requis")


def execute(context):
    return context.config.inputs["value"] + context.config.parameters["offset"]


def engine(clock, operation=execute, **kwargs):
    return ExperimentEngine(
        {OP: Operation(validate, operation)},
        {
            EQUAL: lambda observed, expected: (
                type(observed) is type(expected) and observed == expected
            )
        },
        clock=clock,
        **kwargs,
    )


def run(engine, config, profile, **kwargs):
    return engine.run(config, profile, Attempt(config.id, RunRole.PILOT, 0), **kwargs)


def test_config_identity_covers_significant_changes_and_seals_nested_values(config):
    data = {"second": [1, {"value": 2.0}], "first": False}
    frozen = replace(config, inputs=data)
    reordered = replace(config, inputs=dict(reversed(tuple(data.items()))))
    data["second"][1]["value"] = 2
    assert frozen.id == reordered.id
    assert frozen.id != replace(config, inputs=data).id
    assert frozen.inputs["second"][1]["value"] == 2.0
    with pytest.raises(TypeError):
        frozen.inputs["second"][1]["value"] = 3
    with pytest.raises(FrozenInstanceError):
        frozen.objective = "changed"
    changes = (
        {"experiment": VersionedRef(config.experiment.name, "0.2")},
        {"protocol": VersionedRef(config.protocol.name, "2")},
        {"equivalence": VersionedRef(EQUAL.name, "2")},
        {"expected": 7.0},
        {"origin": Origin.REAL},
        {"stop_criteria": (STOP,)},
        {"acceptance_criteria": (ACCEPT,)},
    )
    assert (
        len({replace(config, **change).id for change in changes} | {config.id})
        == len(changes) + 1
    )


@pytest.mark.parametrize(
    "change",
    [
        {"phases": ()},
        {"result_phase": "missing"},
        {"operations": ()},
        {"expected": float("nan")},
        {"inputs": {1: "invalid"}},
        {"objective": " "},
        {"origin": "synthetic"},
        {"stop_criteria": (STOP, STOP)},
        {"phases": (PhasePlan("child", "subphase", SCOPE, parent="missing"),)},
    ],
)
def test_invalid_config_is_refused(config, change):
    with pytest.raises(ValueError):
        replace(config, **change)


def test_preflight_refuses_invalid_arguments_references_and_operations(
    config, clock, profile
):
    operation = Mock()
    test_engine = engine(clock, operation)
    with pytest.raises(ValueError, match="entiers"):
        run(test_engine, replace(config, inputs={"value": True}), profile)
    other = VersionedRef(OP.name, "unknown")
    with pytest.raises(ValueError, match="non autorisée"):
        run(
            test_engine,
            replace(
                config,
                operations=(other,),
                phases=(replace(config.phases[0], operation=other),),
            ),
            profile,
        )
    with pytest.raises(ValueError, match="équivalence"):
        run(
            test_engine,
            replace(config, equivalence=VersionedRef(EQUAL.name, "unknown")),
            profile,
        )
    with pytest.raises(ValueError, match="Critère"):
        run(test_engine, replace(config, stop_criteria=(STOP,)), profile)
    with pytest.raises(ValueError, match="étrangère"):
        test_engine.run(config, profile, Attempt("other", RunRole.PILOT, 0))
    with pytest.raises(ValueError, match="répétition"):
        test_engine.run(config, profile, Attempt(config.id, RunRole.PILOT, 1))
    operation.assert_not_called()
    assert clock.tick == 0


@pytest.mark.parametrize("expected, equivalent", [(7, True), (7.0, False), (8, False)])
def test_run_equivalence_acceptance_and_references_are_independent(
    config, clock, profile, expected, equivalent
):
    config = replace(config, acceptance_criteria=(ACCEPT,), expected=expected)
    test_engine = engine(clock, acceptance_rules={ACCEPT: lambda progress: False})
    run_record = run(test_engine, config, profile).record
    (phase,) = run_record.phases
    assert run_record.outcome == RunOutcome.COMPLETED
    assert run_record.observed_at.tzinfo == UTC
    assert run_record.config_id == config.id
    assert run_record.environment_id == profile.id
    assert run_record.origin == Origin.SYNTHETIC
    assert (
        run_record.started_ns
        <= phase.started_ns
        <= phase.ended_ns
        <= run_record.ended_ns
    )
    assert phase.run_id == run_record.id and phase.attribution is None
    assert run_record.results[0].phase_id == phase.id
    assert run_record.results[0].value == 7
    assert run_record.equivalence.outcome == (
        CheckOutcome.PASSED if equivalent else CheckOutcome.FAILED
    )
    assert run_record.equivalence.rule == EQUAL
    assert run_record.acceptance[0].outcome == CheckOutcome.FAILED
    another = run(test_engine, config, profile).record
    assert run_record.id != another.id and phase.id != another.phases[0].id
    with pytest.raises(ValueError, match="Références"):
        replace(run_record, phases=(replace(phase, run_id=another.id),))
    with pytest.raises(ValueError, match="Borne"):
        replace(run_record, phases=(replace(phase, ended_ns=run_record.ended_ns + 1),))


def subphases(config, overlap=False):
    group = "parallel" if overlap else None
    return replace(
        config,
        phases=(
            config.phases[0],
            PhasePlan("a", "conversion", SCOPE, parent="work", overlap_group=group),
            PhasePlan("nested", "storage", SCOPE, parent="a"),
            PhasePlan("b", "search", SCOPE, parent="work", overlap_group=group),
        ),
    )


@pytest.mark.parametrize("overlap", [False, True])
def test_phase_markers_distinguish_sequential_and_overlapping(
    config, clock, profile, overlap
):
    def perform(context):
        context.begin_phase("a")
        context.begin_phase("nested")
        if overlap:
            context.begin_phase("b")
        context.end_phase("nested")
        context.end_phase("a")
        if not overlap:
            context.begin_phase("b")
        context.end_phase("b")
        return execute(context)

    record = run(engine(clock, perform), subphases(config, overlap), profile).record
    root, a, nested, b = record.phases
    assert record.outcome == RunOutcome.COMPLETED
    assert nested.parent_id == a.id and a.parent_id == b.parent_id == root.id
    assert (
        root.started_ns
        <= a.started_ns
        <= nested.started_ns
        <= nested.ended_ns
        <= a.ended_ns
    )
    assert (b.started_ns < nested.ended_ns) == overlap
    assert all(
        phase.state == PhaseState.COMPLETE and phase.attribution is None
        for phase in record.phases
    )


def test_illegal_overlap_and_incomplete_phases_keep_only_observed_bounds(
    config, clock, profile
):
    def perform(context):
        context.begin_phase("a")
        context.begin_phase("b")

    record = run(engine(clock, perform), subphases(config), profile).record
    root, a, nested, b = record.phases
    assert record.outcome == RunOutcome.FAILED
    assert [phase.started_ns is not None for phase in (root, a, nested, b)] == [
        True,
        True,
        False,
        False,
    ]
    assert all(phase.ended_ns is None and phase.reason for phase in record.phases)


def test_clock_regression_does_not_manufacture_bounds(config, clock, profile):
    def regress(context):
        clock.tick -= 500
        return execute(context)

    record = run(engine(clock, regress), config, profile).record
    assert record.outcome == RunOutcome.FAILED and record.reason == "invalid_clock"
    assert record.started_ns is not None and record.ended_ns is None
    assert record.phases[0].ended_ns is None and record.phases[0].reason


def test_alternation_randomization_and_failed_candidates_are_retained(
    config, clock, profile
):
    plan = RepetitionPlan(warmups=3, pilots=10, comparative=2)
    a = replace(config, repetition=plan)
    b = replace(a, inputs={"value": -1})
    ordered = list(schedule_attempts({"B": b, "A": a}))
    assert [attempt.candidate_id for attempt in ordered[:6]] == [
        "A",
        "B",
        "B",
        "A",
        "A",
        "B",
    ]
    assert len(ordered) == (3 + 10 + 2) * 2
    seeded = replace(plan, order=Order.RANDOMIZED, seed=97)
    a = replace(a, repetition=seeded)
    b = replace(b, repetition=seeded)
    randomized = list(schedule_attempts({"A": a, "B": b}))
    assert randomized == list(schedule_attempts({"B": b, "A": a}))
    assert [item.candidate_id for item in randomized] != [
        item.candidate_id for item in ordered
    ]

    def perform(context):
        if context.attempt.candidate_id == "B":
            return fail(context)
        return execute(context)

    records = [
        execution.record
        for execution in engine(clock, perform).run_series({"A": a, "B": b}, profile)
    ]
    assert [record.attempt for record in records] == randomized
    assert len({record.id for record in records}) == len(randomized)
    assert all(
        record.outcome
        == (
            RunOutcome.COMPLETED
            if record.attempt.candidate_id == "A"
            else RunOutcome.FAILED
        )
        for record in records
    )
    assert all(
        record.phases[0].candidate_id == record.attempt.candidate_id
        for record in records
    )


def test_official_requires_explicit_configuration_authorization(config, clock, profile):
    config = replace(config, repetition=RepetitionPlan(pilots=1, official=1))
    attempt = Attempt(config.id, RunRole.OFFICIAL, 0)
    test_engine = engine(clock)
    with pytest.raises(PermissionError):
        test_engine.run(
            config,
            profile,
            attempt,
            authorization=OfficialAuthorization("other", "approved"),
        )
    with pytest.raises(PermissionError):
        next(test_engine.run_series({"A": config}, profile))
    assert clock.tick == 0
    authorization = OfficialAuthorization(
        config.id, "Autorisation de la simulation de test"
    )
    record = test_engine.run(
        config, profile, attempt, authorization=authorization
    ).record
    assert (
        record.outcome == RunOutcome.COMPLETED
        and record.official_authorization == authorization
    )
    assert record.origin == Origin.SYNTHETIC


def test_limits_reject_excess_schedule_and_detect_cooperative_overruns(
    config, clock, profile
):
    with pytest.raises(ValueError, match="limites"):
        replace(
            config, phases=(config.phases[0], replace(config.phases[0], key="second"))
        )
    config = replace(
        config,
        limits=replace(
            config.limits,
            resources=(
                ResourceLimit("items", "items", 3, ResourceMode.COOPERATIVE),
                ResourceLimit("memory", "B", 50),
            ),
        ),
    )

    def consume(context):
        context.consume("items", 2)
        context.consume("items", 1)
        context.consume("items", 1)

    record = run(engine(clock, consume), config, profile).record
    assert (
        record.outcome == RunOutcome.FAILED and record.reason == "resource_limit:items"
    )
    assert record.resource_usage == (("items", 3),)

    def late(context):
        clock.tick += config.limits.duration_ns
        return execute(context)

    record = run(engine(clock, late), config, profile).record
    assert record.outcome == RunOutcome.FAILED and record.reason == "duration_limit"
    assert record.phases[0].state == PhaseState.COMPLETE
    assert (
        record.results[0].value == 7
        and record.equivalence.outcome == CheckOutcome.NOT_RUN
    )


def test_stop_rule_cancellation_and_keyboard_interrupt(config, clock, profile):
    operation = Mock(side_effect=KeyboardInterrupt)
    record = run(engine(clock, operation), config, profile).record
    assert record.outcome == RunOutcome.INTERRUPTED
    assert record.phases[0].started_ns is not None and record.phases[0].ended_ns is None
    operation.reset_mock()
    config = replace(config, stop_criteria=(STOP,))
    test_engine = engine(clock, operation, stop_rules={STOP: lambda progress: True})
    record = run(test_engine, config, profile).record
    assert (
        record.outcome == RunOutcome.INTERRUPTED
        and record.reason == "stop_rule:should_stop@2"
    )
    assert record.phases[0].started_ns is None
    operation.assert_not_called()
    record = run(test_engine, config, profile, cancelled=lambda: True).record
    assert record.outcome == RunOutcome.INTERRUPTED and record.reason == "cancelled"
    assert record.started_ns is None and record.ended_ns is None and record.phases == ()


class FixtureInstrument(Instrument):
    def __init__(
        self,
        clock,
        *,
        start_error=False,
        release_failures=0,
        sample_incident=None,
        origin=Origin.SYNTHETIC,
    ):
        super().__init__(InstrumentIdentity("instrument", "test-1", origin))
        self.clock = clock
        self.start_error = start_error
        self.release_failures = release_failures
        self.sample_incident = sample_incident
        self.events = []
        self.sequence = 0
        self.ids = ("a", "b")

    def _probe(self, context):
        self.events.append("probe")
        return ProbeReport(
            tuple(
                InstrumentCapability(
                    key,
                    self.identity,
                    context.id,
                    f"quantity-{key}",
                    "fixture",
                    "units",
                    DatumKind.COUNTER,
                    SCOPE,
                    DetectionStatus.VERIFIED,
                    PermissionStatus.ALLOWED,
                    "fixture_available",
                )
                for key in self.ids
            )
        )

    def _configure(self, requested, deadline_ns):
        self.events.append("configure")
        return replace(requested, settings=(("effective", 9),))

    def _start(self, run_id, deadline_ns):
        self.events.append("start")
        if self.start_error:
            raise InstrumentError("start_failed", batch=self._readings())

    def _readings(self):
        now = self.clock()
        batch = Batch(
            tuple(
                Reading(
                    key,
                    f"segment-{key}",
                    self.sequence,
                    now,
                    now,
                    2**60 + self.sequence,
                    self.identity.origin,
                    "fixture-clock-domain",
                )
                for key in self.ids
            )
        )
        self.sequence += 1
        return batch

    def _sample(self, deadline_ns):
        self.events.append("sample")
        batch = self._readings()
        if self.sample_incident is not None:
            batch = replace(batch, incidents=(self.sample_incident,))
            self.sample_incident = None
        return batch

    def _stop(self, reason, deadline_ns):
        self.events.append("stop")
        return self._readings()

    def _release(self, deadline_ns):
        self.events.append("release")
        self.release_failures -= 1
        return self.release_failures < 0


def with_instrument(config, *, required=True, origin=Origin.SYNTHETIC):
    return replace(
        config,
        origin=origin,
        instruments=(
            InstrumentPlan(
                SOURCE,
                ("quantity-a", "quantity-b"),
                ScopeKind.SOFTWARE,
                500,
                "fixture",
                required,
            ),
        ),
        phases=(replace(config.phases[0], sample_before=True, sample_after=True),),
        limits=replace(config.limits, max_samples=2),
    )


def test_acquisition_wraps_operations_and_keeps_native_evidence(config, clock, profile):
    config = with_instrument(config)
    instrument = FixtureInstrument(clock)

    def perform(context):
        instrument.events.append("operation")
        return execute(context)

    test_engine = engine(
        clock,
        perform,
        instruments={SOURCE: InstrumentBinding(Origin.SYNTHETIC, lambda: instrument)},
    )
    execution = run(test_engine, config, profile)
    record = execution.record
    assert record.outcome == RunOutcome.COMPLETED
    assert instrument.events == [
        "probe",
        "configure",
        "start",
        "sample",
        "operation",
        "sample",
        "stop",
        "release",
    ]
    (selected,) = record.instruments
    (capture,) = record.acquisition.captures
    assert selected.capture is capture and capture.session.run_id == record.id
    assert selected.plan.selection_reason == "fixture"
    assert selected.requested_configuration.settings == ()
    assert capture.effective_configuration.settings == (("effective", 9),)
    assert tuple(reading.sequence for reading in capture.readings) == (0, 0, 1, 1, 2, 2)
    assert tuple(reading.value for reading in capture.readings) == tuple(
        2**60 + reading.sequence for reading in capture.readings
    )
    assert {reading.segment_id for reading in capture.readings} == {
        "segment-a",
        "segment-b",
    }
    assert all(
        reading.clock_domain_id == "fixture-clock-domain"
        for reading in capture.readings
    )
    assert capture.stop_report.batch.readings == capture.readings[-2:]
    assert (
        instrument.state == InstrumentState.CLOSED
        and execution.retry_cleanup() is record
    )


def test_failure_before_start_preserves_effective_configuration_and_partial_batch(
    config, clock, profile
):
    config = with_instrument(config)
    instrument = FixtureInstrument(clock, start_error=True)
    operation = Mock()
    test_engine = engine(
        clock,
        operation,
        instruments={SOURCE: InstrumentBinding(Origin.SYNTHETIC, lambda: instrument)},
    )
    record = run(test_engine, config, profile).record
    assert (
        record.outcome == RunOutcome.FAILED
        and record.reason == "required_acquisition_failed"
    )
    assert record.started_ns is None and record.ended_ns is None and record.phases == ()
    (capture,) = record.acquisition.captures
    assert len(capture.readings) == 2 and capture.session is None
    assert capture.effective_configuration.settings == (("effective", 9),)
    assert capture.stop_report is None and capture.release_confirmed is True
    operation.assert_not_called()


def test_operation_failure_drains_and_retries_only_release(config, clock, profile):
    config = with_instrument(config)
    instrument = FixtureInstrument(clock, release_failures=2)
    test_engine = engine(
        clock,
        fail,
        instruments={SOURCE: InstrumentBinding(Origin.SYNTHETIC, lambda: instrument)},
    )
    execution = run(test_engine, config, profile)
    original = execution.record
    (capture,) = original.acquisition.captures
    assert original.outcome == RunOutcome.FAILED and original.cleanup_pending
    assert (
        original.phases[0].started_ns is not None
        and original.phases[0].ended_ns is None
    )
    assert original.reason == "RuntimeError" and any(
        issue.code == "cleanup_unconfirmed" for issue in original.incidents
    )
    assert len(capture.readings) == 4 and capture.stop_report.release_confirmed is False
    assert execution.retry_cleanup().cleanup_pending
    recovered = execution.retry_cleanup()
    (after,) = recovered.acquisition.captures
    assert recovered.id == original.id and recovered.outcome == original.outcome
    assert (
        recovered.ended_ns == original.ended_ns and recovered.phases == original.phases
    )
    assert after.release_confirmed and not recovered.cleanup_pending
    assert (
        after.stop_report is capture.stop_report and after.readings == capture.readings
    )
    assert (
        instrument.events.count("stop") == 1 and instrument.events.count("release") == 3
    )
    assert execution.retry_cleanup() is recovered


@pytest.mark.parametrize(
    "scope, excluded, required", [(("a",), {"a"}, True), ((), {"a", "b"}, False)]
)
def test_incident_preserves_scoped_closure_and_diagnostics(
    config, clock, profile, scope, excluded, required
):
    config = with_instrument(config, required=required)
    instrument = FixtureInstrument(
        clock, sample_incident=Incident("sample", "partial", scope)
    )
    test_engine = engine(
        clock,
        instruments={SOURCE: InstrumentBinding(Origin.SYNTHETIC, lambda: instrument)},
    )
    record = run(test_engine, config, profile).record
    (capture,) = record.acquisition.captures
    assert record.outcome == RunOutcome.COMPLETED
    assert {reading.capability_id for reading in capture.excluded_readings} == excluded
    assert {
        reading.capability_id for reading in capture.readings if reading.sequence > 0
    } == {"a", "b"} - excluded
    assert instrument.events.count("stop") == 1


def test_origin_mismatch_is_refused_without_probing(config, clock, profile):
    config = with_instrument(config)
    instrument = FixtureInstrument(clock, origin=Origin.REAL)
    factory = Mock(return_value=instrument)
    with pytest.raises(ValueError, match="provenance"):
        run(
            engine(
                clock, instruments={SOURCE: InstrumentBinding(Origin.REAL, factory)}
            ),
            config,
            profile,
        )
    factory.assert_not_called()
    record = run(
        engine(
            clock, instruments={SOURCE: InstrumentBinding(Origin.SYNTHETIC, factory)}
        ),
        config,
        profile,
    ).record
    assert (
        record.outcome == RunOutcome.FAILED
        and record.reason == "incompatible_instrument_instance"
    )
    assert (
        record.origin == Origin.SYNTHETIC
        and record.acquisition is None
        and not instrument.events
    )


def test_repetitions_resolve_new_portable_instrument_ids(
    monkeypatch, config, clock, profile
):
    monkeypatch.setattr(portable, "monotonic_ns", clock)
    monkeypatch.setattr(portable.time, "perf_counter_ns", lambda: 25)
    plan = InstrumentPlan(
        SOURCE,
        ("elapsed_time_counter",),
        ScopeKind.SOFTWARE,
        500,
        "portability fixture",
    )
    config = replace(
        with_instrument(config, origin=Origin.REAL),
        instruments=(plan,),
        repetition=RepetitionPlan(pilots=2),
    )
    test_engine = engine(
        clock,
        instruments={
            SOURCE: InstrumentBinding(Origin.REAL, portable.performance_clock)
        },
    )
    records = [
        execution.record
        for execution in test_engine.run_series({"fixture": config}, profile)
    ]
    assert len({record.instruments[0].identity.id for record in records}) == 2
    assert all(
        record.outcome == RunOutcome.COMPLETED and record.origin == Origin.REAL
        for record in records
    )
    assert all(record.acquisition.origin == Origin.REAL for record in records)


def test_series_refuses_mixed_origins(config, clock, profile):
    operation = Mock()
    test_engine = engine(clock, operation)
    with pytest.raises(ValueError, match="provenance"):
        next(
            test_engine.run_series(
                {"A": config, "B": replace(config, origin=Origin.REAL)}, profile
            )
        )
    operation.assert_not_called()


def test_sample_interruption_retries_release_without_running_operation(
    config, clock, profile
):
    config = with_instrument(config)
    instrument = FixtureInstrument(
        clock, sample_incident=Incident("sample", "interrupted"), release_failures=1
    )
    operation = Mock()
    test_engine = engine(
        clock,
        operation,
        instruments={SOURCE: InstrumentBinding(Origin.SYNTHETIC, lambda: instrument)},
    )
    execution = run(test_engine, config, profile)
    first = execution.record
    assert first.outcome == RunOutcome.INTERRUPTED and first.cleanup_pending
    assert first.phases[0].started_ns is None and first.phases[0].ended_ns is None
    assert first.acquisition.interrupted
    operation.assert_not_called()
    recovered = execution.retry_cleanup()
    assert (
        recovered.acquisition.captures[0].stop_report
        is first.acquisition.captures[0].stop_report
    )
    assert (
        recovered.acquisition.captures[0].readings
        == first.acquisition.captures[0].readings
    )
    assert not recovered.cleanup_pending
    assert (
        instrument.events.count("stop") == 1 and instrument.events.count("release") == 2
    )


def test_unclosed_subphase_keeps_observed_parent_end(config, clock, profile):
    def perform(context):
        context.begin_phase("a")
        return execute(context)

    record = run(engine(clock, perform), subphases(config), profile).record
    assert record.outcome == RunOutcome.FAILED and record.reason == "unclosed_subphase"
    root, a, nested, b = record.phases
    assert root.ended_ns is not None and a.started_ns < root.ended_ns
    assert all(phase.ended_ns is None and phase.reason for phase in (a, nested, b))


def test_equivalence_error_preserves_execution_result(config, clock, profile):
    test_engine = ExperimentEngine(
        {OP: Operation(validate, execute)},
        {EQUAL: Mock(side_effect=TypeError)},
        clock=clock,
    )
    record = run(test_engine, config, profile).record
    assert record.outcome == RunOutcome.COMPLETED and record.results[0].value == 7
    assert record.equivalence.outcome == CheckOutcome.ERROR
    assert record.equivalence.reason == "TypeError"


def test_sample_count_is_validated_before_preparation(config):
    config = with_instrument(config)
    with pytest.raises(ValueError, match="limites"):
        replace(config, limits=replace(config.limits, max_samples=1))
