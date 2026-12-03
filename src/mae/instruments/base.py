"""Cycle de vie sérialisé par instance, indépendant des adaptateurs."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from threading import Lock
from time import monotonic_ns

from mae.instruments.contracts import (
    Batch,
    CloseReport,
    Configuration,
    DatumKind,
    Incident,
    InstrumentCapability,
    InstrumentError,
    InstrumentIdentity,
    InstrumentState,
    ProbeReport,
    Session,
    StopReport,
)
from mae.models import DetectionStatus, EnvironmentProfile, PermissionStatus


class Instrument(ABC):
    """Les hooks reçoivent des échéances monotones et ne rappellent pas l'interface publique."""

    def __init__(self, identity: InstrumentIdentity) -> None:
        self._identity = identity
        self._lock = Lock()
        self._state = InstrumentState.NEW
        self._inventory: tuple[InstrumentCapability, ...] = ()
        self._configuration: Configuration | None = None
        self._timeout_ns: int | None = None
        self._sequences: dict[tuple[str, str], int] = {}
        self._history: tuple[Incident, ...] = ()
        self._last_stop: StopReport | None = None
        self._last_close: CloseReport | None = None

    @property
    def identity(self) -> InstrumentIdentity:
        return self._identity

    @property
    def state(self) -> InstrumentState:
        with self._lock:
            return self._state

    def _require(self, *states: InstrumentState) -> None:
        if self._state not in states:
            raise InstrumentError("invalid_transition")

    def _deadline(self, timeout_ns: int | None = None) -> int:
        budget = self._timeout_ns
        if budget is None:
            raise InstrumentError("missing_timeout")
        if timeout_ns is not None:
            if type(timeout_ns) is not int or timeout_ns <= 0:
                raise ValueError("Délai strictement positif requis, en ns")
            budget = min(budget, timeout_ns)
        return monotonic_ns() + budget

    def probe(self, context: EnvironmentProfile) -> ProbeReport:
        with self._lock:
            self._require(
                InstrumentState.NEW, InstrumentState.PROBED, InstrumentState.STOPPED
            )
            report, issues = self._invoke("probe", lambda: self._probe(context))
            self._inventory = ()
            self._last_stop = None
            self._state = InstrumentState.PROBED
            if issues.incidents:
                return ProbeReport(incidents=issues.incidents)
            if not isinstance(report, ProbeReport):
                return ProbeReport(
                    incidents=(Incident("probe", "invalid_probe_report"),)
                )
            capabilities = report.capabilities
            if len({c.id for c in capabilities}) != len(capabilities) or any(
                c.instrument != self.identity or c.environment_id != context.id
                for c in capabilities
            ):
                return ProbeReport(
                    incidents=(Incident("probe", "inconsistent_inventory"),)
                )
            self._inventory = capabilities
            return report

    def capabilities(self) -> tuple[InstrumentCapability, ...]:
        with self._lock:
            self._require(
                InstrumentState.PROBED,
                InstrumentState.CONFIGURED,
                InstrumentState.RUNNING,
                InstrumentState.STOPPED,
            )
            return self._inventory

    def configure(self, requested: Configuration) -> Configuration:
        with self._lock:
            self._require(InstrumentState.PROBED)
            available = {capability.id: capability for capability in self._inventory}
            for identifier in requested.capability_ids:
                capability = available.get(identifier)
                if capability is None or capability.scope != requested.scope:
                    raise InstrumentError("incompatible_capability")
                if capability.permission == PermissionStatus.DENIED:
                    raise InstrumentError("permission_denied")
                if capability.availability != DetectionStatus.VERIFIED:
                    raise InstrumentError("capability_unavailable")
                if capability.permission != PermissionStatus.ALLOWED:
                    raise InstrumentError("permission_unverified")

            self._history = ()
            self._timeout_ns = requested.timeout_ns
            deadline = self._deadline()
            effective, failure = self._invoke(
                "configure", lambda: self._configure(requested, deadline), deadline
            )
            if not failure.incidents and (
                not isinstance(effective, Configuration)
                or effective.capability_ids != requested.capability_ids
                or effective.scope != requested.scope
                or effective.timeout_ns > requested.timeout_ns
            ):
                failure = Batch(
                    incidents=(Incident("configure", "incompatible_configuration"),)
                )
            if failure.incidents:
                self._recover(failure)
            assert effective is not None
            self._configuration = effective
            self._timeout_ns = effective.timeout_ns
            self._state = InstrumentState.CONFIGURED
            return effective

    def start(self, run_id: str, timeout_ns: int | None = None) -> Session:
        with self._lock:
            self._require(InstrumentState.CONFIGURED)
            if not run_id:
                raise ValueError("Identifiant de run requis")
            deadline = self._deadline(timeout_ns)
            self._sequences.clear()
            started = monotonic_ns()
            _, failure = self._invoke(
                "start", lambda: self._start(run_id, deadline), deadline
            )
            if failure.incidents:
                self._recover(self._accept_batch("start", failure))
            self._state = InstrumentState.RUNNING
            return Session(run_id, started, monotonic_ns())

    def sample(self, timeout_ns: int | None = None) -> Batch:
        with self._lock:
            self._require(InstrumentState.RUNNING)
            deadline = self._deadline(timeout_ns)
            result, failure = self._invoke(
                "sample", lambda: self._sample(deadline), deadline
            )
            batch = self._accept_batch(
                "sample", result if result is not None else Batch(), failure
            )
            if any(issue.code == "interrupted" for issue in batch.incidents):
                outcome = self._close_running("interrupted", batch.incidents)
                raise InstrumentError("interrupted", batch=batch, close_report=outcome)
            return batch

    def stop(self, reason: str, timeout_ns: int | None = None) -> StopReport:
        with self._lock:
            if self._state == InstrumentState.STOPPED:
                assert self._last_stop is not None
                return self._last_stop
            self._require(InstrumentState.RUNNING)
            return self._finish_stop(reason, self._deadline(timeout_ns))

    def close(self) -> CloseReport:
        with self._lock:
            if self._state == InstrumentState.CLOSED:
                assert self._last_close is not None
                return self._last_close
            if self._state == InstrumentState.RUNNING:
                return self._close_running("close")
            if self._state in (
                InstrumentState.CONFIGURED,
                InstrumentState.CLEANUP_PENDING,
            ):
                if not self._confirm_release():
                    return CloseReport(False, self._history)
                return self._seal_close(self._last_stop)
            return self._seal_close()

    def _recover(self, failure: Batch) -> None:
        self._history = failure.incidents
        confirmed = self._confirm_release()
        if confirmed:
            self._state = InstrumentState.PROBED
        raise InstrumentError(
            failure.incidents[0].code,
            batch=Batch(failure.readings, self._history),
        )

    def _finish_stop(self, reason: str, deadline: int) -> StopReport:
        result, failure = self._invoke(
            "stop", lambda: self._stop(reason, deadline), deadline
        )
        batch = self._accept_batch(
            "stop", result if result is not None else Batch(), failure
        )
        self._history += batch.incidents
        confirmed = self._confirm_release()
        report = StopReport(reason, Batch(batch.readings, self._history), confirmed)
        self._last_stop = report
        if confirmed:
            self._state = InstrumentState.STOPPED
        return report

    def _close_running(
        self, reason: str, prior: tuple[Incident, ...] = ()
    ) -> CloseReport:
        self._history += prior
        stopped = self._finish_stop(reason, self._deadline())
        if not stopped.release_confirmed:
            return CloseReport(False, self._history, stopped)
        return self._seal_close(stopped)

    def _seal_close(self, stop: StopReport | None = None) -> CloseReport:
        self._state = InstrumentState.CLOSED
        self._last_close = CloseReport(True, self._history, stop)
        return self._last_close

    def _confirm_release(self) -> bool:
        self._state = InstrumentState.CLEANUP_PENDING
        deadline = self._deadline()
        confirmed, failure = self._invoke(
            "close", lambda: self._release(deadline), deadline
        )
        self._history += failure.incidents
        if confirmed is not True:
            if not failure.incidents:
                self._history += (Incident("close", "release_unconfirmed"),)
            return False
        self._configuration = None
        return True

    def _accept_batch(self, operation: str, *batches: Batch) -> Batch:
        assert self._configuration is not None
        selected = self._configuration.capability_ids
        inventory = {capability.id: capability for capability in self._inventory}
        readings = []
        incidents = []
        for batch in batches:
            if not isinstance(batch, Batch):
                incidents.append(Incident(operation, "invalid_batch"))
                continue
            incidents.extend(batch.incidents)
            for reading in batch.readings:
                key = (reading.capability_id, reading.segment_id)
                if reading.origin != self.identity.origin:
                    incidents.append(Incident(operation, "origin_mismatch"))
                elif reading.capability_id not in selected:
                    incidents.append(Incident(operation, "unexpected_capability"))
                elif (
                    isinstance(reading.value, str)
                    and inventory[reading.capability_id].kind != DatumKind.EVENT
                ):
                    incidents.append(
                        Incident(
                            operation,
                            "unexpected_native_type",
                            (reading.capability_id,),
                        )
                    )
                elif reading.sequence <= self._sequences.get(key, -1):
                    incidents.append(
                        Incident(
                            operation,
                            "duplicate_or_out_of_order_reading",
                            (reading.capability_id,),
                        )
                    )
                else:
                    self._sequences[key] = reading.sequence
                    readings.append(reading)
        return Batch(tuple(readings), tuple(incidents))

    @staticmethod
    def _invoke[T](
        operation: str, call: Callable[[], T], deadline: int | None = None
    ) -> tuple[T | None, Batch]:
        try:
            if deadline is not None and monotonic_ns() >= deadline:
                raise TimeoutError
            result = call()
        except InstrumentError as error:
            issue = Incident(operation, error.code)
            return None, Batch(error.batch.readings, (issue, *error.batch.incidents))
        except KeyboardInterrupt:
            return None, Batch(incidents=(Incident(operation, "interrupted"),))
        except PermissionError:
            return None, Batch(incidents=(Incident(operation, "permission_denied"),))
        except TimeoutError:
            return None, Batch(incidents=(Incident(operation, "timeout"),))
        except Exception as error:
            return None, Batch(incidents=(Incident(operation, type(error).__name__),))
        if deadline is not None and monotonic_ns() >= deadline:
            return result, Batch(incidents=(Incident(operation, "timeout"),))
        return result, Batch()

    @abstractmethod
    def _probe(self, context: EnvironmentProfile) -> ProbeReport:
        """Observer en lecture seule et ne conserver aucune ressource active."""

    @abstractmethod
    def _configure(self, requested: Configuration, deadline_ns: int) -> Configuration:
        """Retourner les réglages effectifs, dont l'interruption prise en charge."""

    @abstractmethod
    def _start(self, run_id: str, deadline_ns: int) -> None:
        """Armer la collecte pour un run."""

    @abstractmethod
    def _sample(self, deadline_ns: int) -> Batch:
        """Retourner des lectures natives et signaler toute perte connue."""

    @abstractmethod
    def _stop(self, reason: str, deadline_ns: int) -> Batch:
        """Arrêter et drainer. La libération est confirmée séparément."""

    @abstractmethod
    def _release(self, deadline_ns: int) -> bool:
        """Libérer les ressources restantes et ne retourner True qu'après confirmation."""
