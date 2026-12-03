"""Protocoles EXP-01 à EXP-07 construits sur le moteur D04-A."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns, sleep
from types import MappingProxyType

from mae.experiment import (
    Attempt,
    CheckOutcome,
    ExperimentConfig,
    ExperimentEngine,
    InstrumentBinding,
    InstrumentPlan,
    OfficialAuthorization,
    Operation,
    RunExecution,
    RunOutcome,
    RunRecord,
    RunRole,
    VersionedRef,
    schedule_attempts,
)
from mae.experiments import plans
from mae.experiments.plans import Profile, Protocol
from mae.experiments.workloads import Evidence, Work, equivalent
from mae.instruments import portable
from mae.instruments.contracts import Origin, Scope, ScopeKind
from mae.models import EnvironmentProfile

ENERGY_QUANTITIES = {"energy", "power", "estimated_energy", "estimated_power"}


@dataclass(frozen=True, slots=True)
class EnergyEvidence:
    kind: str
    capability_id: str
    scope: Scope


@dataclass(frozen=True, slots=True)
class ProtocolRun:
    config: ExperimentConfig
    execution: RunExecution
    evidence: tuple[Evidence, ...]

    @property
    def record(self) -> RunRecord:
        return self.execution.record

    @property
    def energy_observations(self) -> tuple[EnergyEvidence, ...]:
        report = self.record.acquisition
        if report is None:
            return ()
        return tuple(
            EnergyEvidence(kind, cap.id, cap.scope)
            for capture in report.captures
            for cap in capture.capabilities
            if cap.quantity in ENERGY_QUANTITIES
            and any(reading.capability_id == cap.id for reading in capture.readings)
            for kind in (
                "synthetic"
                if report.origin == Origin.SYNTHETIC
                else "estimate"
                if cap.quantity.startswith("estimated_")
                else "component",
            )
        )

    @property
    def global_energy_status(self) -> str:
        return "unavailable"

    @property
    def unavailable_observations(self) -> tuple[str, ...]:
        native_quantities = {
            capability.quantity
            for instrument in self.record.instruments
            if instrument.capture is not None
            for capability in instrument.capture.capabilities
            if any(
                reading.capability_id == capability.id
                for reading in instrument.capture.readings
            )
        }
        return tuple(
            quantity
            for quantity in self.config.inputs["observations_requested"]
            if quantity not in native_quantities
        )


@dataclass(frozen=True, slots=True)
class CandidateEvidence:
    candidate_id: str
    configuration: ExperimentConfig
    runs: tuple[ProtocolRun, ...]
    pilot_copy_ns: tuple[int, ...]
    median_twice_ns: int | None
    reason: str


@dataclass(frozen=True, slots=True)
class SearchStudy:
    candidates: tuple[CandidateEvidence, ...]
    search_runs: tuple[ProtocolRun, ...]
    candidate_for_retest: str | None
    reference_runs: tuple[ProtocolRun, ...]
    retest_runs: tuple[ProtocolRun, ...]
    reference_median_twice_ns: int | None
    retest_median_twice_ns: int | None
    reason: str


@dataclass(frozen=True, slots=True)
class IntegratedStudy:
    core: ProtocolRun
    search: SearchStudy | None
    reason: str


def _passed(run: ProtocolRun) -> bool:
    record = run.record
    return (
        record.outcome == RunOutcome.COMPLETED
        and record.equivalence.outcome == CheckOutcome.PASSED
        and all(check.outcome == CheckOutcome.PASSED for check in record.acceptance)
        and not record.cleanup_pending
    )


def _must_stop(run: ProtocolRun) -> bool:
    return run.record.outcome == RunOutcome.INTERRUPTED or run.record.cleanup_pending


def _candidate(
    config: ExperimentConfig, candidate_id: str, runs: tuple[ProtocolRun, ...]
) -> CandidateEvidence:
    durations = []
    pilots = set()
    for run in runs:
        if run.record.attempt.role != RunRole.PILOT or not _passed(run):
            continue
        copy = next(phase for phase in run.record.phases if phase.key == "copy")
        duration = copy.ended_ns - copy.started_ns
        if duration > 0:
            durations.append(duration)
            pilots.add(run.record.attempt.index)
    median = None
    if not runs:
        reason = "not_evaluated"
    elif any(not _passed(run) for run in runs):
        reason = "failed_or_non_equivalent_attempt"
    elif len(pilots) != config.repetition.pilots or len(durations) != len(pilots):
        reason = "insufficient_comparable_pilots"
    else:
        ordered = sorted(durations)
        middle = len(ordered) // 2
        median = ordered[(len(ordered) - 1) // 2] + ordered[middle]
        reason = "eligible_for_retest"
    return CandidateEvidence(
        candidate_id, config, runs, tuple(durations), median, reason
    )


class ProtocolSuite:
    """Fabrique des configurations immuables et exécute leurs opérations enregistrées."""

    def __init__(
        self,
        profile: Profile = Profile.PILOT,
        *,
        origin: Origin | None = None,
        instruments: Mapping[Protocol, tuple[InstrumentPlan, ...]] | None = None,
        bindings: Mapping[VersionedRef, InstrumentBinding] | None = None,
        workspace: Path | None = None,
        seed: int | None = None,
        clock: Callable[[], int] = monotonic_ns,
        wait: Callable[[float], None] = sleep,
        comparative_repetitions: int = 0,
        official_repetitions: int = 0,
    ) -> None:
        if not isinstance(profile, Profile):
            raise ValueError("Profil expérimental invalide")
        if origin is None:
            origin = Origin.SYNTHETIC if profile == Profile.REDUCED else Origin.REAL
        if not isinstance(origin, Origin):
            raise ValueError("Provenance invalide")
        self._profile = profile
        self._origin = origin
        self._seed = seed
        self._clock = clock
        self._wait = wait
        self._workspace = (
            Path(workspace).resolve(strict=True) if workspace is not None else None
        )
        if self._workspace is not None and not self._workspace.is_dir():
            raise ValueError("Le répertoire de travail doit exister")
        self._workspace_id = (
            "system_temp"
            if self._workspace is None
            else "explicit:" + sha256(str(self._workspace).encode("utf-8")).hexdigest()
        )
        self._bindings = dict(bindings or {})
        if origin == Origin.REAL:
            self._bindings.setdefault(
                plans.ELAPSED,
                InstrumentBinding(Origin.REAL, portable.performance_clock),
            )
            self._bindings.setdefault(
                plans.CPU_TIME,
                InstrumentBinding(Origin.REAL, portable.current_process_cpu_clock),
            )
        self._cases = {}
        self._retained = {}
        self._research = {}
        self._authorised_configs = {}
        declared = dict(instruments or {})
        for protocol in Protocol:
            observations = tuple(
                declared.get(
                    protocol,
                    plans.clock_plans()
                    if origin == Origin.REAL and protocol == Protocol.TRANSFORMATION
                    else (),
                )
            )
            if (
                any(
                    plan.scope_kind == ScopeKind.WHOLE_MACHINE
                    and ENERGY_QUANTITIES.intersection(plan.quantities)
                    for plan in observations
                )
                and origin == Origin.REAL
            ):
                raise ValueError(
                    "Source énergétique globale indisponible dans cette mission"
                )
            variants = plans.cases(protocol, profile, origin, observations, seed)
            variants = {
                key: replace(
                    config,
                    repetition=replace(
                        config.repetition,
                        comparative=comparative_repetitions
                        if protocol in (Protocol.TRANSFORMATION, Protocol.SEARCH)
                        else 0,
                        official=official_repetitions,
                    ),
                )
                for key, config in variants.items()
            }
            if protocol in (Protocol.MOVEMENT, Protocol.SEARCH, Protocol.INTEGRATED):
                variants = {
                    key: self._with_file_workspace(config)
                    for key, config in variants.items()
                }
            self._cases[protocol] = MappingProxyType(variants)
            self._authorised_configs.update(
                (config.id, config) for config in variants.values()
            )
            if protocol in (Protocol.SEARCH, Protocol.INTEGRATED):
                self._build_search(protocol, observations, comparative_repetitions)

    def _with_file_workspace(self, config: ExperimentConfig) -> ExperimentConfig:
        return replace(
            config, inputs={**config.inputs, "file_workspace": self._workspace_id}
        )

    def _build_search(
        self,
        protocol: Protocol,
        instruments: tuple[InstrumentPlan, ...],
        comparative: int,
    ) -> None:
        size = plans.search_size(self._profile)
        research = {}
        retained = {}
        for buffer in plans.BUFFERS:
            config = plans.copy_case(
                protocol,
                self._profile,
                self._origin,
                instruments,
                self._seed,
                size,
                buffer,
                "research",
            )
            research[str(buffer)] = replace(
                config, repetition=replace(config.repetition, comparative=comparative)
            )
            retained[str(buffer)] = plans.copy_case(
                protocol,
                self._profile,
                self._origin,
                instruments,
                self._seed,
                size,
                buffer,
                "independent_retest",
            )
        retained["reference"] = plans.copy_case(
            protocol,
            self._profile,
            self._origin,
            instruments,
            self._seed,
            size,
            plans.BASELINE,
            "independent_reference",
        )
        research = {
            key: self._with_file_workspace(config) for key, config in research.items()
        }
        retained = {
            key: self._with_file_workspace(config) for key, config in retained.items()
        }
        self._research[protocol] = research
        self._retained[protocol] = retained
        self._authorised_configs.update(
            (config.id, config) for config in (*research.values(), *retained.values())
        )

    def configurations(self, protocol: Protocol) -> Mapping[str, ExperimentConfig]:
        return self._cases[protocol]

    def run(
        self,
        config: ExperimentConfig,
        environment: EnvironmentProfile,
        *,
        attempt: Attempt | None = None,
        authorization: OfficialAuthorization | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> ProtocolRun:
        if self._authorised_configs.get(config.id) != config:
            raise ValueError("Configuration étrangère au plan de protocole")
        work = Work(self._clock, self._wait, self._workspace)
        (operation,) = config.operations
        workload = operation.name.removeprefix("mae.")
        operations = {operation: Operation(lambda _: None, getattr(work, workload))}
        engine = ExperimentEngine(
            operations,
            {plans.EQUIVALENCE: equivalent},
            instruments=self._bindings,
            clock=self._clock,
            acceptance_rules={
                plans.ACCEPTANCE: lambda progress: (
                    progress.acquisition is None
                    or all(
                        not capture.incidents
                        for capture in progress.acquisition.captures
                    )
                )
            },
        )
        execution = engine.run(
            config,
            environment,
            attempt or Attempt(config.id, RunRole.PILOT, 0),
            authorization=authorization,
            cancelled=cancelled,
        )
        return ProtocolRun(config, execution, tuple(work.evidence))

    def run_series(
        self,
        candidates: Mapping[str, ExperimentConfig],
        environment: EnvironmentProfile,
        *,
        authorizations: Mapping[str, OfficialAuthorization] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> Iterator[ProtocolRun]:
        candidates = dict(candidates)
        authorizations = dict(authorizations or {})
        for config in candidates.values():
            if self._authorised_configs.get(config.id) != config:
                raise ValueError("Configuration étrangère au plan de protocole")
            if config.repetition.official and (
                config.id not in authorizations
                or authorizations[config.id].config_id != config.id
            ):
                raise PermissionError(
                    "Déclaration manquante pour un run de rôle officiel"
                )
        for attempt in schedule_attempts(candidates):
            run = self.run(
                candidates[attempt.candidate_id],
                environment,
                attempt=attempt,
                authorization=authorizations.get(attempt.config_id),
                cancelled=cancelled,
            )
            yield run
            if _must_stop(run):
                break

    def search(
        self,
        environment: EnvironmentProfile,
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> SearchStudy:
        return self._search(Protocol.SEARCH, environment, cancelled)

    def _search(
        self,
        protocol: Protocol,
        environment: EnvironmentProfile,
        cancelled: Callable[[], bool] | None,
    ) -> SearchStudy:
        expected = self._research[protocol]
        search_runs = tuple(self.run_series(expected, environment, cancelled=cancelled))
        groups = {key: [] for key in expected}
        for run in search_runs:
            groups[run.record.attempt.candidate_id].append(run)
        candidates = tuple(
            _candidate(config, key, tuple(groups[key]))
            for key, config in expected.items()
        )
        eligible = sorted(
            (item for item in candidates if item.median_twice_ns is not None),
            key=lambda item: item.median_twice_ns,
        )
        reason = "no_eligible_candidate"
        if search_runs and _must_stop(search_runs[-1]):
            reason = "search_interrupted_or_cleanup_pending"
        elif (
            len(eligible) > 1
            and eligible[0].median_twice_ns == eligible[1].median_twice_ns
        ):
            reason = "tied_pilot_durations"
        elif eligible:
            return self._retest(
                protocol,
                environment,
                cancelled,
                candidates,
                search_runs,
                eligible[0].candidate_id,
            )
        return SearchStudy(candidates, search_runs, None, (), (), None, None, reason)

    def _retest(
        self,
        protocol: Protocol,
        environment: EnvironmentProfile,
        cancelled,
        candidates,
        search_runs,
        selected,
    ) -> SearchStudy:
        configs = self._retained[protocol]
        reference_config, retest_config = configs["reference"], configs[selected]
        attempts = tuple(
            self.run_series(
                {"reference": reference_config, "retained": retest_config},
                environment,
                cancelled=cancelled,
            )
        )
        reference_runs = tuple(
            run for run in attempts if run.config.id == reference_config.id
        )
        retest_runs = tuple(
            run for run in attempts if run.config.id == retest_config.id
        )
        ref = _candidate(reference_config, "reference", reference_runs)
        retest = _candidate(retest_config, selected, retest_runs)
        compared = (
            ref.median_twice_ns is not None and retest.median_twice_ns is not None
        )
        return SearchStudy(
            candidates,
            search_runs,
            selected,
            reference_runs,
            retest_runs,
            ref.median_twice_ns,
            retest.median_twice_ns,
            "independent_comparison_available"
            if compared
            else "independent_comparison_unavailable",
        )

    def integrated(
        self,
        environment: EnvironmentProfile,
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> IntegratedStudy:
        config = self.configurations(Protocol.INTEGRATED)["integrated"]
        core = self.run(config, environment, cancelled=cancelled)
        if not _passed(core):
            return IntegratedStudy(core, None, "core_failed_or_non_equivalent")
        search = self._search(Protocol.INTEGRATED, environment, cancelled)
        return IntegratedStudy(core, search, search.reason)


__all__ = [
    "CandidateEvidence",
    "IntegratedStudy",
    "Profile",
    "Protocol",
    "ProtocolRun",
    "ProtocolSuite",
    "SearchStudy",
]
