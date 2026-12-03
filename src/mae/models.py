"""Structures immuables du profil d'environnement."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class DetectionStatus(StrEnum):
    """Statut de la lecture à la source déclarée par l'observation."""

    VERIFIED = "verified"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"
    UNSUPPORTED = "unsupported"
    ERROR = "error"


class PermissionStatus(StrEnum):
    """ALLOWED indique la réussite de la seule opération de lecture concernée."""

    ALLOWED = "allowed"
    DENIED = "denied"
    UNKNOWN = "unknown"


class ExecutionContext(StrEnum):
    LOCAL = "local"
    CLOUD = "cloud"


@dataclass(frozen=True, slots=True)
class Observation[T]:
    status: DetectionStatus
    source: str
    value: T | None = None
    reason: str | None = None
    permission: PermissionStatus = PermissionStatus.UNKNOWN

    def __post_init__(self) -> None:
        if not self.source:
            raise ValueError("Source obligatoire")
        if self.status == DetectionStatus.VERIFIED:
            if self.value is None or self.reason is not None:
                raise ValueError(
                    "Une observation vérifiée exige une valeur sans motif d'échec"
                )
            if self.permission == PermissionStatus.DENIED:
                raise ValueError("Une observation vérifiée ne peut pas être refusée")
        elif self.value is not None or not self.reason:
            raise ValueError(
                "Une observation sans preuve exige un motif et aucune valeur"
            )


@dataclass(frozen=True, slots=True)
class MemoryResources:
    total_bytes: int
    available_bytes: int | None

    def __post_init__(self) -> None:
        if self.total_bytes <= 0 or (
            self.available_bytes is not None
            and not 0 <= self.available_bytes <= self.total_bytes
        ):
            raise ValueError("Quantités de mémoire incohérentes")


@dataclass(frozen=True, slots=True)
class MechanismStatus:
    name: str
    status: DetectionStatus
    source: str
    permission: PermissionStatus
    limitation: str


@dataclass(frozen=True, slots=True)
class EnvironmentProfile:
    id: str
    observed_at: datetime
    os_name: Observation[str]
    os_version: Observation[str]
    system_architecture: Observation[str]
    process_bits: Observation[int]
    python_platform: Observation[str]
    python_implementation: Observation[str]
    python_version: Observation[str]
    mae_version: Observation[str]
    processor: Observation[str]
    usable_logical_cpus: Observation[int]
    memory: Observation[MemoryResources]
    execution_context: Observation[ExecutionContext]
    mechanisms: tuple[MechanismStatus, ...]
