"""Sources temporelles de la bibliothèque standard, en lecture seule."""

import os
import platform
import time
from collections.abc import Callable
from os import getpid
from time import monotonic_ns
from uuid import uuid4

from mae.instruments.base import Instrument
from mae.instruments.contracts import (
    Batch,
    Configuration,
    DatumKind,
    Incident,
    InstrumentCapability,
    InstrumentError,
    InstrumentIdentity,
    Origin,
    ProbeReport,
    Reading,
    Scope,
    ScopeKind,
)
from mae.models import DetectionStatus, EnvironmentProfile, PermissionStatus

_INTERPRETER_TOKEN = uuid4().hex


def _renew_interpreter_token() -> None:
    global _INTERPRETER_TOKEN
    _INTERPRETER_TOKEN = uuid4().hex


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_renew_interpreter_token)


def performance_clock() -> Instrument:
    """Compteur de temps écoulé, y compris pendant le sommeil du processus."""
    return _PythonClock(
        "perf_counter_ns",
        getattr(time, "perf_counter_ns", None),
        "elapsed_time_counter",
        "Compteur de performance monotone. Inclut le temps passé en sommeil.",
        ScopeKind.SOFTWARE,
        origin=Origin.REAL,
    )


def current_process_cpu_clock() -> Instrument:
    """Temps CPU utilisateur et système du seul processus exécutant MAE."""
    return _PythonClock(
        "process_time_ns",
        getattr(time, "process_time_ns", None),
        "process_cpu_time_counter",
        "Cumul du temps CPU utilisateur et système du processus courant. Exclut le sommeil.",
        ScopeKind.PROCESS,
        origin=Origin.REAL,
    )


class _PythonClock(Instrument):
    def __init__(
        self,
        source: str,
        read: Callable[[], int] | None,
        quantity: str,
        definition: str,
        scope_kind: ScopeKind,
        *,
        origin: Origin,
    ) -> None:
        super().__init__(
            InstrumentIdentity(
                f"python.{source}:{uuid4().hex}", platform.python_version(), origin
            )
        )
        self._source = source
        self._read = read
        self._quantity = quantity
        self._definition = definition
        self._pid = getpid()
        lifetime = f"{self._pid}:{_INTERPRETER_TOKEN}"
        self._scope = Scope(scope_kind, f"python-current:{lifetime}")
        self._clock_domain_id = f"python.monotonic_ns:{lifetime}"
        self._capability_id: str | None = None
        self._segment_id: str | None = None
        self._sequence = 0

    def _check_process(self) -> None:
        if getpid() != self._pid:
            raise InstrumentError("source_identity_changed")

    def _read_bracketed(self) -> tuple[int, int, int]:
        self._check_process()
        if self._read is None:
            raise InstrumentError("source_missing")
        t0 = monotonic_ns()
        try:
            value = self._read()
        except (FileNotFoundError, NotImplementedError) as error:
            raise InstrumentError("source_unavailable") from error
        t1 = monotonic_ns()
        self._check_process()
        if type(value) is not int or t1 < t0:
            raise InstrumentError("invalid_native_reading")
        return t0, value, t1

    def _probe(self, context: EnvironmentProfile) -> ProbeReport:
        self._segment_id = None
        self._capability_id = f"{self.identity.id}:{context.id}"
        status = DetectionStatus.VERIFIED
        permission = PermissionStatus.ALLOWED
        reason = None
        try:
            self._read_bracketed()
        except PermissionError:
            status, permission, reason = (
                DetectionStatus.UNAVAILABLE,
                PermissionStatus.DENIED,
                "permission_denied",
            )
        except InstrumentError as error:
            status = (
                DetectionStatus.UNAVAILABLE
                if error.code
                in ("source_missing", "source_unavailable", "source_identity_changed")
                else DetectionStatus.ERROR
            )
            permission, reason = PermissionStatus.UNKNOWN, error.code
        except (OSError, ValueError):
            status, permission, reason = (
                DetectionStatus.ERROR,
                PermissionStatus.UNKNOWN,
                "read_failed",
            )

        capability = InstrumentCapability(
            id=self._capability_id,
            instrument=self.identity,
            environment_id=context.id,
            quantity=self._quantity,
            native_definition=self._definition,
            native_unit="ns",
            kind=DatumKind.COUNTER,
            scope=self._scope,
            availability=status,
            permission=permission,
            probe_result=reason or "bracketed_read_succeeded",
            limits=(
                "Origine native arbitraire. Précision et surcoût non caractérisés.",
                "Périmètre limité à cet interpréteur et à sa durée de vie.",
                "PID contrôlé. Pas d'horodatage OS de création ni de suivi de PID externe.",
            ),
            unavailable_reason=reason,
        )
        incidents = (Incident("probe", reason),) if reason else ()
        return ProbeReport((capability,), incidents)

    def _configure(self, requested: Configuration, deadline_ns: int) -> Configuration:
        self._check_process()
        if requested.settings or requested.interruptible:
            raise InstrumentError("unsupported_clock_configuration")
        return requested

    def _start(self, run_id: str, deadline_ns: int) -> None:
        self._check_process()
        self._segment_id = uuid4().hex
        self._sequence = 0

    def _sample(self, deadline_ns: int) -> Batch:
        if self._segment_id is None or self._capability_id is None:
            raise InstrumentError("reprobe_required")
        t0, value, t1 = self._read_bracketed()
        reading = Reading(
            self._capability_id,
            self._segment_id,
            self._sequence,
            t0,
            t1,
            value,
            self.identity.origin,
            clock_domain_id=self._clock_domain_id,
        )
        self._sequence += 1
        return Batch((reading,))

    def _stop(self, reason: str, deadline_ns: int) -> Batch:
        # Ces sources à la demande ne mettent aucune lecture en file.
        return Batch()

    def _release(self, deadline_ns: int) -> bool:
        self._segment_id = None
        return True
