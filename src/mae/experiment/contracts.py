"""Configurations scellées et enregistrements du moteur expérimental."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256
from math import isfinite
from types import MappingProxyType

from mae.acquisition import AcquisitionReport, InstrumentCapture
from mae.instruments.contracts import (
    Configuration,
    Incident,
    InstrumentCapability,
    InstrumentIdentity,
    NativeValue,
    Origin,
    Scope,
    ScopeKind,
)

type Value = None | bool | int | float | str | tuple[Value, ...] | Mapping[str, Value]


def require_text(value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Texte non vide requis")


def require_integer(value: int, minimum: int = 0) -> None:
    if type(value) is not int or value < minimum:
        raise ValueError(f"Entier supérieur ou égal à {minimum} requis")


def freeze_value(value: object) -> Value:
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and isfinite(value):
        return value
    if isinstance(value, (tuple, list)):
        return tuple(freeze_value(item) for item in value)
    if isinstance(value, Mapping) and all(type(key) is str for key in value):
        return MappingProxyType(
            {key: freeze_value(item) for key, item in value.items()}
        )
    raise ValueError("Valeur typée invalide ou non finie")


def _canonical(value: object) -> object:
    if isinstance(value, Mapping):
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_canonical(item) for item in value]
    if is_dataclass(value):
        return {
            item.name: _canonical(getattr(value, item.name))
            for item in fields(value)
            if item.init
        }
    return value


def canonical_json(value: object) -> bytes:
    return json.dumps(
        _canonical(value), sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode("ascii")


@dataclass(frozen=True, slots=True)
class VersionedRef:
    name: str
    version: str

    def __post_init__(self) -> None:
        require_text(self.name)
        require_text(self.version)


class RunRole(StrEnum):
    WARMUP = "warmup"
    PILOT = "pilot"
    COMPARATIVE = "comparative"
    OFFICIAL = "official"


class RunOutcome(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class PhaseState(StrEnum):
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"


class Order(StrEnum):
    ALTERNATING = "alternating"
    RANDOMIZED = "randomized"


class ResourceMode(StrEnum):
    DECLARED = "declared"
    COOPERATIVE = "cooperative"


class CheckOutcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_RUN = "not_run"
    ERROR = "error"


MAX_REPETITION_INDEX = 2**53 - 1


@dataclass(frozen=True, slots=True)
class RepetitionPlan:
    warmups: int = 0
    pilots: int = 10
    comparative: int = 0
    official: int = 0
    order: Order = Order.ALTERNATING
    seed: int | None = None

    def __post_init__(self) -> None:
        counts = tuple(self.count(role) for role in RunRole)
        for count in counts:
            require_integer(count)
        if not any(counts) or max(counts) > MAX_REPETITION_INDEX + 1:
            raise ValueError("Plan de répétition hors limites")
        if not isinstance(self.order, Order):
            raise ValueError("Ordre de répétition inconnu")
        if self.order == Order.RANDOMIZED:
            require_integer(self.seed)
        elif self.seed is not None:
            raise ValueError("Une graine est réservée à l'ordre randomisé")

    def count(self, role: RunRole) -> int:
        return {
            RunRole.WARMUP: self.warmups,
            RunRole.PILOT: self.pilots,
            RunRole.COMPARATIVE: self.comparative,
            RunRole.OFFICIAL: self.official,
        }[role]


@dataclass(frozen=True, slots=True)
class Attempt:
    config_id: str
    role: RunRole
    index: int
    candidate_id: str | None = None

    def __post_init__(self) -> None:
        require_text(self.config_id)
        require_integer(self.index)
        if not isinstance(self.role, RunRole) or self.index > MAX_REPETITION_INDEX:
            raise ValueError("Rôle ou index de répétition invalide")
        if self.candidate_id is not None:
            require_text(self.candidate_id)
        elif self.role == RunRole.COMPARATIVE:
            raise ValueError("Une répétition comparative exige un candidat")


@dataclass(frozen=True, slots=True)
class OfficialAuthorization:
    """Garde-fou logiciel déclaratif lié à l'identité d'une configuration.

    L'authentification du responsable, la signature numérique, la preuve
    indépendante d'une autorisation humaine, les permissions système ou
    matérielles et la validation scientifique ou métrologique sont hors de
    sa portée. L'instanciation enregistre une déclaration de l'appelant.
    Tout essai physique officiel exige l'autorisation effective du responsable,
    obtenue séparément. Un run synthétique de rôle officiel reste une simulation.
    """

    config_id: str
    reason: str

    def __post_init__(self) -> None:
        require_text(self.config_id)
        require_text(self.reason)


@dataclass(frozen=True, slots=True)
class InstrumentPlan:
    source: VersionedRef
    quantities: tuple[str, ...]
    scope_kind: ScopeKind
    timeout_ns: int
    selection_reason: str
    required: bool = True
    scope_target: str | None = None
    settings: tuple[tuple[str, NativeValue], ...] = ()
    interruptible: bool = False

    def __post_init__(self) -> None:
        require_text(self.selection_reason)
        if not isinstance(self.source, VersionedRef):
            raise ValueError("Source instrumentale versionnée requise")
        if self.scope_target is not None:
            require_text(self.scope_target)
        if type(self.required) is not bool or type(self.interruptible) is not bool:
            raise ValueError("Options instrumentales booléennes requises")
        validated = self.configuration_for(
            tuple(self.quantities), Scope(self.scope_kind, self.source.name)
        )
        for quantity in validated.capability_ids:
            require_text(quantity)
        object.__setattr__(self, "quantities", validated.capability_ids)
        object.__setattr__(self, "settings", validated.settings)

    def configuration_for(self, ids: tuple[str, ...], scope: Scope) -> Configuration:
        return Configuration(
            ids, scope, self.timeout_ns, self.settings, self.interruptible
        )


@dataclass(frozen=True, slots=True)
class ResourceLimit:
    name: str
    unit: str
    maximum: int
    mode: ResourceMode = ResourceMode.DECLARED

    def __post_init__(self) -> None:
        require_text(self.name)
        require_text(self.unit)
        require_integer(self.maximum)
        if not isinstance(self.mode, ResourceMode):
            raise ValueError("Mode de limite inconnu")


@dataclass(frozen=True, slots=True)
class RunLimits:
    duration_ns: int
    max_operations: int
    max_samples: int
    resources: tuple[ResourceLimit, ...] = ()

    def __post_init__(self) -> None:
        require_integer(self.duration_ns, 1)
        require_integer(self.max_operations, 1)
        require_integer(self.max_samples)
        resources = tuple(self.resources)
        if not all(isinstance(item, ResourceLimit) for item in resources):
            raise ValueError("Limite de ressource invalide")
        if len({item.name for item in resources}) != len(resources):
            raise ValueError("Ressources distinctes requises")
        object.__setattr__(self, "resources", resources)


@dataclass(frozen=True, slots=True)
class PhasePlan:
    key: str
    role: str
    scope: Scope
    operation: VersionedRef | None = None
    parent: str | None = None
    overlap_group: str | None = None
    sample_before: bool = False
    sample_after: bool = False

    def __post_init__(self) -> None:
        require_text(self.key)
        require_text(self.role)
        if not isinstance(self.scope, Scope):
            raise ValueError("Périmètre de phase invalide")
        require_text(self.scope.target)
        if self.parent is None:
            if (
                not isinstance(self.operation, VersionedRef)
                or self.overlap_group is not None
            ):
                raise ValueError("Une phase racine séquentielle exige une opération")
        else:
            require_text(self.parent)
            if self.operation is not None:
                raise ValueError("Une sous-phase est pilotée par l'opération racine")
        if self.overlap_group is not None:
            require_text(self.overlap_group)
        if type(self.sample_before) is not bool or type(self.sample_after) is not bool:
            raise ValueError("Points de collecte invalides")


@dataclass(frozen=True, slots=True)
class ExperimentConfig:
    experiment: VersionedRef
    protocol: VersionedRef
    objective: str
    operations: tuple[VersionedRef, ...]
    inputs: Mapping[str, Value]
    parameters: Mapping[str, Value]
    expected: Value
    equivalence: VersionedRef
    phases: tuple[PhasePlan, ...]
    result_phase: str
    repetition: RepetitionPlan
    limits: RunLimits
    origin: Origin = Origin.SYNTHETIC
    instruments: tuple[InstrumentPlan, ...] = ()
    stop_criteria: tuple[VersionedRef, ...] = ()
    acceptance_criteria: tuple[VersionedRef, ...] = ()
    id: str = field(init=False)

    def __post_init__(self) -> None:
        require_text(self.objective)
        require_text(self.result_phase)
        if not all(
            isinstance(reference, VersionedRef)
            for reference in (self.experiment, self.protocol, self.equivalence)
        ):
            raise ValueError("Références versionnées requises")
        if (
            not isinstance(self.repetition, RepetitionPlan)
            or not isinstance(self.limits, RunLimits)
            or not isinstance(self.origin, Origin)
        ):
            raise ValueError("Plan de répétition, limites ou provenance invalides")
        for field_name in ("operations", "stop_criteria", "acceptance_criteria"):
            references = tuple(getattr(self, field_name))
            if not all(isinstance(item, VersionedRef) for item in references) or len(
                set(references)
            ) != len(references):
                raise ValueError("Références versionnées invalides ou dupliquées")
            object.__setattr__(self, field_name, references)
        for field_name in ("inputs", "parameters"):
            value = getattr(self, field_name)
            if not isinstance(value, Mapping):
                raise ValueError("Table d'entrées ou de paramètres requise")
            object.__setattr__(self, field_name, freeze_value(value))
        object.__setattr__(self, "expected", freeze_value(self.expected))

        phases = tuple(self.phases)
        roots = self._validate_phases(phases)
        instruments = tuple(self.instruments)
        if not all(isinstance(item, InstrumentPlan) for item in instruments):
            raise ValueError("Sélection instrumentale invalide")
        if len({item.source for item in instruments}) != len(instruments):
            raise ValueError("Sources instrumentales distinctes requises")
        samples = sum(phase.sample_before + phase.sample_after for phase in phases)
        if len(roots) > self.limits.max_operations or samples > self.limits.max_samples:
            raise ValueError("Plan d'expérience au-delà des limites du moteur")
        if samples and not instruments:
            raise ValueError("Une collecte planifiée exige un instrument")
        object.__setattr__(self, "phases", phases)
        object.__setattr__(self, "instruments", instruments)
        object.__setattr__(
            self, "id", "config-" + sha256(canonical_json(self)).hexdigest()
        )

    def _validate_phases(
        self, phases: tuple[PhasePlan, ...]
    ) -> dict[str, VersionedRef]:
        seen = set()
        roots = {}
        for phase in phases:
            if not isinstance(phase, PhasePlan) or phase.key in seen:
                raise ValueError("Phase invalide ou dupliquée")
            if phase.parent is not None and phase.parent not in seen:
                raise ValueError("Le parent doit précéder sa sous-phase")
            if phase.operation is not None:
                roots[phase.key] = phase.operation
            seen.add(phase.key)
        if self.result_phase not in roots or set(roots.values()) != set(
            self.operations
        ):
            raise ValueError("Phase de résultat ou opérations autorisées incohérentes")
        return roots


@dataclass(frozen=True, slots=True)
class PhaseRecord:
    id: str
    run_id: str
    key: str
    role: str
    scope: Scope
    started_ns: int | None
    ended_ns: int | None
    state: PhaseState
    reason: str | None = None
    parent_id: str | None = None
    candidate_id: str | None = None
    overlap_group: str | None = None
    attribution: str | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        for text in (self.id, self.run_id, self.key, self.role):
            require_text(text)
        _validate_bounds(self.started_ns, self.ended_ns)
        if self.state == PhaseState.COMPLETE:
            if self.ended_ns is None or self.reason is not None:
                raise ValueError(
                    "Phase complète sans bornes ou avec motif d'incomplétude"
                )
        elif self.state != PhaseState.INCOMPLETE or not self.reason:
            raise ValueError("Motif requis pour une phase incomplète")


def _validate_bounds(start: int | None, end: int | None) -> None:
    if start is not None and type(start) is not int:
        raise ValueError("Borne monotone initiale entière requise")
    if end is not None and (type(end) is not int or start is None or end < start):
        raise ValueError("Borne monotone finale incohérente")


@dataclass(frozen=True, slots=True)
class CheckResult:
    rule: VersionedRef
    outcome: CheckOutcome
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class OperationResult:
    phase_id: str
    value: Value

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", freeze_value(self.value))


@dataclass(frozen=True, slots=True)
class InstrumentRecord:
    plan: InstrumentPlan
    probe_incidents: tuple[Incident, ...]
    identity: InstrumentIdentity | None = None
    capabilities: tuple[InstrumentCapability, ...] = ()
    requested_configuration: Configuration | None = None
    capture: InstrumentCapture | None = None


@dataclass(frozen=True, slots=True)
class RunRecord:
    id: str
    attempt: Attempt
    environment_id: str
    origin: Origin
    observed_at: datetime
    clock_domain_id: str
    started_ns: int | None
    ended_ns: int | None
    phases: tuple[PhaseRecord, ...]
    instruments: tuple[InstrumentRecord, ...]
    acquisition: AcquisitionReport | None
    incidents: tuple[Incident, ...]
    outcome: RunOutcome
    reason: str | None
    results: tuple[OperationResult, ...]
    equivalence: CheckResult
    acceptance: tuple[CheckResult, ...]
    resource_usage: tuple[tuple[str, int], ...]
    official_authorization: OfficialAuthorization | None = None

    def __post_init__(self) -> None:
        for label in (self.id, self.environment_id, self.clock_domain_id):
            require_text(label)
        if not isinstance(self.origin, Origin) or not isinstance(
            self.outcome, RunOutcome
        ):
            raise ValueError("Provenance ou issue terminale invalide")
        for field_name in (
            "phases",
            "instruments",
            "incidents",
            "results",
            "acceptance",
        ):
            object.__setattr__(self, field_name, tuple(getattr(self, field_name)))
        object.__setattr__(
            self, "resource_usage", tuple(tuple(item) for item in self.resource_usage)
        )
        if self.attempt.role == RunRole.OFFICIAL:
            if (
                self.official_authorization is None
                or self.official_authorization.config_id != self.config_id
            ):
                raise ValueError("Autorisation du run officiel incohérente")
        elif self.official_authorization is not None:
            raise ValueError("Autorisation officielle associée à un autre rôle")
        if self.observed_at.utcoffset() != timedelta(0):
            raise ValueError("Date UTC requise")
        _validate_bounds(self.started_ns, self.ended_ns)
        if self.started_ns is None and self.phases:
            raise ValueError("Un run sans démarrage ne possède aucune phase")
        if self.outcome == RunOutcome.COMPLETED:
            if (
                self.ended_ns is None
                or not self.phases
                or self.reason is not None
                or any(phase.state != PhaseState.COMPLETE for phase in self.phases)
            ):
                raise ValueError("Run terminé sans clôture complète")
        elif not self.reason:
            raise ValueError("Motif requis pour un run échoué ou interrompu")
        if self.acquisition is not None and (
            self.acquisition.run_id != self.id or self.acquisition.origin != self.origin
        ):
            raise ValueError("Rapport d'acquisition étranger au run")
        phases = {}
        keys = set()
        for phase in self.phases:
            if (
                phase.id in phases
                or phase.key in keys
                or phase.run_id != self.id
                or phase.candidate_id != self.attempt.candidate_id
            ):
                raise ValueError("Références de phase incohérentes")
            if phase.parent_id is None:
                self._validate_window(phase, self.started_ns, self.ended_ns)
            else:
                parent = phases.get(phase.parent_id)
                if parent is None:
                    raise ValueError("Référence parent invalide")
                self._validate_window(phase, parent.started_ns, parent.ended_ns)
            phases[phase.id] = phase
            keys.add(phase.key)
        result_ids = {result.phase_id for result in self.results}
        if len(result_ids) != len(self.results) or not result_ids <= phases.keys():
            raise ValueError("Résultats liés à des phases absentes ou dupliquées")

    @staticmethod
    def _validate_window(
        phase: PhaseRecord, start: int | None, end: int | None
    ) -> None:
        for bound in (phase.started_ns, phase.ended_ns):
            if bound is not None and (
                start is None or bound < start or (end is not None and bound > end)
            ):
                raise ValueError("Borne de phase hors du périmètre temporel")

    @property
    def config_id(self) -> str:
        return self.attempt.config_id

    @property
    def cleanup_pending(self) -> bool:
        return self.acquisition is not None and not self.acquisition.closed
