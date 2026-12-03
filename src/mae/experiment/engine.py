"""Exécution synchrone d'opérations internes explicitement enregistrées."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from threading import Lock
from time import monotonic_ns
from uuid import uuid4

from mae.acquisition import Acquisition, AcquisitionReport, AcquisitionTarget
from mae.experiment.contracts import (
    Attempt,
    CheckOutcome,
    CheckResult,
    ExperimentConfig,
    InstrumentPlan,
    InstrumentRecord,
    OfficialAuthorization,
    OperationResult,
    ResourceMode,
    RunOutcome,
    RunRecord,
    RunRole,
    Value,
    VersionedRef,
    require_integer,
    require_text,
)
from mae.experiment.phases import PhaseTimeline
from mae.experiment.repetition import schedule_attempts
from mae.instruments.base import Instrument
from mae.instruments.contracts import (
    Incident,
    InstrumentState,
    Origin,
)
from mae.models import DetectionStatus, EnvironmentProfile, PermissionStatus


@dataclass(frozen=True, slots=True)
class Operation:
    validate: Callable[[ExperimentConfig], None]
    execute: Callable[[OperationContext], Value]


@dataclass(frozen=True, slots=True)
class InstrumentBinding:
    origin: Origin
    create: Callable[[], Instrument]


@dataclass(frozen=True, slots=True)
class RunProgress:
    config: ExperimentConfig
    attempt: Attempt
    elapsed_ns: int
    results: tuple[OperationResult, ...]
    resource_usage: tuple[tuple[str, int], ...]
    acquisition: AcquisitionReport | None


class _Halt(Exception):
    def __init__(self, code: str, outcome: RunOutcome = RunOutcome.FAILED) -> None:
        super().__init__(code)
        self.outcome = outcome


@dataclass(frozen=True, slots=True)
class OperationContext:
    config: ExperimentConfig
    attempt: Attempt
    _run: _Run
    _root: str

    def _active_run(self) -> _Run:
        if self._run.current_root != self._root:
            raise RuntimeError("Opération inactive")
        return self._run

    def begin_phase(self, key: str) -> None:
        run = self._active_run()
        self._require_subphase(run, key)
        run.begin_phase(key)

    def end_phase(self, key: str) -> None:
        run = self._active_run()
        self._require_subphase(run, key)
        run.end_phase(key)

    def _require_subphase(self, run: _Run, key: str) -> None:
        path = run.timeline.paths.get(key, ())
        if len(path) < 2 or path[0] != self._root:
            raise ValueError("Sous-phase étrangère à l'opération")

    def checkpoint(self) -> None:
        """Contrôler l'annulation, l'échéance et les règles d'arrêt."""
        self._active_run().checkpoint()

    def consume(self, name: str, amount: int) -> None:
        """Déclarer une demande cumulative avant d'utiliser la ressource."""
        self._active_run().consume(name, amount)


def _update_instruments(
    instruments: tuple[InstrumentRecord, ...], report: AcquisitionReport | None
) -> tuple[InstrumentRecord, ...]:
    if report is None:
        return instruments
    captures = {capture.instrument_id: capture for capture in report.captures}
    return tuple(
        replace(item, capture=captures[item.identity.id])
        if item.requested_configuration is not None and item.identity.id in captures
        else item
        for item in instruments
    )


@dataclass(slots=True)
class RunExecution:
    """Dernier instantané scellé d'une tentative et reprise éventuelle de close."""

    _record: RunRecord
    _pending: Acquisition | None
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)

    @property
    def record(self) -> RunRecord:
        return self._record

    def retry_cleanup(self) -> RunRecord:
        with self._lock:
            if self._pending is None:
                return self._record
            incidents = self._record.incidents
            try:
                report = self._pending.close()
            except (Exception, KeyboardInterrupt) as error:
                incidents += (Incident("retry_cleanup", type(error).__name__),)
                report = self._pending.snapshot()
            self._record = replace(
                self._record,
                acquisition=report,
                instruments=_update_instruments(self._record.instruments, report),
                incidents=incidents,
            )
            if report.closed:
                self._pending = None
            return self._record


