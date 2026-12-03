from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from mae.acquisition import Acquisition, AcquisitionTarget
from mae.environment import detect_environment
from mae.instruments import portable
from mae.instruments.contracts import (
    Batch,
    Configuration,
    Incident,
    InstrumentError,
    Origin,
    Reading,
    Scope,
    ScopeKind,
)
from mae.instruments.registry import InstrumentRegistry, SelectionRequest
from mae.models import (
    DetectionStatus,
    EnvironmentProfile,
    Observation,
    PermissionStatus,
)

TIMEOUT_NS = 10_000_000_000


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
        id="fixture",
        observed_at=datetime(2026, 12, 3, tzinfo=UTC),
        mechanisms=(),
        **fields,
    )


def synthetic(read):
    return portable._PythonClock(
        "fixture",
        read,
        "fixture_counter",
        "Synthetic integer counter",
        ScopeKind.PROCESS,
        origin=Origin.SYNTHETIC,
    )


def target(clock, profile):
    (capability,) = clock.probe(profile).capabilities
    return AcquisitionTarget(
        clock, Configuration((capability.id,), capability.scope, TIMEOUT_NS)
    )


def reading(target, *, sequence=0, value=10, segment_id="fixture-segment"):
    return Reading(
        target.configuration.capability_ids[0],
        segment_id,
        sequence,
        100,
        101,
        value,
        Origin.SYNTHETIC,
        clock_domain_id="fixture-clock",
    )


def multicapacity_target(profile, count):
    clock = synthetic(lambda: 0)
    original_probe = clock._probe

    def probe(context):
        report = original_probe(context)
        (original,) = report.capabilities
        return replace(
            report,
            capabilities=tuple(
                replace(original, id=f"{original.id}:{index}") for index in range(count)
            ),
        )

    clock._probe = probe
    capabilities = clock.probe(profile).capabilities
    config = Configuration(
        tuple(capability.id for capability in capabilities),
        capabilities[0].scope,
        TIMEOUT_NS,
    )
    item = AcquisitionTarget(clock, config)
    return item, tuple(
        replace(reading(item), capability_id=capability.id)
        for capability in capabilities
    )


def test_real_python_sources_are_readable_without_experimental_load():
    profile = detect_environment()
    perf = target(portable.performance_clock(), profile)
    cpu = target(portable.current_process_cpu_clock(), profile)
    registry = InstrumentRegistry()
    for item in (perf, cpu):
        registry.register(item.instrument)
    global_energy = registry.select(
        SelectionRequest("energy", Scope(ScopeKind.WHOLE_MACHINE, "host"), profile.id)
    )
    assert len(global_energy) == 2 and not any(
        decision.selected for decision in global_energy
    )
    run = Acquisition("smoke", (perf, cpu))
    run.start()
    observed = run.sample()
    assert observed.run_id == "smoke"
    assert observed.origin == Origin.REAL
    first, second = observed.captures
    assert (first.capabilities[0].quantity, second.capabilities[0].quantity) == (
        "elapsed_time_counter",
        "process_cpu_time_counter",
    )
    assert second.capabilities[0].scope.kind == ScopeKind.PROCESS
    assert "Pas d'horodatage OS de création" in second.capabilities[0].limits[-1]
    for capture in observed.captures:
        (capability,) = capture.capabilities
        assert capability.permission == PermissionStatus.ALLOWED
        assert capability.native_unit == "ns"
        (sample,) = capture.readings
        assert type(sample.value) is int
        assert sample.capability_id == capability.id
        assert sample.origin == Origin.REAL and sample.t0_ns <= sample.t1_ns
        assert sample.sequence == 0 and sample.clock_domain_id
    assert first.readings[0].clock_domain_id == second.readings[0].clock_domain_id
    closed = run.close()
    assert closed.closed
    assert all(c.release_confirmed is True for c in closed.captures)
    assert [c.readings for c in closed.captures] == [first.readings, second.readings]


