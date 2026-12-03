"""Configurations pilotes et jeux réduits des sept protocoles."""

from collections.abc import Mapping
from enum import StrEnum

from mae.experiment import (
    ExperimentConfig,
    InstrumentPlan,
    Order,
    PhasePlan,
    RepetitionPlan,
    ResourceLimit,
    ResourceMode,
    RunLimits,
    VersionedRef,
)
from mae.experiment.contracts import Value
from mae.instruments.contracts import Origin, Scope, ScopeKind

KIB = 1024
MIB = KIB * KIB
SECOND = 10**9
STORAGE = (16 * MIB, 32 * MIB, 64 * MIB)
FILES = (MIB, 16 * MIB, 64 * MIB)
SUM_INPUTS = (10_000, 100_000, 1_000_000, 10_000_000)
TABLES = (1_000, 10_000, 100_000)
BUFFERS = (4 * KIB, 16 * KIB, 64 * KIB, 256 * KIB, MIB, 4 * MIB)
BASELINE = 64 * KIB
ENERGY_PHASES = ("initial_rest", "cpu_activity", "intermediate_rest", "memory_activity")
COPY_PHASES = ("prepare", "copy", "verify")
INTEGRATED_PHASES = (
    "generate",
    "load",
    "copy",
    "transform",
    "table",
    "to_csv",
    "from_csv",
    "verify",
)
GENERATOR = "byte-cycle-251/1"
CACHE_POLICY = "source generated before copy; normal OS cache; no flush or eviction"
COPY_END = "return after destination and source streams close; no fsync"
COMPARISON = "median of complete, equivalent pilot copy phases in integer nanoseconds/1"
EQUIVALENCE = VersionedRef("mae.protocol_reference", "1")
ACCEPTANCE = VersionedRef("mae.protocol_execution", "1")
ELAPSED = VersionedRef("mae.python_elapsed", "1")
CPU_TIME = VersionedRef("mae.python_cpu", "1")


class Profile(StrEnum):
    PILOT = "pilot_reference"
    REDUCED = "reduced_software_test"


class Protocol(StrEnum):
    STORAGE = "EXP-01"
    MOVEMENT = "EXP-02"
    TRANSFORMATION = "EXP-03"
    CONVERSION = "EXP-04"
    SEARCH = "EXP-05"
    ENERGY = "EXP-06"
    INTEGRATED = "EXP-07"


OBSERVATIONS = {
    Protocol.STORAGE: ("process_resident_memory",),
    Protocol.MOVEMENT: ("interface_bytes", "elapsed_time_counter"),
    Protocol.TRANSFORMATION: (
        "elapsed_time_counter",
        "process_cpu_time_counter",
        "cycles",
        "instructions",
    ),
    Protocol.CONVERSION: (
        "elapsed_time_counter",
        "process_resident_memory",
        "interface_bytes",
    ),
    Protocol.SEARCH: (
        "elapsed_time_counter",
        "process_cpu_time_counter",
        "interface_bytes",
    ),
    Protocol.ENERGY: ("energy", "power"),
    Protocol.INTEGRATED: (
        "energy",
        "power",
        "elapsed_time_counter",
        "process_cpu_time_counter",
        "process_resident_memory",
        "interface_bytes",
    ),
}
OBJECTIVES = {
    Protocol.STORAGE: "Observer une allocation, le toucher des pages et la libération logique",
    Protocol.MOVEMENT: "Copier un contenu déterministe et vérifier les preuves d'identité",
    Protocol.TRANSFORMATION: "Comparer deux méthodes de somme entière exacte",
    Protocol.CONVERSION: "Vérifier un aller-retour tabulaire avec conservation des types",
    Protocol.SEARCH: "Comparer six tampons et préparer un retest indépendant",
    Protocol.ENERGY: "Encadrer quatre activités par une acquisition énergétique",
    Protocol.INTEGRATED: "Relier les opérations intégrées, la recherche et le retest indépendant",
}


def clock_plans() -> tuple[InstrumentPlan, ...]:
    return (
        InstrumentPlan(
            ELAPSED,
            ("elapsed_time_counter",),
            ScopeKind.SOFTWARE,
            SECOND,
            "Compteur portable de temps écoulé",
            required=False,
        ),
        InstrumentPlan(
            CPU_TIME,
            ("process_cpu_time_counter",),
            ScopeKind.PROCESS,
            SECOND,
            "Compteur portable CPU du processus courant",
            required=False,
        ),
    )


def _plan(profile: Profile, *, warmup: bool, seed: int | None) -> RepetitionPlan:
    reduced = profile == Profile.REDUCED
    return RepetitionPlan(
        warmups=3 if warmup and not reduced else 0,
        pilots=1 if reduced else 10,
        order=Order.ALTERNATING if seed is None else Order.RANDOMIZED,
        seed=seed,
    )


