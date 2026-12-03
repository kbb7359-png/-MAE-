from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from threading import Event

import pytest

from mae.instruments import base
from mae.instruments.base import Instrument
from mae.instruments.contracts import (
    Batch,
    Configuration,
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
from mae.instruments.registry import InstrumentRegistry, SelectionRequest
from mae.models import (
    DetectionStatus,
    EnvironmentProfile,
    Observation,
    PermissionStatus,
)

COMPONENT = Scope(ScopeKind.COMPONENT, "fixture")
MACHINE = Scope(ScopeKind.WHOLE_MACHINE, "fixture")
TIMEOUT = 10_000_000_000


@pytest.fixture
def profile():
    unknown = Observation(DetectionStatus.UNKNOWN, "fixture", reason="not_measured")
    return EnvironmentProfile(
        id="fixture-profile",
        observed_at=datetime(2026, 12, 3, tzinfo=UTC),
        os_name=unknown,
        os_version=unknown,
        system_architecture=unknown,
        process_bits=unknown,
        python_platform=unknown,
        python_implementation=unknown,
        python_version=unknown,
        mae_version=unknown,
        processor=unknown,
        usable_logical_cpus=unknown,
        memory=unknown,
        execution_context=unknown,
        mechanisms=(),
    )


class SyntheticInstrument(Instrument):
    def __init__(self):
        super().__init__(InstrumentIdentity("test-instrument", "1", Origin.SYNTHETIC))
        self.overrides = {}
        self.calls = []
        self.probed_capabilities = None

    def _effect(self, name, default, *args):
        self.calls.append(name)
        action = self.overrides.get(name, default)
        if isinstance(action, BaseException):
            raise action
        return action(*args) if callable(action) else action

    def _probe(self, context):
        capability = InstrumentCapability(
            id="fixture-energy",
            instrument=self.identity,
            environment_id=context.id,
            quantity="energy",
            native_definition="synthetic cumulative input",
            native_unit="uJ",
            kind=DatumKind.COUNTER,
            scope=COMPONENT,
            availability=DetectionStatus.VERIFIED,
            permission=PermissionStatus.ALLOWED,
            probe_result="synthetic_fixture",
        )
        return self._effect(
            "probe", ProbeReport(self.probed_capabilities or (capability,)), context
        )

    def _configure(self, requested, deadline_ns):
        return self._effect("configure", requested, requested, deadline_ns)

    def _start(self, run_id, deadline_ns):
        self._effect("start", None, run_id, deadline_ns)

    def _sample(self, deadline_ns):
        return self._effect("sample", Batch(), deadline_ns)

    def _stop(self, reason, deadline_ns):
        return self._effect("stop", Batch(), reason, deadline_ns)

    def _release(self, deadline_ns):
        return self._effect("release", True, deadline_ns)


@pytest.fixture
def instrument():
    return SyntheticInstrument()


def reading(sequence=0, origin=Origin.SYNTHETIC):
    return Reading(
        "fixture-energy", "segment", sequence, 10, 11, 9007199254740993, origin
    )


def requested():
    return Configuration(("fixture-energy",), COMPONENT, TIMEOUT)


def run(instrument, profile):
    instrument.probe(profile)
    instrument.configure(requested())
    return instrument.start("run-1")


def test_registry_selection_and_energy_scope(instrument, profile):
    registry = InstrumentRegistry()
    with pytest.raises(InstrumentError, match="invalid_transition"):
        registry.register(instrument)
    (capability,) = instrument.probe(profile).capabilities
    registry.register(instrument)
    assert registry.inventory() == (capability,)

    component = SelectionRequest("energy", COMPONENT, profile.id, Origin.SYNTHETIC)
    (chosen,) = registry.select(component)
    assert chosen.selected and chosen.reasons == ("request_matched",)

    (real,) = registry.select(replace(component, origin=Origin.REAL))
    assert not real.selected and real.reasons == ("origin_mismatch",)
    (global_result,) = registry.select(replace(component, scope=MACHINE))
    assert not global_result.selected and global_result.reasons == ("scope_mismatch",)
    (other,) = registry.select(
        replace(component, quantity="cycles", environment_id="other")
    )
    assert not other.selected
    assert other.reasons == ("environment_mismatch", "quantity_mismatch")

    instrument.close()
    (retired,) = registry.select(component)
    assert not retired.selected and retired.reasons == ("stale_or_closed",)


def test_refused_permission_and_unavailable_capability(instrument, profile):
    (capability,) = instrument.probe(profile).capabilities
    instrument.probed_capabilities = (
        replace(
            capability,
            availability=DetectionStatus.UNAVAILABLE,
            permission=PermissionStatus.DENIED,
            unavailable_reason="permission_denied",
        ),
    )
    instrument.probe(profile)
    registry = InstrumentRegistry()
    registry.register(instrument)
    (decision,) = registry.select(
        SelectionRequest("energy", COMPONENT, profile.id, Origin.SYNTHETIC)
    )
    assert not decision.selected
    assert decision.reasons == ("capability_unavailable", "permission_denied")
    with pytest.raises(InstrumentError, match="permission_denied"):
        instrument.configure(requested())
    assert instrument.state == InstrumentState.PROBED
    assert instrument.calls == ["probe", "probe"]


def test_probe_failure_clears_previous_inventory(instrument, profile):
    instrument.probe(profile)
    instrument.overrides["probe"] = PermissionError("private detail")
    assert instrument.probe(profile).incidents == (
        Incident("probe", "permission_denied"),
    )
    assert instrument.capabilities() == ()


def test_sealed_capability():
    identity = InstrumentIdentity("fixture", "1", Origin.SYNTHETIC)
    limits = ["fixture-only"]
    capability = InstrumentCapability(
        "a",
        identity,
        "profile",
        "energy",
        "fixture",
        "uJ",
        DatumKind.COUNTER,
        COMPONENT,
        DetectionStatus.VERIFIED,
        PermissionStatus.ALLOWED,
        "synthetic",
        native_range=(0, 10**30),
        limits=limits,
    )
    limits.append("external edit")
    assert capability.limits == ("fixture-only",)
    assert capability.native_range == (0, 10**30)
    assert capability.resolution is None and capability.minimum_interval_ns is None
    with pytest.raises(FrozenInstanceError):
        capability.native_unit = "J"
    with pytest.raises(ValueError, match="Motif"):
        replace(capability, availability=DetectionStatus.UNKNOWN)
    with pytest.raises(ValueError, match="Plage"):
        replace(capability, native_range=(10, 0))


def test_nominal_cycle_and_idempotence(instrument, profile):
    assert instrument.state == InstrumentState.NEW
    instrument.probe(profile)
    assert instrument.state == InstrumentState.PROBED
    assert instrument.configure(requested()) == requested()
    assert instrument.state == InstrumentState.CONFIGURED
    session = instrument.start("run-1")
    assert session.run_id == "run-1" and session.started_ns <= session.ready_ns
    assert instrument.state == InstrumentState.RUNNING
    native = reading()
    instrument.overrides["sample"] = Batch((native,))
    assert instrument.sample().readings == (native,)
    instrument.overrides["stop"] = Batch((native, reading(1)))
    stopped = instrument.stop("finished")
    assert stopped.batch.readings == (reading(1),)
    assert stopped.batch.incidents == (
        Incident("stop", "duplicate_or_out_of_order_reading", ("fixture-energy",)),
    )
    assert stopped.release_confirmed
    assert instrument.stop("again") is stopped
    closed = instrument.close()
    assert closed.release_confirmed and closed.stop is None
    assert instrument.close() is closed
    assert instrument.state == InstrumentState.CLOSED
    assert instrument.calls == [
        "probe",
        "configure",
        "start",
        "sample",
        "stop",
        "release",
    ]


def test_reprobe_required_after_stop(instrument, profile):
    run(instrument, profile)
    instrument.stop("finished")
    with pytest.raises(InstrumentError, match="invalid_transition"):
        instrument.configure(requested())
    instrument.probe(profile)
    assert instrument.configure(requested()) == requested()


@pytest.mark.parametrize(
    "operation", ["capabilities", "configure", "start", "sample", "stop"]
)
def test_illegal_operations_before_probe(instrument, operation):
    args = {"configure": (requested(),), "start": ("run",), "stop": ("reason",)}
    with pytest.raises(InstrumentError, match="invalid_transition"):
        getattr(instrument, operation)(*args.get(operation, ()))
    assert instrument.state == InstrumentState.NEW
    assert not instrument.calls


@pytest.mark.parametrize("operation", ["configure", "start"])
def test_partial_setup_failure_recovers_to_probed(instrument, profile, operation):
    instrument.probe(profile)
    if operation == "start":
        instrument.configure(requested())
        instrument.overrides[operation] = InstrumentError(
            "adapter_failure", batch=Batch((reading(),))
        )
    else:
        instrument.overrides[operation] = PermissionError()
    with pytest.raises(InstrumentError) as error:
        if operation == "start":
            instrument.start("run-1")
        else:
            instrument.configure(requested())
    expected = "adapter_failure" if operation == "start" else "permission_denied"
    assert error.value.batch.incidents == (Incident(operation, expected),)
    assert error.value.batch.readings == ((reading(),) if operation == "start" else ())
    assert instrument.state == InstrumentState.PROBED
    assert instrument.calls[-1] == "release"


@pytest.mark.parametrize("operation", ["configure", "start"])
def test_repeated_cleanup_failures_keep_incidents_and_allow_only_close(
    instrument, profile, operation
):
    instrument.probe(profile)
    if operation == "start":
        instrument.configure(requested())
        instrument.overrides["start"] = InstrumentError(
            "start_failed", batch=Batch((reading(),))
        )
    else:
        instrument.overrides["configure"] = OSError()
    instrument.overrides["release"] = InstrumentError("driver_busy")
    with pytest.raises(InstrumentError) as error:
        if operation == "start":
            instrument.start("run-1")
        else:
            instrument.configure(requested())
    initial_code = "start_failed" if operation == "start" else "OSError"
    initial = (Incident(operation, initial_code), Incident("close", "driver_busy"))
    initial_batch = Batch((reading(),) if operation == "start" else (), initial)
    assert error.value.batch == initial_batch
    assert instrument.state == InstrumentState.CLEANUP_PENDING
    for call in (
        lambda: instrument.probe(profile),
        instrument.capabilities,
        lambda: instrument.configure(requested()),
        lambda: instrument.start("run"),
        instrument.sample,
        lambda: instrument.stop("cancel"),
    ):
        with pytest.raises(InstrumentError, match="invalid_transition"):
            call()
    first = instrument.close()
    assert not first.release_confirmed
    assert first.incidents == (*initial, Incident("close", "driver_busy"))
    instrument.overrides["release"] = False
    second = instrument.close()
    assert not second.release_confirmed
    assert second.incidents == (
        *first.incidents,
        Incident("close", "release_unconfirmed"),
    )
    instrument.overrides["release"] = True
    closed = instrument.close()
    assert closed.release_confirmed and closed.incidents == second.incidents
    assert closed.stop is None
    assert error.value.batch == initial_batch
    assert instrument.state == InstrumentState.CLOSED and instrument.close() is closed


def test_sample_errors_keep_valid_partial_reading_and_reject_wrong_origin(
    instrument, profile
):
    run(instrument, profile)
    instrument.overrides["sample"] = InstrumentError(
        "dropped_events", batch=Batch((reading(), reading(1, Origin.REAL)))
    )
    partial = instrument.sample()
    assert partial.readings == (reading(),)
    assert partial.incidents == (
        Incident("sample", "dropped_events"),
        Incident("sample", "origin_mismatch"),
    )
    assert instrument.state == InstrumentState.RUNNING
    instrument.overrides["sample"] = Batch()
    assert instrument.sample() == Batch()


def test_interruption_drains_and_closes_without_reissuing_readings(instrument, profile):
    run(instrument, profile)
    instrument.overrides["sample"] = KeyboardInterrupt()
    instrument.overrides["stop"] = Batch((reading(),))
    with pytest.raises(InstrumentError, match="interrupted") as error:
        instrument.sample()
    assert instrument.state == InstrumentState.CLOSED
    assert error.value.batch.incidents == (Incident("sample", "interrupted"),)
    closed = error.value.close_report
    assert closed.release_confirmed
    assert closed.stop.batch.readings == (reading(),)
    assert instrument.close() is closed
    assert instrument.calls[-3:] == ["sample", "stop", "release"]


def test_failed_stop_preserves_partial_and_defers_cleanup_to_close(instrument, profile):
    run(instrument, profile)
    instrument.overrides["stop"] = InstrumentError(
        "drain_failed", batch=Batch((reading(),))
    )
    instrument.overrides["release"] = False
    partial = instrument.stop("finish")
    assert partial.batch.readings == (reading(),)
    assert not partial.release_confirmed
    assert instrument.state == InstrumentState.CLEANUP_PENDING
    instrument.overrides["release"] = InstrumentError("driver_busy")
    retry = instrument.close()
    assert not retry.release_confirmed
    instrument.overrides["release"] = True
    closed = instrument.close()
    assert closed.release_confirmed and closed.stop is partial
    assert closed.stop.batch.readings == (reading(),)
    assert not closed.stop.release_confirmed
    assert closed.incidents == (
        Incident("stop", "drain_failed"),
        Incident("close", "release_unconfirmed"),
        Incident("close", "driver_busy"),
    )
    assert instrument.close() is closed
    assert instrument.calls.count("stop") == 1


def test_late_sample_keeps_native_reading_and_reports_deadline(
    monkeypatch, instrument, profile
):
    now = 100
    monkeypatch.setattr(base, "monotonic_ns", lambda: now)
    run(instrument, profile)

    def late(deadline_ns):
        nonlocal now
        assert deadline_ns == 105
        now = 106
        return Batch((reading(),))

    instrument.overrides["sample"] = late
    batch = instrument.sample(timeout_ns=5)
    assert batch.readings == (reading(),)
    assert batch.incidents == (Incident("sample", "timeout"),)


def test_calls_on_one_instance_are_serialized(instrument, profile):
    run(instrument, profile)
    after_first_enters = Event()
    before_second_call = Event()
    allow_first_exit = Event()
    visited = []

    def sample(_deadline):
        visited.append("sample entry")
        after_first_enters.set()
        assert allow_first_exit.wait(timeout=5)
        visited.append("sample exit")
        return Batch()

    def stop():
        before_second_call.set()
        return instrument.stop("finished")

    def drain(_reason, _deadline):
        visited.append("stop entry")
        return Batch()

    instrument.overrides.update(sample=sample, stop=drain)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(instrument.sample)
        try:
            assert after_first_enters.wait(timeout=5)
            second = pool.submit(stop)
            assert before_second_call.wait(timeout=5)
            assert instrument._lock.locked()
        finally:
            allow_first_exit.set()
        assert first.result(timeout=5) == Batch()
        assert second.result(timeout=5).release_confirmed
    assert visited == ["sample entry", "sample exit", "stop entry"]


def test_close_while_running_retains_original_stop_report_on_retry(instrument, profile):
    run(instrument, profile)
    instrument.overrides["stop"] = Batch((reading(),))
    instrument.overrides["release"] = False
    partial = instrument.close()
    assert not partial.release_confirmed
    assert partial.stop.batch.readings == (reading(),)
    assert instrument.state == InstrumentState.CLEANUP_PENDING
    instrument.overrides["release"] = True
    closed = instrument.close()
    assert closed.release_confirmed and closed.stop is partial.stop
    assert instrument.close() is closed
    assert instrument.calls.count("stop") == 1


def test_unverified_permission_cannot_enable_selection_or_configuration(
    instrument, profile
):
    (capability,) = instrument.probe(profile).capabilities
    instrument.probed_capabilities = (
        replace(capability, permission=PermissionStatus.UNKNOWN),
    )
    instrument.probe(profile)
    registry = InstrumentRegistry()
    registry.register(instrument)
    (decision,) = registry.select(
        SelectionRequest("energy", COMPONENT, profile.id, Origin.SYNTHETIC)
    )
    assert not decision.selected and decision.reasons == ("permission_unverified",)
    with pytest.raises(InstrumentError, match="permission_unverified"):
        instrument.configure(requested())
    assert instrument.state == InstrumentState.PROBED


def test_invalid_drain_still_releases_resources(instrument, profile):
    run(instrument, profile)
    instrument.overrides["stop"] = "invalid batch"
    stopped = instrument.stop("finished")
    assert stopped.release_confirmed
    assert stopped.batch.incidents == (Incident("stop", "invalid_batch"),)
    assert instrument.state == InstrumentState.STOPPED


@pytest.mark.parametrize("probe", ["none", "success", "failure"])
def test_close_without_acquired_resources(instrument, profile, probe):
    if probe == "failure":
        instrument.overrides["probe"] = PermissionError()
    if probe != "none":
        report = instrument.probe(profile)
        if probe == "failure":
            assert report.incidents == (Incident("probe", "permission_denied"),)
        assert instrument.state == InstrumentState.PROBED
    else:
        assert instrument.state == InstrumentState.NEW

    closed = instrument.close()
    assert closed.release_confirmed
    assert closed.stop is None and not closed.incidents
    assert instrument.state == InstrumentState.CLOSED
    assert instrument.close() is closed
    assert instrument.calls == ([] if probe == "none" else ["probe"])


def test_interrupted_sample_retains_drained_readings_after_cleanup_retry(
    instrument, profile
):
    run(instrument, profile)
    instrument.overrides["sample"] = InstrumentError(
        "interrupted", batch=Batch((reading(),))
    )
    instrument.overrides["stop"] = Batch((reading(), reading(1)))
    instrument.overrides["release"] = False
    with pytest.raises(InstrumentError, match="interrupted") as error:
        instrument.sample()
    assert instrument.state == InstrumentState.CLEANUP_PENDING
    assert error.value.batch.readings == (reading(),)
    pending = error.value.close_report
    assert not pending.release_confirmed
    assert pending.stop.batch.readings == (reading(1),)

    instrument.overrides["release"] = True
    closed = instrument.close()
    assert closed.release_confirmed and closed.stop is pending.stop
    assert closed.incidents == (
        Incident("sample", "interrupted"),
        Incident("stop", "duplicate_or_out_of_order_reading", ("fixture-energy",)),
        Incident("close", "release_unconfirmed"),
    )
    assert instrument.close() is closed
    assert instrument.calls.count("stop") == 1