@pytest.mark.parametrize(
    ("source", "expected_status", "permission", "reason"),
    [
        (None, DetectionStatus.UNAVAILABLE, PermissionStatus.UNKNOWN, "source_missing"),
        (
            PermissionError,
            DetectionStatus.UNAVAILABLE,
            PermissionStatus.DENIED,
            "permission_denied",
        ),
        (
            FileNotFoundError,
            DetectionStatus.UNAVAILABLE,
            PermissionStatus.UNKNOWN,
            "source_unavailable",
        ),
        (
            True,
            DetectionStatus.ERROR,
            PermissionStatus.UNKNOWN,
            "invalid_native_reading",
        ),
    ],
)
def test_probe_requires_a_valid_read(
    profile, source, expected_status, permission, reason
):
    read = (
        None
        if source is None
        else Mock(
            side_effect=source if isinstance(source, type) else None,
            return_value=source,
        )
    )
    clock = synthetic(read)
    report = clock.probe(profile)
    (cap,) = report.capabilities
    assert (cap.availability, cap.permission, cap.unavailable_reason) == (
        expected_status,
        permission,
        reason,
    )
    assert report.incidents == (Incident("probe", reason),)


def test_native_integer_sequence_and_time_brackets(monkeypatch, profile):
    timestamps = iter((1, 2, 10, 11, 12, 14))
    monkeypatch.setattr(portable, "monotonic_ns", lambda: next(timestamps))
    native = 2**53 + 1
    clock = synthetic(Mock(side_effect=[native - 1, native, native + 1]))
    item = target(clock, profile)
    with pytest.raises(ValueError, match="Provenance"):
        Acquisition("real", (item,))
    run = Acquisition("synthetic", (item,), origin=Origin.SYNTHETIC)
    run.start()
    run.sample()
    (capture,) = run.sample().captures
    first, second = capture.readings
    assert [(r.t0_ns, r.t1_ns, r.sequence, r.value) for r in capture.readings] == [
        (10, 11, 0, native),
        (12, 14, 1, native + 1),
    ]
    assert first.segment_id == second.segment_id
    assert first.clock_domain_id == second.clock_domain_id
    assert all(r.origin == Origin.SYNTHETIC for r in capture.readings)
    closed = run.close()
    assert closed.captures[0].closed_segments == (
        (first.capability_id, first.segment_id),
    )
    assert run.close() == closed


@pytest.mark.parametrize(
    ("alterations", "code"),
    [
        ({"sequence": 3}, "sequence_discontinuity"),
        ({"value": 9}, "counter_reset_or_wrap"),
        ({"clock_domain_id": "unrelated"}, "clock_domain_changed"),
        ({"segment_id": "unexpected"}, "segment_changed_without_reprobe"),
        ({"t0_ns": 80, "t1_ns": 90}, "monotonic_bounds_regressed"),
    ],
)
def test_continuity_loss_closes_only_affected_capacity(profile, alterations, code):
    item, (first, healthy) = multicapacity_target(profile, 2)
    later = replace(first, **({"sequence": 1, "value": 11} | alterations))
    healthy_next = replace(healthy, sequence=1, value=15)
    healthy_tail = replace(healthy, sequence=2, value=16)
    item.instrument._sample = Mock(
        side_effect=[
            Batch((first, healthy)),
            Batch((later, healthy_next)),
            Batch((healthy_tail,)),
        ]
    )
    run = Acquisition("continuity", (item,), origin=Origin.SYNTHETIC)
    run.start()
    run.sample()
    run.sample()
    (capture,) = run.sample().captures
    assert capture.readings == (first, healthy, healthy_next, healthy_tail)
    assert capture.excluded_readings == (later,)
    assert capture.incidents == (Incident("acquisition", code, (first.capability_id,)),)
    assert capture.closed_segments == ((first.capability_id, first.segment_id),)
    assert capture.release_confirmed is None
    assert item.instrument._sample.call_count == 3
    assert run.close().closed


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (PermissionError(), "permission_denied"),
        (FileNotFoundError(), "source_unavailable"),
        (TimeoutError(), "timeout"),
        (True, "invalid_native_reading"),
    ],
)
def test_failed_read_keeps_preceding_native_reading(profile, failure, reason):
    source = Mock(side_effect=[1, 2, failure])
    item = target(synthetic(source), profile)
    run = Acquisition("read-failure", (item,), origin=Origin.SYNTHETIC)
    run.start()
    run.sample()
    (capture,) = run.sample().captures
    assert [r.value for r in capture.readings] == [2]
    assert capture.incidents == (Incident("sample", reason),)
    assert capture.release_confirmed is True
    assert run.close().closed