def _config(
    protocol: Protocol,
    profile: Profile,
    origin: Origin,
    instrument_plans: tuple[InstrumentPlan, ...],
    key: str,
    workload: str,
    phases: tuple[str, ...],
    parameters: Mapping[str, Value],
    reference: Mapping[str, Value],
    limits: tuple[ResourceLimit, ...],
    plan: RepetitionPlan,
) -> ExperimentConfig:
    operation = VersionedRef(f"mae.{workload}", "1")
    scope = Scope(ScopeKind.SOFTWARE, "opérations internes MAE")
    scheduled = [
        PhasePlan(
            "work",
            key,
            scope,
            operation,
            sample_before=bool(instrument_plans),
            sample_after=bool(instrument_plans),
        )
    ]
    # Les points intérieurs jalonnent les opérations sans attribuer les lectures.
    scheduled.extend(
        PhasePlan(
            phase, phase, scope, parent="work", sample_after=bool(instrument_plans)
        )
        for phase in phases
    )
    if workload == "energy":
        scheduled.extend(
            PhasePlan(
                f"{phase}_midpoint",
                "acquisition_marker",
                scope,
                parent=phase,
                sample_after=bool(instrument_plans),
            )
            for phase in phases
        )
    return ExperimentConfig(
        experiment=VersionedRef(f"{protocol.value}/{key}", "1"),
        protocol=VersionedRef(protocol.value, "1"),
        objective=OBJECTIVES[protocol],
        operations=(operation,),
        inputs={
            "profile": profile.value,
            "observations_requested": OBSERVATIONS[protocol],
            "stop_policy": "cooperative_cancellation_or_engine_limits",
        },
        parameters=parameters,
        expected=reference,
        equivalence=EQUIVALENCE,
        phases=tuple(scheduled),
        result_phase="work",
        repetition=plan,
        origin=origin,
        instruments=instrument_plans,
        acceptance_criteria=(ACCEPTANCE,),
        limits=RunLimits(
            240 * SECOND,
            1,
            sum(phase.sample_before + phase.sample_after for phase in scheduled),
            limits,
        ),
    )


def _cap(name: str, amount: int, unit: str = "B") -> ResourceLimit:
    return ResourceLimit(name, unit, amount, ResourceMode.COOPERATIVE)


def cases(
    protocol: Protocol,
    profile: Profile,
    origin: Origin,
    instruments: tuple[InstrumentPlan, ...],
    seed: int | None,
) -> dict[str, ExperimentConfig]:
    reduced = profile == Profile.REDUCED
    plan = _plan(
        profile, warmup=protocol not in (Protocol.STORAGE, Protocol.ENERGY), seed=seed
    )

    def build(key, work, phases, parameters, expected, limits=()):
        return _config(
            protocol,
            profile,
            origin,
            instruments,
            key,
            work,
            phases,
            parameters,
            expected,
            limits,
            plan,
        )

    if protocol == Protocol.STORAGE:
        hold = SECOND // 100 if reduced else 5 * SECOND
        return {
            str(size): build(
                "storage",
                "storage",
                ("allocate", "touch", "hold", "release"),
                {"size": size, "hold_ns": hold},
                {"size": size, "hold_ns": hold},
                (_cap("logical_memory", size),),
            )
            for size in ((4096, 8192, 16384) if reduced else STORAGE)
        }
    if protocol == Protocol.MOVEMENT:
        return {
            str(size): copy_case(
                protocol, profile, origin, instruments, seed, size, BASELINE, "movement"
            )
            for size in ((257, 2048, 8201) if reduced else FILES)
        }
    if protocol == Protocol.TRANSFORMATION:
        return {
            f"{n}/{method}": build(
                method,
                "sum",
                ("transform",),
                {"n": n, "method": method},
                {"sum": n * (n + 1) // 2},
                (_cap("terms", n, "terms"),),
            )
            for n in ((17, 47, 351, 801) if reduced else SUM_INPUTS)
            for method in ("loop", "formula")
        }
    if protocol == Protocol.CONVERSION:
        return {
            str(count): build(
                "conversion",
                "conversion",
                ("prepare", "to_csv", "from_csv", "verify"),
                {"count": count},
                {"count": count},
                (_cap("records", count, "records"),),
            )
            for count in ((8, 12, 24) if reduced else TABLES)
        }
    if protocol == Protocol.SEARCH:
        size = search_size(profile)
        return {
            str(buffer): copy_case(
                protocol, profile, origin, instruments, seed, size, buffer, "research"
            )
            for buffer in BUFFERS
        }
    if protocol == Protocol.ENERGY:
        phase_ns = SECOND // 100 if reduced else 30 * SECOND
        memory = 4096 if reduced else MIB
        return {
            "energy": build(
                "energy",
                "energy",
                ENERGY_PHASES,
                {"phase_ns": phase_ns, "memory_bytes": memory},
                {"phase_ns": phase_ns, "activities": ENERGY_PHASES},
                (_cap("logical_memory", memory),),
            )
        }
    size = search_size(profile)
    count = 8 if reduced else 1000
    return {
        "integrated": build(
            "integrated",
            "integrated",
            INTEGRATED_PHASES,
            {
                "size": size,
                "count": count,
                "buffer": BASELINE,
                "generator": GENERATOR,
                "cache": CACHE_POLICY,
                "copy_end": COPY_END,
            },
            {"size": size, "count": count, "sum": byte_sum(size)},
            (
                _cap("file_writes", 2 * size),
                _cap("logical_memory", size),
                _cap("records", count, "records"),
            ),
        )
    }


def search_size(profile: Profile) -> int:
    return 32 * KIB + 17 if profile == Profile.REDUCED else 16 * MIB


def byte_sum(size: int) -> int:
    periods, tail = divmod(size, 251)
    return periods * (250 * 251 // 2) + tail * (tail - 1) // 2


def copy_case(
    protocol: Protocol,
    profile: Profile,
    origin: Origin,
    instruments: tuple[InstrumentPlan, ...],
    seed: int | None,
    size: int,
    buffer: int,
    purpose: str,
) -> ExperimentConfig:
    return _config(
        protocol,
        profile,
        origin,
        instruments,
        purpose,
        "copy",
        COPY_PHASES,
        {
            "size": size,
            "buffer": buffer,
            "generator": GENERATOR,
            "cache": CACHE_POLICY,
            "copy_end": COPY_END,
            "baseline_buffer": BASELINE,
            "comparison": COMPARISON,
            "purpose": purpose,
        },
        {"size": size},
        (_cap("file_writes", 2 * size),),
        _plan(profile, warmup=True, seed=seed),
    )
