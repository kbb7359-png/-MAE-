"""Contrats immuables pour les adaptateurs et leurs appelants."""

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite

from mae.models import DetectionStatus, PermissionStatus

type NativeValue = int | float | str


class Origin(StrEnum):
    REAL = "real"
    SYNTHETIC = "synthetic"


class DatumKind(StrEnum):
    GAUGE = "gauge"
    COUNTER = "counter"
    EVENT = "event"


class ScopeKind(StrEnum):
    WHOLE_MACHINE = "whole_machine"
    COMPONENT = "component"
    PROCESS = "process"
    INTERFACE = "interface"
    SOFTWARE = "software"


class InstrumentState(StrEnum):
    NEW = "new"
    PROBED = "probed"
    CONFIGURED = "configured"
    RUNNING = "running"
    STOPPED = "stopped"
    CLEANUP_PENDING = "cleanup_pending"
    CLOSED = "closed"


def _valid_number(value: object) -> bool:
    return type(value) is int or (type(value) is float and isfinite(value))


def _valid_value(value: NativeValue) -> bool:
    return isinstance(value, str) or _valid_number(value)


@dataclass(frozen=True, slots=True)
class InstrumentIdentity:
    id: str
    version: str
    origin: Origin

    def __post_init__(self) -> None:
        if not self.id or not self.version or not isinstance(self.origin, Origin):
            raise ValueError("Identité, version et provenance requises")


@dataclass(frozen=True, slots=True)
class Scope:
    kind: ScopeKind
    target: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ScopeKind) or not self.target:
            raise ValueError("Nature et cible du périmètre requises")


@dataclass(frozen=True, slots=True)
class InstrumentCapability:
    id: str
    instrument: InstrumentIdentity
    environment_id: str
    quantity: str
    native_definition: str
    native_unit: str
    kind: DatumKind
    scope: Scope
    availability: DetectionStatus
    permission: PermissionStatus
    probe_result: str
    resolution: int | float | None = None
    minimum_interval_ns: int | None = None
    native_range: tuple[int | float, int | float] | None = None
    limits: tuple[str, ...] = ()
    unavailable_reason: str | None = None

    def __post_init__(self) -> None:
        if not all(
            (
                self.id,
                self.environment_id,
                self.quantity,
                self.native_definition,
                self.native_unit,
                self.probe_result,
            )
        ):
            raise ValueError("Description de capacité incomplète")
        if self.availability == DetectionStatus.VERIFIED:
            if (
                self.permission == PermissionStatus.DENIED
                or self.unavailable_reason is not None
            ):
                raise ValueError("Capacité vérifiée incohérente")
        elif not self.unavailable_reason:
            raise ValueError("Motif d'indisponibilité requis")
        if self.resolution is not None and (
            not _valid_number(self.resolution) or self.resolution <= 0
        ):
            raise ValueError("Résolution native invalide")
        if self.minimum_interval_ns is not None and (
            type(self.minimum_interval_ns) is not int or self.minimum_interval_ns <= 0
        ):
            raise ValueError("Intervalle minimal invalide")
        if self.native_range is not None:
            low, high = self.native_range
            if not (_valid_number(low) and _valid_number(high)) or low > high:
                raise ValueError("Plage native invalide")
            object.__setattr__(self, "native_range", (low, high))
        object.__setattr__(self, "limits", tuple(self.limits))


@dataclass(frozen=True, slots=True)
class Incident:
    """Un périmètre vide indique que l'incident ne peut pas être circonscrit."""

    operation: str
    code: str
    capability_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "capability_ids", tuple(self.capability_ids))


@dataclass(frozen=True, slots=True)
class ProbeReport:
    capabilities: tuple[InstrumentCapability, ...] = ()
    incidents: tuple[Incident, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "capabilities", tuple(self.capabilities))
        object.__setattr__(self, "incidents", tuple(self.incidents))


@dataclass(frozen=True, slots=True)
class Configuration:
    capability_ids: tuple[str, ...]
    scope: Scope
    timeout_ns: int
    settings: tuple[tuple[str, NativeValue], ...] = ()
    interruptible: bool = False

    def __post_init__(self) -> None:
        ids = tuple(self.capability_ids)
        if not ids or not all(ids) or len(set(ids)) != len(ids):
            raise ValueError("Capacités requises et uniques")
        if type(self.timeout_ns) is not int or self.timeout_ns <= 0:
            raise ValueError("Délai strictement positif requis, en ns")
        settings = tuple((name, value) for name, value in self.settings)
        if any(not name or not _valid_value(value) for name, value in settings) or len(
            dict(settings)
        ) != len(settings):
            raise ValueError("Paramètres uniques et finis requis")
        object.__setattr__(self, "capability_ids", ids)
        object.__setattr__(self, "settings", settings)


@dataclass(frozen=True, slots=True)
class Session:
    run_id: str
    started_ns: int
    ready_ns: int


@dataclass(frozen=True, slots=True)
class Reading:
    capability_id: str
    segment_id: str
    sequence: int
    t0_ns: int
    t1_ns: int
    value: NativeValue
    origin: Origin
    clock_domain_id: str | None = None

    def __post_init__(self) -> None:
        if (
            not self.capability_id
            or not self.segment_id
            or not isinstance(self.origin, Origin)
        ):
            raise ValueError("Lecture sans identité ou provenance")
        integers = (self.sequence, self.t0_ns, self.t1_ns)
        if any(type(value) is not int for value in integers) or self.sequence < 0:
            raise ValueError("Séquence et bornes entières requises")
        if self.t0_ns > self.t1_ns or not _valid_value(self.value):
            raise ValueError("Lecture native invalide")


@dataclass(frozen=True, slots=True)
class Batch:
    readings: tuple[Reading, ...] = ()
    incidents: tuple[Incident, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "readings", tuple(self.readings))
        object.__setattr__(self, "incidents", tuple(self.incidents))


@dataclass(frozen=True, slots=True)
class StopReport:
    reason: str
    batch: Batch
    release_confirmed: bool


@dataclass(frozen=True, slots=True)
class CloseReport:
    release_confirmed: bool
    incidents: tuple[Incident, ...] = ()
    stop: StopReport | None = None


class InstrumentError(RuntimeError):
    """Incident d'adaptateur ou refus du cycle de vie, avec preuves partielles."""

    def __init__(
        self,
        code: str,
        *,
        batch: Batch = Batch(),
        close_report: CloseReport | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.batch = batch
        self.close_report = close_report