def test_process_identity_change_does_not_read_reused_context(monkeypatch, profile):
    monkeypatch.setattr(portable, "getpid", lambda: 100)
    source = Mock(return_value=4)
    item = target(synthetic(source), profile)
    run = Acquisition("pid", (item,), origin=Origin.SYNTHETIC)
    run.start()
    run.sample()
    monkeypatch.setattr(portable, "getpid", lambda: 101)
    (capture,) = run.sample().captures
    assert [r.value for r in capture.readings] == [4]
    assert capture.incidents == (Incident("sample", "source_identity_changed"),)
    assert source.call_count == 2
    assert run.close().closed


@pytest.mark.parametrize("operation", ["configure", "start"])
def test_failed_setup_preserves_partial_and_allows_other_instrument(profile, operation):
    failed = target(synthetic(lambda: 0), profile)
    healthy = target(synthetic(lambda: 17), profile)
    partial = (reading(failed),) if operation == "start" else ()
    setattr(
        failed.instrument,
        f"_{operation}",
        Mock(side_effect=InstrumentError("setup_failed", batch=Batch(partial))),
    )
    failed.instrument._release = Mock(side_effect=[False, True])
    run = Acquisition("setup", (failed, healthy), origin=Origin.SYNTHETIC)
    capture, _ = run.start().captures
    assert capture.readings == partial
    assert capture.release_confirmed is False
    assert capture.incidents == (
        Incident(operation, "setup_failed"),
        Incident("close", "release_unconfirmed"),
    )
    _, good = run.sample().captures
    assert [r.value for r in good.readings] == [17]
    closed = run.close()
    assert closed.closed
    final = closed.captures[0]
    assert final.release_confirmed is True
    assert final.incidents == capture.incidents and final.readings == partial


def test_interrupted_run_retries_release_without_replaying_final_batch(profile):
    item = target(synthetic(lambda: 0), profile)
    first, tail = reading(item), reading(item, sequence=1, value=11)
    item.instrument._sample = Mock(
        side_effect=InstrumentError("interrupted", batch=Batch((first,)))
    )
    item.instrument._stop = Mock(return_value=Batch((first, tail)))
    item.instrument._release = Mock(side_effect=[False, False, True])
    run = Acquisition("interrupt", (item,), origin=Origin.SYNTHETIC)
    run.start()
    pending = run.sample()
    assert pending.interrupted and not pending.closed
    assert pending.captures[0].readings == (first, tail)
    original_stop = pending.captures[0].stop_report
    assert original_stop.batch.readings == (tail,)
    assert not original_stop.release_confirmed
    assert not run.close().closed
    final = run.close()
    assert final.closed and final.captures[0].readings == (first, tail)
    assert final.captures[0].stop_report is original_stop
    assert final.captures[0].incidents == (
        Incident("sample", "interrupted"),
        Incident("stop", "duplicate_or_out_of_order_reading", (first.capability_id,)),
        Incident("close", "release_unconfirmed"),
        Incident("close", "release_unconfirmed"),
    )
    assert run.close() == final
    assert item.instrument._stop.call_count == 1


def test_drained_data_after_loss_stays_in_diagnostic_evidence(profile):
    item = target(synthetic(lambda: 0), profile)
    first, tail = reading(item), reading(item, sequence=1, value=11)
    item.instrument._sample = Mock(
        side_effect=InstrumentError("permission_denied", batch=Batch((first,)))
    )
    item.instrument._stop = Mock(return_value=Batch((tail,)))
    run = Acquisition("partial", (item,), origin=Origin.SYNTHETIC)
    run.start()
    (capture,) = run.sample().captures
    assert capture.readings == (first,)
    assert capture.excluded_readings == (tail,)
    assert capture.release_confirmed is True
    assert run.close().closed


def test_partial_energy_cannot_satisfy_global_request(profile):
    class PartialEnergy(portable._PythonClock):
        def _probe(self, context):
            result = super()._probe(context)
            (capability,) = result.capabilities
            return replace(
                result,
                capabilities=(
                    replace(capability, scope=Scope(ScopeKind.COMPONENT, "cpu")),
                ),
            )

    clock = PartialEnergy(
        "fixture",
        lambda: 1,
        "energy",
        "Synthetic energy fixture",
        ScopeKind.PROCESS,
        origin=Origin.SYNTHETIC,
    )
    clock.probe(profile)
    registry = InstrumentRegistry()
    registry.register(clock)
    (decision,) = registry.select(
        SelectionRequest(
            "energy",
            Scope(ScopeKind.WHOLE_MACHINE, "host"),
            profile.id,
            Origin.SYNTHETIC,
        )
    )
    assert not decision.selected and decision.reasons == ("scope_mismatch",)


