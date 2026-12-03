from dataclasses import fields, replace
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest

from mae.experiment import (
    Attempt,
    CheckOutcome,
    InstrumentBinding,
    InstrumentPlan,
    OfficialAuthorization,
    RunOutcome,
    RunRole,
    VersionedRef,
)
from mae.experiments import Profile, Protocol, ProtocolSuite, conversion, plans
from mae.experiments.workloads import Work, equivalent
from mae.instruments import base
from mae.instruments.base import Instrument
from mae.instruments.contracts import (
    Batch,
    DatumKind,
    Incident,
    InstrumentCapability,
    InstrumentIdentity,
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


class Clock:
    def __init__(self):
        self.value = 0

    def __call__(self):
        self.value += 1_000_000
        return self.value

    def wait(self, seconds):
        self.value += round(seconds * 10**9)


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(base, "monotonic_ns", clock)
    return clock


@pytest.fixture
def suite(clock, tmp_path):
    return ProtocolSuite(
        Profile.REDUCED, clock=clock, wait=clock.wait, workspace=tmp_path
    )


@pytest.fixture
def environment():
    unknown = Observation(DetectionStatus.UNKNOWN, "test", reason="not_measured")
    values = dict.fromkeys((f.name for f in fields(EnvironmentProfile)), unknown)
    values.update(
        id="protocol-test", observed_at=datetime(2026, 12, 3, tzinfo=UTC), mechanisms=()
    )
    return EnvironmentProfile(**values)


def test_reference_parameters_and_reduced_configuration_ids(suite):
    reference = ProtocolSuite()

    def parameters(protocol, name):
        return {
            case.parameters[name]
            for case in reference.configurations(protocol).values()
        }

    assert parameters(Protocol.STORAGE, "size") == {
        16 * 1024**2,
        32 * 1024**2,
        64 * 1024**2,
    }
    assert parameters(Protocol.STORAGE, "hold_ns") == {5 * 10**9}
    assert parameters(Protocol.MOVEMENT, "size") == {
        1024**2,
        16 * 1024**2,
        64 * 1024**2,
    }
    assert parameters(Protocol.TRANSFORMATION, "n") == {
        10_000,
        100_000,
        1_000_000,
        10_000_000,
    }
    assert parameters(Protocol.TRANSFORMATION, "method") == {"loop", "formula"}
    assert parameters(Protocol.CONVERSION, "count") == {1_000, 10_000, 100_000}
    assert parameters(Protocol.SEARCH, "buffer") == {
        4096,
        16384,
        65536,
        262144,
        1048576,
        4194304,
    }
    assert parameters(Protocol.SEARCH, "size") == {16 * 1024**2}
    assert parameters(Protocol.ENERGY, "phase_ns") == {30 * 10**9}
    assert parameters(Protocol.INTEGRATED, "size") == parameters(
        Protocol.SEARCH, "size"
    )
    for protocol in Protocol:
        cases = reference.configurations(protocol).values()
        reduced = suite.configurations(protocol).values()
        assert all(
            c.protocol.name == protocol and c.repetition.pilots == 10 for c in cases
        )
        assert all(
            c.inputs["profile"] == Profile.REDUCED and c.origin == Origin.SYNTHETIC
            for c in reduced
        )
        assert not {c.id for c in cases} & {c.id for c in reduced}
    assert all(
        c.repetition.warmups == 3
        for c in reference.configurations(Protocol.TRANSFORMATION).values()
    )


@pytest.mark.parametrize("protocol", list(Protocol))
def test_nominal_reduced_cases_use_engine_and_sealed_proofs(
    suite, environment, protocol, tmp_path
):
    config = next(iter(suite.configurations(protocol).values()))
    run = suite.run(config, environment)
    assert run.record.config_id == config.id
    assert run.record.environment_id == environment.id
    assert run.record.outcome == RunOutcome.COMPLETED
    assert run.record.equivalence.outcome == CheckOutcome.PASSED
    assert run.record.acceptance[0].outcome == CheckOutcome.PASSED
    assert all(phase.attribution is None for phase in run.record.phases)
    assert not list(tmp_path.iterdir())


def test_config_validation_precedes_operations_and_official_guard(
    clock, tmp_path, environment
):
    suite = ProtocolSuite(
        Profile.REDUCED, clock=clock, workspace=tmp_path, official_repetitions=1
    )
    config = next(iter(suite.configurations(Protocol.MOVEMENT).values()))
    with pytest.raises(ValueError, match="étrangère"):
        suite.run(
            replace(config, parameters={**config.parameters, "size": -1}), environment
        )
    with pytest.raises(ValueError, match="étrangère"):
        suite.run(
            replace(config, limits=replace(config.limits, resources=())), environment
        )
    attempt = Attempt(config.id, RunRole.OFFICIAL, 0)
    with pytest.raises(PermissionError):
        suite.run(config, environment, attempt=attempt)
    assert clock.value == 0 and not list(tmp_path.iterdir())
    run = suite.run(
        config,
        environment,
        attempt=attempt,
        authorization=OfficialAuthorization(config.id, "fixture"),
    )
    assert run.record.origin == Origin.SYNTHETIC


def test_file_reference_reproducibility_and_corruption(
    suite, environment, monkeypatch, tmp_path
):
    config = suite.configurations(Protocol.MOVEMENT)["257"]
    single = suite.run(config, environment)
    double = suite.run(config, environment)
    expected_hash = sha256(bytes(range(251)) + bytes(range(6))).hexdigest()
    assert single.record.results[0].value == double.record.results[0].value
    assert single.record.results[0].value["source_sha256"] == expected_hash
    original = Work.copy_file

    def damaged(self, ctx, src, dst, size):
        original(self, ctx, src, dst, size)
        dst.write_bytes(b"corrupt")

    monkeypatch.setattr(Work, "copy_file", damaged)
    bad = suite.run(config, environment)
    assert bad.record.outcome == RunOutcome.COMPLETED
    assert bad.record.equivalence.outcome == CheckOutcome.FAILED
    assert not list(tmp_path.iterdir())
    assert not equivalent({}, config.expected)


def test_interrupted_holding_releases_memory(clock, tmp_path, environment):
    def interrupted(_):
        raise KeyboardInterrupt

    suite = ProtocolSuite(
        Profile.REDUCED, clock=clock, wait=interrupted, workspace=tmp_path
    )
    config = next(iter(suite.configurations(Protocol.STORAGE).values()))
    run = suite.run(config, environment)
    assert run.record.outcome == RunOutcome.INTERRUPTED
    (hold,) = (phase for phase in run.record.phases if phase.key == "hold")
    assert hold.started_ns is not None and hold.ended_ns is None
    assert [item.kind for item in run.evidence] == [
        "logical_allocation",
        "page_touch",
        "logical_release",
    ]
    assert run.evidence[-1].details["during_cleanup"] is True


def test_budget_overrun_cleans_files_and_preserves_partial_facts(
    suite, environment, monkeypatch, tmp_path
):
    config = suite.configurations(Protocol.MOVEMENT)["257"]

    def consume_extra(self, ctx, src, dst, size):
        dst.write_bytes(b"partial fixture")
        ctx.consume("file_writes", 258)

    monkeypatch.setattr(Work, "copy_file", consume_extra)
    run = suite.run(config, environment)
    assert (
        run.record.outcome == RunOutcome.FAILED
        and run.record.reason == "resource_limit:file_writes"
    )
    assert run.record.resource_usage == (("file_writes", 257),)
    assert run.evidence[0].kind == "file_reference"
    assert run.evidence[-1].details["removed"] is True
    assert not list(tmp_path.iterdir())


def test_integer_candidates_are_equivalent_and_preserve_distinct_roles(
    clock, environment
):
    suite = ProtocolSuite(Profile.REDUCED, clock=clock, comparative_repetitions=1)
    cases = {
        name: case
        for name, case in suite.configurations(Protocol.TRANSFORMATION).items()
        if name.startswith("47/")
    }
    runs = list(suite.run_series(cases, environment))
    assert [run.record.attempt.role for run in runs] == [RunRole.PILOT] * 2 + [
        RunRole.COMPARATIVE
    ] * 2
    assert all(run.record.results[0].value["sum"] == 1128 for run in runs)
    assert all(run.record.equivalence.outcome == CheckOutcome.PASSED for run in runs)
    assert not equivalent({"sum": 1128.0}, {"sum": 1128})


def test_tabular_round_trip_preserves_null_empty_unicode_escapes_and_numeric_types():
    json_input = conversion.json_bytes(conversion.rows(12))
    csv = conversion.json_to_csv(json_input)
    assert b"n:" in csv and b"s:" in csv and b"b:0" in csv and b"b:1" in csv
    assert b"i:1152921504606846977" in csv and b"f:-0.0" in csv
    assert b'""' in csv and b"\r\n" in csv
    assert conversion.csv_to_json(csv) == json_input


def test_conversion_rejects_text_beyond_reversible_profile():
    record = next(iter(conversion.rows(1)))
    record["text"] = "é" * (conversion.MAX_TEXT_LENGTH + 1)
    with pytest.raises(ValueError, match="limites du profil"):
        conversion.json_to_csv(conversion.json_bytes([record]))


@pytest.mark.parametrize(
    "data",
    [
        b"{}",
        b"[null]",
        b'[{"id":1,"id":2}]',
        b'[{"id":true,"text":null,"flag":true,"number":0}]',
        b'[{"id":1,"text":"","flag":true,"number":NaN}]',
    ],
)
def test_conversion_rejects_json_outside_profile(data):
    with pytest.raises(ValueError):
        conversion.json_to_csv(data)


@pytest.mark.parametrize(
    "row",
    [
        b"i:1,s:,b:1,f:nan",
        b"i:01,n:,b:1,i:0",
        b"i:1,s:,b:2,n:",
        b"i:1,n:,b:0",
        b'i:1,"s:unclosed,b:0,n:',
    ],
)
def test_conversion_rejects_csv_outside_profile(row):
    with pytest.raises(ValueError):
        conversion.csv_to_json(b"id,text,flag,number\r\n" + row)


def test_search_excludes_invalid_candidates_and_uses_independent_runs(
    suite, environment, monkeypatch
):
    original = Work.copy_file

    def adjusted(self, ctx, src, dst, size):
        original(self, ctx, src, dst, size)
        # Déterminer le classement logiciel sans mesurer les performances du disque.
        if size == 4096:
            dst.write_bytes(b"invalid")
        self.clock.value += (size // 1024) * 10**7

    monkeypatch.setattr(Work, "copy_file", adjusted)
    study = suite.search(environment)
    assert len(study.candidates) == 6 and len(study.search_runs) == 6
    excluded = next(item for item in study.candidates if item.candidate_id == "4096")
    assert (
        excluded.reason == "failed_or_non_equivalent_attempt"
        and excluded.median_twice_ns is None
    )
    assert excluded.runs[0].record.equivalence.outcome == CheckOutcome.FAILED
    assert study.candidate_for_retest == "16384"
    assert study.reason == "independent_comparison_available"
    assert study.reference_runs[0].config.parameters["buffer"] == 65536
    assert study.retest_runs[0].config.parameters["buffer"] == 16384
    all_runs = (*study.search_runs, *study.reference_runs, *study.retest_runs)
    assert len({run.record.id for run in all_runs}) == len(all_runs)
    assert len({run.config.id for run in all_runs}) == len(all_runs)


def test_search_ties_and_failures_retain_no_candidate(suite, environment, monkeypatch):
    tied = suite.search(environment)
    assert tied.candidate_for_retest is None and tied.reason == "tied_pilot_durations"

    def failed(*args):
        raise OSError("fixture")

    monkeypatch.setattr(Work, "copy_file", failed)
    failed_study = suite.search(environment)
    assert (
        failed_study.candidate_for_retest is None
        and failed_study.reason == "no_eligible_candidate"
    )
    assert all(
        item.runs[0].record.outcome == RunOutcome.FAILED
        for item in failed_study.candidates
    )
    assert not failed_study.reference_runs and not failed_study.retest_runs


SOURCE = VersionedRef("synthetic_energy_fixture", "1")


class EnergyFixture(Instrument):
    def __init__(
        self,
        clock,
        events,
        *,
        fail_release=False,
        inject_incident=False,
        unavailable=False,
    ):
        super().__init__(InstrumentIdentity(uuid4().hex, "fixture", Origin.SYNTHETIC))
        self.clock = clock
        self.events = events
        self.fail_release = fail_release
        self.inject_incident = inject_incident
        self.unavailable = unavailable
        self.seq = 0

    def _probe(self, context):
        if self.unavailable:
            return ProbeReport(incidents=(Incident("probe", "fixture_unavailable"),))
        capability = InstrumentCapability(
            self.identity.id,
            self.identity,
            context.id,
            "energy",
            "synthetic counter",
            "J",
            DatumKind.COUNTER,
            Scope(ScopeKind.WHOLE_MACHINE, "simulated-machine"),
            DetectionStatus.VERIFIED,
            PermissionStatus.ALLOWED,
            "fixture",
        )
        return ProbeReport((capability,))

    def _configure(self, config, deadline):
        return config

    def _start(self, run_id, deadline):
        self.events.append(("start", self.clock()))

    def _read(self, label):
        now = self.clock()
        self.events.append((label, now))
        sequence = self.seq
        self.seq += 1
        return Reading(
            self.identity.id,
            "fixture-segment",
            sequence,
            now,
            now,
            sequence,
            Origin.SYNTHETIC,
            "fixture-domain",
        )

    def _sample(self, deadline):
        reading = self._read("sample")
        if self.inject_incident and reading.sequence == 2:
            return Batch(
                (reading,),
                (Incident("sample", "fixture_signal_lost", (reading.capability_id,)),),
            )
        return Batch((reading,))

    def _stop(self, reason, deadline):
        return Batch((self._read("stop"),))

    def _release(self, deadline):
        failed = self.fail_release
        self.fail_release = False
        return not failed


def energy_suite(clock, protocol, factory, workspace=None):
    return ProtocolSuite(
        Profile.REDUCED,
        clock=clock,
        wait=clock.wait,
        workspace=workspace,
        bindings={SOURCE: InstrumentBinding(Origin.SYNTHETIC, factory)},
        instruments={
            protocol: (
                InstrumentPlan(
                    SOURCE,
                    ("energy",),
                    ScopeKind.WHOLE_MACHINE,
                    10**9,
                    "synthetic fixture",
                    required=False,
                ),
            )
        },
    )


@pytest.mark.parametrize("protocol", [Protocol.ENERGY, Protocol.INTEGRATED])
def test_energy_acquisition_brackets_operations_and_keeps_raw_evidence(
    clock, tmp_path, environment, protocol
):
    events = []
    suite = energy_suite(
        clock, protocol, lambda: EnergyFixture(clock, events), tmp_path
    )
    config = next(iter(suite.configurations(protocol).values()))
    run = suite.run(config, environment)
    root = run.record.phases[0]
    assert run.record.outcome == RunOutcome.COMPLETED
    assert events[0][0] == "start" and events[0][1] < root.started_ns
    assert events[-1][0] == "stop" and root.ended_ns < events[-1][1]
    assert any(
        label == "sample" and root.started_ns < time < root.ended_ns
        for label, time in events
    )
    if protocol == Protocol.ENERGY:
        for activity in plans.ENERGY_PHASES:
            phase = next(phase for phase in run.record.phases if phase.key == activity)
            assert any(
                label == "sample" and phase.started_ns < time < phase.ended_ns
                for label, time in events
            )
    (observation,) = run.energy_observations
    assert (
        observation.kind == "synthetic"
        and observation.scope.kind == ScopeKind.WHOLE_MACHINE
    )
    assert run.global_energy_status == "unavailable"


def test_file_workspace_changes_configuration_identity(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    a = ProtocolSuite(Profile.REDUCED, workspace=first)
    b = ProtocolSuite(Profile.REDUCED, workspace=second)
    assert (
        a.configurations(Protocol.MOVEMENT)["257"].id
        != b.configurations(Protocol.MOVEMENT)["257"].id
    )
    assert (
        a.configurations(Protocol.ENERGY)["energy"].id
        == b.configurations(Protocol.ENERGY)["energy"].id
    )


def test_energy_unavailable_and_real_synthetic_separation(clock, environment):
    events = []
    suite = energy_suite(
        clock, Protocol.ENERGY, lambda: EnergyFixture(clock, events, unavailable=True)
    )
    config = suite.configurations(Protocol.ENERGY)["energy"]
    run = suite.run(config, environment)
    assert run.record.outcome == RunOutcome.COMPLETED
    assert run.record.acquisition is None and not run.energy_observations and not events
    assert run.record.instruments[0].probe_incidents[0].code == "fixture_unavailable"
    assert run.global_energy_status == "unavailable"
    with pytest.raises(ValueError, match="globale indisponible"):
        ProtocolSuite(
            Profile.REDUCED,
            origin=Origin.REAL,
            instruments={Protocol.ENERGY: config.instruments},
        )


def test_cleanup_retry_keeps_original_stop_and_segment_sequences(clock, environment):
    events = []
    suite = energy_suite(
        clock, Protocol.ENERGY, lambda: EnergyFixture(clock, events, fail_release=True)
    )
    run = suite.run(suite.configurations(Protocol.ENERGY)["energy"], environment)
    assert run.record.cleanup_pending
    (original,) = run.record.acquisition.captures
    (recovered,) = run.execution.retry_cleanup().acquisition.captures
    assert original.stop_report is recovered.stop_report
    assert original.readings == recovered.readings and recovered.release_confirmed
    assert len({(r.segment_id, r.sequence) for r in recovered.readings}) == len(
        recovered.readings
    )
    assert [event for event, _ in events].count("stop") == 1


def test_partial_energy_keeps_incident_and_diagnostics(clock, environment):
    events = []
    suite = energy_suite(
        clock,
        Protocol.ENERGY,
        lambda: EnergyFixture(clock, events, inject_incident=True),
    )
    run = suite.run(suite.configurations(Protocol.ENERGY)["energy"], environment)
    assert run.record.outcome == RunOutcome.COMPLETED
    assert run.record.acceptance[0].outcome == CheckOutcome.FAILED
    (capture,) = run.record.acquisition.captures
    assert capture.readings and capture.excluded_readings and capture.stop_report
    assert any(incident.code == "fixture_signal_lost" for incident in capture.incidents)
    assert run.global_energy_status == "unavailable"


def test_integrated_campaign_links_separate_energy_acquisitions(
    clock, environment, tmp_path, monkeypatch
):
    events = []
    suite = energy_suite(
        clock, Protocol.INTEGRATED, lambda: EnergyFixture(clock, events), tmp_path
    )
    original = Work.copy_file

    def adjusted(self, ctx, src, dst, size):
        original(self, ctx, src, dst, size)
        self.clock.value += (size // 1024) * 10**7

    monkeypatch.setattr(Work, "copy_file", adjusted)
    study = suite.integrated(environment)
    assert study.reason == "independent_comparison_available"
    runs = (
        study.core,
        *study.search.search_runs,
        *study.search.reference_runs,
        *study.search.retest_runs,
    )
    assert len(runs) == 9 and all(
        run.config.protocol.name == Protocol.INTEGRATED for run in runs
    )
    assert len({run.record.acquisition.run_id for run in runs}) == len(runs)
    assert all(run.record.equivalence.outcome == CheckOutcome.PASSED for run in runs)
    assert all(run.energy_observations[0].kind == "synthetic" for run in runs)
    assert (
        sum(label == "start" for label, _ in events)
        == sum(label == "stop" for label, _ in events)
        == len(runs)
    )