class ExperimentEngine:
    """Seuls les composants approuvés par l'appelant peuvent être invoqués."""

    def __init__(
        self,
        operations: Mapping[VersionedRef, Operation],
        equivalence_rules: Mapping[VersionedRef, Callable[[Value, Value], bool]],
        *,
        instruments: Mapping[VersionedRef, InstrumentBinding] | None = None,
        stop_rules: Mapping[VersionedRef, Callable[[RunProgress], bool]] | None = None,
        acceptance_rules: Mapping[VersionedRef, Callable[[RunProgress], bool]]
        | None = None,
        clock: Callable[[], int] = monotonic_ns,
        clock_domain_id: str | None = None,
    ) -> None:
        if clock_domain_id is not None:
            require_text(clock_domain_id)
        self._clock = clock
        self._clock_domain_id = clock_domain_id
        self._operations = dict(operations)
        self._equivalence = dict(equivalence_rules)
        self._instruments = dict(instruments or {})
        self._stop = dict(stop_rules or {})
        self._acceptance = dict(acceptance_rules or {})

    def _validate(
        self, config: ExperimentConfig, environment: EnvironmentProfile
    ) -> None:
        require_text(environment.id)
        for reference in config.operations:
            if reference not in self._operations:
                raise ValueError(f"Opération non autorisée : {reference}")
        if config.equivalence not in self._equivalence:
            raise ValueError("Règle d'équivalence non enregistrée")
        if not self._stop.keys() >= set(config.stop_criteria) or not (
            self._acceptance.keys() >= set(config.acceptance_criteria)
        ):
            raise ValueError("Critère versionné non enregistré")
        for plan in config.instruments:
            binding = self._instruments.get(plan.source)
            if binding is None or binding.origin != config.origin:
                raise ValueError(
                    "Source instrumentale non autorisée pour cette provenance"
                )
        for reference in config.operations:
            if self._operations[reference].validate(config) is not None:
                raise ValueError(
                    "Un validateur doit lever une erreur ou retourner None"
                )

    @staticmethod
    def _validate_attempt(
        config: ExperimentConfig,
        attempt: Attempt,
        authorization: OfficialAuthorization | None,
    ) -> None:
        if attempt.config_id != config.id or attempt.index >= config.repetition.count(
            attempt.role
        ):
            raise ValueError(
                "Tentative étrangère à la configuration ou au plan de répétition"
            )
        if attempt.role == RunRole.OFFICIAL and (
            authorization is None or authorization.config_id != config.id
        ):
            raise PermissionError("Autorisation explicite requise pour un run officiel")

    def run(
        self,
        config: ExperimentConfig,
        environment: EnvironmentProfile,
        attempt: Attempt,
        *,
        authorization: OfficialAuthorization | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> RunExecution:
        self._validate_attempt(config, attempt, authorization)
        self._validate(config, environment)
        return _Run(
            self, config, environment, attempt, authorization, cancelled
        ).execute()

    def run_series(
        self,
        candidates: Mapping[str, ExperimentConfig],
        environment: EnvironmentProfile,
        *,
        authorizations: Mapping[str, OfficialAuthorization] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> Iterator[RunExecution]:
        """Produire toutes les tentatives, y compris les échecs ordinaires."""
        candidates = dict(candidates)
        authorizations = dict(authorizations or {})
        attempts = schedule_attempts(candidates)
        for config in candidates.values():
            if config.repetition.official:
                self._validate_attempt(
                    config,
                    Attempt(config.id, RunRole.OFFICIAL, 0),
                    authorizations.get(config.id),
                )
            self._validate(config, environment)
        for attempt in attempts:
            config = candidates[attempt.candidate_id]
            execution = _Run(
                self,
                config,
                environment,
                attempt,
                authorizations.get(config.id),
                cancelled,
            ).execute()
            yield execution
            record = execution.record
            if record.outcome == RunOutcome.INTERRUPTED or record.cleanup_pending:
                break


class _Run:
    def __init__(
        self,
        engine: ExperimentEngine,
        config: ExperimentConfig,
        environment: EnvironmentProfile,
        attempt: Attempt,
        authorization: OfficialAuthorization | None,
        cancelled: Callable[[], bool] | None,
    ) -> None:
        self.engine = engine
        self.config = config
        self.environment = environment
        self.attempt = attempt
        self.authorization = authorization if attempt.role == RunRole.OFFICIAL else None
        self.cancelled = cancelled
        self.id = f"run-{uuid4().hex}"
        self.observed_at = datetime.now(UTC)
        self.timeline = PhaseTimeline(config.phases, self.id)
        self.current_root: str | None = None
        self.started: int | None = None
        self.ended: int | None = None
        self.last_tick: int | None = None
        self.clock_invalid = False
        self.anchor = 0
        self.acquisition: Acquisition | None = None
        self.report: AcquisitionReport | None = None
        self.instruments = [
            InstrumentRecord(plan, (Incident("probe", "not_attempted"),))
            for plan in config.instruments
        ]
        self.incidents: list[Incident] = []
        self.results: dict[str, OperationResult] = {}
        self.sample_calls = 0
        self.outcome = RunOutcome.COMPLETED
        self.reason: str | None = None
        self.requested_stop: _Halt | None = None
        self.resource_caps = {
            limit.name: limit.maximum
            for limit in config.limits.resources
            if limit.mode == ResourceMode.COOPERATIVE
        }
        self.usage: dict[str, int] = {}

    def now(self) -> int:
        if self.clock_invalid:
            raise _Halt("invalid_clock")
        now = self.engine._clock()
        if type(now) is not int or (
            self.last_tick is not None and now < self.last_tick
        ):
            self.clock_invalid = True
            raise _Halt("invalid_clock")
        self.last_tick = now
        return now

    def guard(self) -> int:
        if self.requested_stop is not None:
            raise self.requested_stop
        if self.cancelled is not None and self.cancelled():
            self.requested_stop = _Halt("cancelled", RunOutcome.INTERRUPTED)
            raise self.requested_stop
        now = self.now()
        if now - self.anchor >= self.config.limits.duration_ns:
            self.requested_stop = _Halt("duration_limit")
            raise self.requested_stop
        return now

    def progress(self, now: int) -> RunProgress:
        return RunProgress(
            self.config,
            self.attempt,
            now - self.anchor,
            tuple(self.results.values()),
            tuple(self.usage.items()),
            self.report,
        )

    def checkpoint(self) -> None:
        progress = self.progress(self.guard())
        for reference in self.config.stop_criteria:
            try:
                stop = self.engine._stop[reference](progress)
                if type(stop) is not bool:
                    raise ValueError("Critère d'arrêt sans réponse booléenne")
            except Exception as error:
                self.requested_stop = _Halt(
                    f"stop_rule_error:{reference.name}@{reference.version}"
                )
                raise self.requested_stop from error
            if stop:
                self.requested_stop = _Halt(
                    f"stop_rule:{reference.name}@{reference.version}",
                    RunOutcome.INTERRUPTED,
                )
                raise self.requested_stop
            self.guard()

    def consume(self, name: str, amount: int) -> None:
        require_integer(amount)
        if name not in self.resource_caps:
            raise ValueError("Ressource coopérative non configurée")
        self.guard()
        used = self.usage.get(name, 0) + amount
        if used > self.resource_caps[name]:
            self.requested_stop = _Halt(f"resource_limit:{name}")
            raise self.requested_stop
        self.usage[name] = used

    def _probe(
        self, plan: InstrumentPlan
    ) -> tuple[InstrumentRecord, AcquisitionTarget | None]:
        instrument = self.engine._instruments[plan.source].create()
        if (
            instrument.identity.origin != self.config.origin
            or instrument.state != InstrumentState.NEW
        ):
            raise _Halt("incompatible_instrument_instance")
        probe = instrument.probe(self.environment)
        record = InstrumentRecord(
            plan, probe.incidents, instrument.identity, probe.capabilities
        )
        if any(incident.code == "interrupted" for incident in probe.incidents):
            return record, None
        selected = []
        for quantity in plan.quantities:
            matches = [
                cap
                for cap in probe.capabilities
                if cap.quantity == quantity
                and cap.scope.kind == plan.scope_kind
                and (plan.scope_target is None or cap.scope.target == plan.scope_target)
                and cap.availability == DetectionStatus.VERIFIED
                and cap.permission == PermissionStatus.ALLOWED
            ]
            if len(matches) != 1:
                code = "ambiguous_capability" if matches else "capability_unavailable"
                return replace(
                    record, probe_incidents=(*probe.incidents, Incident("probe", code))
                ), None
            selected.append(matches[0])
        scope = selected[0].scope
        if any(cap.scope != scope for cap in selected):
            return replace(
                record,
                probe_incidents=(*probe.incidents, Incident("probe", "scope_mismatch")),
            ), None
        requested = plan.configuration_for(tuple(cap.id for cap in selected), scope)
        return replace(record, requested_configuration=requested), AcquisitionTarget(
            instrument, requested
        )

    def _prepare(self) -> None:
        targets = []
        for index, plan in enumerate(self.config.instruments):
            self.guard()
            record, target = self._probe(plan)
            self.instruments[index] = record
            if any(
                incident.code == "interrupted" for incident in record.probe_incidents
            ):
                raise _Halt("instrument_interrupted", RunOutcome.INTERRUPTED)
            if target is not None:
                targets.append(target)
            elif plan.required:
                raise _Halt("required_instrument_unavailable")
        ids = [key for target in targets for key in target.configuration.capability_ids]
        if len(ids) != len(set(ids)):
            raise _Halt("duplicate_capability_id")
        if targets:
            self.acquisition = Acquisition(
                self.id, tuple(targets), origin=self.config.origin
            )
        started = self.guard()
        if self.acquisition is not None:
            self.report = self.acquisition.start()
            self._check_acquisition_interruption()
            instruments = _update_instruments(tuple(self.instruments), self.report)
            if any(
                item.plan.required
                and item.capture is not None
                and item.capture.session is None
                for item in instruments
            ):
                raise _Halt("required_acquisition_failed")
        self.guard()
        self.started = started

    def _check_acquisition_interruption(self) -> None:
        assert self.report is not None
        if self.report.interrupted or any(
            incident.code == "interrupted"
            for capture in self.report.captures
            for incident in capture.incidents
        ):
            raise _Halt("instrument_interrupted", RunOutcome.INTERRUPTED)

    def _sample(self) -> None:
        remaining = self.config.limits.duration_ns - (self.guard() - self.anchor)
        if self.acquisition is not None:
            if self.sample_calls >= self.config.limits.max_samples:
                self.requested_stop = _Halt("sample_limit")
                raise self.requested_stop
            self.sample_calls += 1
            self.report = self.acquisition.sample(remaining)
            try:
                self._check_acquisition_interruption()
            except _Halt as stop:
                self.requested_stop = stop
                raise
            self.guard()

    def begin_phase(self, key: str) -> None:
        self.timeline.check_begin(key)
        if self.timeline.plans[key].sample_before:
            self._sample()
        self.timeline.begin(key, self.guard())

    def end_phase(self, key: str) -> None:
        self.timeline.check_end(key)
        self.timeline.end(key, self.now())
        if self.timeline.plans[key].sample_after:
            self._sample()

    def _operations(self) -> None:
        for phase in self.config.phases:
            if phase.operation is None:
                continue
            self.checkpoint()
            self.begin_phase(phase.key)
            self.current_root = phase.key
            try:
                context = OperationContext(self.config, self.attempt, self, phase.key)
                returned = self.engine._operations[phase.operation].execute(context)
            finally:
                self.current_root = None
            self.timeline.end(phase.key, self.now())
            self.results[phase.key] = OperationResult(
                self.timeline.ids[phase.key], returned
            )
            if self.timeline.active:
                raise _Halt("unclosed_subphase")
            if phase.sample_after:
                self._sample()
            self.checkpoint()
        if len(self.timeline.ends) != len(self.config.phases):
            raise _Halt("missing_phase_marker")

    def _report_error(self, stage: str, error: BaseException) -> None:
        if isinstance(error, _Halt):
            code, outcome = str(error), error.outcome
        elif isinstance(error, KeyboardInterrupt):
            code, outcome = "interrupted", RunOutcome.INTERRUPTED
        else:
            code, outcome = type(error).__name__, RunOutcome.FAILED
        self.incidents.append(Incident(stage, code))
        if self.reason is None or outcome == RunOutcome.INTERRUPTED:
            self.outcome, self.reason = outcome, code

    def _finish_acquisition(self) -> None:
        if self.acquisition is None:
            return
        try:
            if self.report is None or not self.report.interrupted:
                self.report = self.acquisition.close()
            if self.reason != "instrument_interrupted":
                self._check_acquisition_interruption()
        except (Exception, KeyboardInterrupt) as error:
            self._report_error("close", error)
            self.report = self.acquisition.snapshot()
        if not self.report.closed:
            self._report_error("close", _Halt("cleanup_unconfirmed"))

    def _evaluate(
        self, stage: str, rule: VersionedRef, evaluate: Callable[[], bool]
    ) -> CheckResult:
        try:
            result = evaluate()
            if type(result) is not bool:
                raise ValueError("Verdict booléen requis")
        except Exception as error:
            reason = type(error).__name__
            self.incidents.append(Incident(stage, reason))
            return CheckResult(rule, CheckOutcome.ERROR, reason)
        return CheckResult(rule, CheckOutcome.PASSED if result else CheckOutcome.FAILED)

    def execute(self) -> RunExecution:
        stage = "prepare"
        try:
            self.anchor = self.now()
            self._prepare()
            stage = "operation"
            self._operations()
        except (Exception, KeyboardInterrupt) as error:
            self._report_error(stage, error)
        finally:
            self._finish_acquisition()

        equivalence = CheckResult(
            self.config.equivalence, CheckOutcome.NOT_RUN, "run_incomplete"
        )
        acceptance = [
            CheckResult(rule, CheckOutcome.NOT_RUN, "run_incomplete")
            for rule in self.config.acceptance_criteria
        ]
        try:
            if self.reason is None:
                self.guard()
                result = self.results[self.config.result_phase].value
                rule = self.config.equivalence
                equivalence = self._evaluate(
                    "equivalence",
                    rule,
                    lambda: self.engine._equivalence[rule](
                        result, self.config.expected
                    ),
                )
                for index, rule in enumerate(self.config.acceptance_criteria):
                    progress = self.progress(self.guard())
                    acceptance[index] = self._evaluate(
                        "acceptance",
                        rule,
                        lambda: self.engine._acceptance[rule](progress),
                    )
                self.guard()
        except (Exception, KeyboardInterrupt) as error:
            self._report_error("verification", error)
        if self.started is not None:
            try:
                self.ended = self.now()
                if (
                    self.reason is None
                    and self.ended - self.anchor >= self.config.limits.duration_ns
                ):
                    raise _Halt("duration_limit")
            except (Exception, KeyboardInterrupt) as error:
                self._report_error("end", error)

        record = RunRecord(
            id=self.id,
            attempt=self.attempt,
            environment_id=self.environment.id,
            origin=self.config.origin,
            observed_at=self.observed_at,
            clock_domain_id=self.engine._clock_domain_id or f"monotonic:{self.id}",
            started_ns=self.started,
            ended_ns=self.ended,
            phases=self.timeline.records(
                self.id, self.attempt.candidate_id, self.reason
            )
            if self.started is not None
            else (),
            instruments=_update_instruments(tuple(self.instruments), self.report),
            acquisition=self.report,
            incidents=tuple(self.incidents),
            outcome=self.outcome,
            reason=self.reason,
            results=tuple(self.results.values()),
            equivalence=equivalence,
            acceptance=tuple(acceptance),
            resource_usage=tuple(self.usage.items()),
            official_authorization=self.authorization,
        )
        return RunExecution(
            record, self.acquisition if record.cleanup_pending else None
        )