def test_new_interpreter_lifetime_uses_a_distinct_clock_domain(monkeypatch, profile):
    monkeypatch.setattr(portable, "_INTERPRETER_TOKEN", "original")
    first = target(synthetic(lambda: 0), profile)
    portable._renew_interpreter_token()
    second = target(synthetic(lambda: 0), profile)
    run = Acquisition("lifetimes", (first, second), origin=Origin.SYNTHETIC)
    run.start()
    original, renewed = run.sample().captures
    assert original.readings[0].clock_domain_id != renewed.readings[0].clock_domain_id
    assert run.close().closed


@pytest.mark.parametrize("release_failures", [0, 1, 2])
def test_acquisition_preserves_original_stop_report_on_close(profile, release_failures):
    item = target(synthetic(lambda: 0), profile)
    first, tail = reading(item), reading(item, sequence=1, value=11)
    item.instrument._sample = Mock(return_value=Batch((first,)))
    item.instrument._stop = Mock(return_value=Batch((first, tail)))
    item.instrument._release = Mock(side_effect=[False] * release_failures + [True])
    run = Acquisition("stop-proof", (item,), origin=Origin.SYNTHETIC)
    run.start()
    run.sample()

    result = run.close()
    original_stop = result.captures[0].stop_report
    assert original_stop.batch.readings == (tail,)
    assert original_stop.release_confirmed is (release_failures == 0)
    assert result.closed is (release_failures == 0)
    for attempt in range(release_failures):
        result = run.close()
        assert result.closed is (attempt == release_failures - 1)
        assert result.captures[0].stop_report is original_stop

    capture = result.captures[0]
    assert capture.readings == (first, tail)
    assert capture.release_confirmed is True
    assert capture.incidents == (
        Incident("stop", "duplicate_or_out_of_order_reading", (first.capability_id,)),
        *((Incident("close", "release_unconfirmed"),) * release_failures),
    )
    assert run.close() == result
    assert item.instrument._stop.call_count == 1
    assert item.instrument._release.call_count == release_failures + 1


@pytest.mark.parametrize("scope", ["two", "unknown", "foreign"])
def test_adapter_incident_closes_only_proven_scope_or_all(profile, scope):
    item, samples = multicapacity_target(profile, 3)
    affected = tuple(sample.capability_id for sample in samples[:2])
    if scope == "unknown":
        affected = ()
    elif scope == "foreign":
        affected = (affected[0], "unregistered")
    event = Incident("sample", "event_loss", affected)
    following = tuple(replace(sample, sequence=1, value=11) for sample in samples)
    item.instrument._sample = Mock(
        side_effect=[Batch(samples, (event,)), Batch(following)]
    )
    run = Acquisition("scoped", (item,), origin=Origin.SYNTHETIC)
    run.start()
    first = run.sample().captures[0]
    assert first.readings == samples
    assert first.incidents == (event,)
    if scope == "two":
        assert first.release_confirmed is None
        new = run.sample().captures[0]
        assert new.readings == (*samples, following[2])
        assert new.excluded_readings == following[:2]
        assert new.closed_segments == tuple(
            (sample.capability_id, sample.segment_id) for sample in samples[:2]
        )
    else:
        assert first.release_confirmed is True
        assert first.closed_segments == tuple(
            (sample.capability_id, sample.segment_id) for sample in samples
        )
        assert run.sample().captures[0] == first
        assert item.instrument._sample.call_count == 1
    assert run.close().closed


def test_base_scopes_duplicate_to_its_own_capability(profile):
    item, (duplicate, healthy) = multicapacity_target(profile, 2)
    next_healthy = replace(healthy, sequence=1)
    item.instrument._sample = Mock(
        side_effect=[Batch((duplicate, healthy)), Batch((duplicate, next_healthy))]
    )
    run = Acquisition("duplicate", (item,), origin=Origin.SYNTHETIC)
    run.start()
    run.sample()
    (capture,) = run.sample().captures
    assert capture.readings == (duplicate, healthy, next_healthy)
    assert capture.excluded_readings == ()
    assert capture.closed_segments == ((duplicate.capability_id, duplicate.segment_id),)
    assert capture.incidents == (
        Incident(
            "sample", "duplicate_or_out_of_order_reading", (duplicate.capability_id,)
        ),
    )
    assert capture.release_confirmed is None
    assert run.close().closed
