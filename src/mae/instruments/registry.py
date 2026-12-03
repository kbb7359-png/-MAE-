"""Catalogue des capacités sondées et sélection explicite, sans classement."""

from dataclasses import dataclass

from mae.instruments.base import Instrument
from mae.instruments.contracts import (
    InstrumentCapability,
    InstrumentError,
    Origin,
    Scope,
)
from mae.models import DetectionStatus, PermissionStatus


@dataclass(frozen=True, slots=True)
class SelectionRequest:
    quantity: str
    scope: Scope
    environment_id: str
    origin: Origin = Origin.REAL


@dataclass(frozen=True, slots=True)
class SelectionDecision:
    capability: InstrumentCapability
    selected: bool
    reasons: tuple[str, ...]


class InstrumentRegistry:
    """L'appelant gère l'enregistrement; la sélection n'ouvre aucune ressource."""

    def __init__(self) -> None:
        self._entries: dict[
            str, tuple[Instrument, tuple[InstrumentCapability, ...]]
        ] = {}

    def register(self, instrument: Instrument) -> None:
        """Enregistrer une instance sondée ou actualiser son inventaire."""
        identifier = instrument.identity.id
        entry = self._entries.get(identifier)
        if entry is not None and entry[0] is not instrument:
            raise ValueError("Identifiant d'instrument déjà enregistré")
        capabilities = instrument.capabilities()
        existing_ids = {
            capability.id
            for other_id, (_, inventory) in self._entries.items()
            if other_id != identifier
            for capability in inventory
        }
        if any(capability.id in existing_ids for capability in capabilities):
            raise ValueError("Identifiant de capacité déjà enregistré")
        self._entries[identifier] = (instrument, capabilities)

    def inventory(self) -> tuple[InstrumentCapability, ...]:
        """Retourner les instantanés enregistrés, y compris les refus de sondage."""
        return tuple(
            capability
            for _, capabilities in self._entries.values()
            for capability in capabilities
        )

    def select(self, request: SelectionRequest) -> tuple[SelectionDecision, ...]:
        decisions = []
        for instrument, recorded in self._entries.values():
            try:
                current = instrument.capabilities()
            except InstrumentError:
                current = ()
            for capability in recorded:
                checks = (
                    (capability in current, "stale_or_closed"),
                    (
                        capability.environment_id == request.environment_id,
                        "environment_mismatch",
                    ),
                    (capability.quantity == request.quantity, "quantity_mismatch"),
                    (capability.scope == request.scope, "scope_mismatch"),
                    (capability.instrument.origin == request.origin, "origin_mismatch"),
                    (
                        capability.availability == DetectionStatus.VERIFIED,
                        "capability_unavailable",
                    ),
                    (
                        capability.permission == PermissionStatus.ALLOWED,
                        "permission_denied"
                        if capability.permission == PermissionStatus.DENIED
                        else "permission_unverified",
                    ),
                )
                rejected = tuple(reason for accepted, reason in checks if not accepted)
                decisions.append(
                    SelectionDecision(
                        capability, not rejected, rejected or ("request_matched",)
                    )
                )
        return tuple(decisions)
