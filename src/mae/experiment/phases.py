"""Marqueurs de phases sans attribution implicite des lectures."""

from mae.experiment.contracts import PhasePlan, PhaseRecord, PhaseState


class PhaseTimeline:
    def __init__(self, plans: tuple[PhasePlan, ...], run_id: str) -> None:
        self.plans = {plan.key: plan for plan in plans}
        self.ids = {
            plan.key: f"{run_id}:phase:{index}" for index, plan in enumerate(plans)
        }
        self.paths: dict[str, tuple[str, ...]] = {}
        for plan in plans:
            parent = self.paths[plan.parent] if plan.parent is not None else ()
            self.paths[plan.key] = (*parent, plan.key)
        self.starts: dict[str, int] = {}
        self.ends: dict[str, int] = {}
        self.active: set[str] = set()

    def check_begin(self, key: str) -> None:
        plan = self.plans[key]
        if key in self.starts or (
            plan.parent is not None and plan.parent not in self.active
        ):
            raise ValueError("Phase déjà ouverte ou parent inactif")
        for previous in self.plans.values():
            if previous.key == key:
                break
            if previous.parent == plan.parent and previous.key not in self.starts:
                raise ValueError("Ordre de démarrage des phases incohérent")
        if any(not self._can_overlap(key, other) for other in self.active):
            raise ValueError("Chevauchement de phases non prévu")

    def _can_overlap(self, left: str, right: str) -> bool:
        for a, b in zip(self.paths[left], self.paths[right]):
            if a != b:
                group = self.plans[a].overlap_group
                return group is not None and group == self.plans[b].overlap_group
        return True  # Une sous-phase appartient à la fenêtre de son parent.

    def begin(self, key: str, now_ns: int) -> None:
        self.starts[key] = now_ns
        self.active.add(key)

    def check_end(self, key: str) -> None:
        if key not in self.active or any(
            key in self.paths[other][:-1] for other in self.active
        ):
            raise ValueError("Phase inactive ou sous-phase encore ouverte")

    def end(self, key: str, now_ns: int) -> None:
        self.ends[key] = now_ns
        self.active.remove(key)

    def records(
        self, run_id: str, candidate_id: str | None, reason: str | None
    ) -> tuple[PhaseRecord, ...]:
        return tuple(
            PhaseRecord(
                self.ids[plan.key],
                run_id,
                plan.key,
                plan.role,
                plan.scope,
                self.starts.get(plan.key),
                self.ends.get(plan.key),
                PhaseState.COMPLETE if plan.key in self.ends else PhaseState.INCOMPLETE,
                None if plan.key in self.ends else reason or "missing_phase_marker",
                self.ids.get(plan.parent),
                candidate_id,
                plan.overlap_group,
            )
            for plan in self.plans.values()
        )
