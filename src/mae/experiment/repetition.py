"""Planification déterministe des tentatives par rôle et candidat."""

from collections.abc import Iterator, Mapping
from hashlib import sha256

from mae.experiment.contracts import (
    Attempt,
    ExperimentConfig,
    Order,
    RunRole,
    canonical_json,
    require_text,
)


def schedule_attempts(candidates: Mapping[str, ExperimentConfig]) -> Iterator[Attempt]:
    """Alterner par rotation ou classer par hachage du couple graine et candidat."""
    if not candidates:
        raise ValueError("Au moins un candidat requis")
    for candidate in candidates:
        require_text(candidate)
    ids = sorted(candidates)
    configurations = {candidate: candidates[candidate].id for candidate in ids}
    plan = candidates[ids[0]].repetition
    if any(config.repetition != plan for config in candidates.values()):
        raise ValueError("Les candidats doivent partager le même plan de répétition")
    if len({config.origin for config in candidates.values()}) != 1:
        raise ValueError("Une série exige une provenance homogène")
    if plan.comparative and len(ids) < 2:
        raise ValueError("Deux candidats sont requis pour une série comparative")

    def attempts() -> Iterator[Attempt]:
        for role in RunRole:
            for index in range(plan.count(role)):
                if plan.order == Order.ALTERNATING:
                    offset = index % len(ids)
                    ordered = ids[offset:] + ids[:offset]
                else:
                    ordered = sorted(
                        ids,
                        key=lambda candidate: sha256(
                            canonical_json((plan.seed, role, index, candidate))
                        ).digest(),
                    )
                for candidate in ordered:
                    yield Attempt(configurations[candidate], role, index, candidate)

    return attempts()
