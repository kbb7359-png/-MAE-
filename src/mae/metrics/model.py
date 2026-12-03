"""Contrats scellés des résultats et traces scientifiques (D05)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from hashlib import sha256
from math import isfinite

from mae.instruments.contracts import Origin, Scope

type Number = int | float | Decimal | Fraction


class Category(StrEnum):
    STORAGE = "F01"
    MOVEMENT = "F02"
    TRANSFORMATION = "F03"
    CONVERSION = "F04"
    SEARCH = "F05"
    ENERGY = "F06"


class Status(StrEnum):
    MEASURED = "measured"
    CALCULATED = "calculated"
    ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"
    NOT_APPLICABLE = "not_applicable"


class CoverageKind(StrEnum):
    UNESTABLISHED = "unestablished"
    POINTS = "points"
    PARTIAL = "partial"
    COMPLETE = "complete"


@dataclass(frozen=True, slots=True)
class Window:
    clock_domain_id: str
    start_ns: int
    end_ns: int

    def __post_init__(self) -> None:
        if (
            not self.clock_domain_id
            or type(self.start_ns) is not int
            or type(self.end_ns) is not int
            or self.end_ns < self.start_ns
        ):
            raise ValueError("Fenêtre monotone invalide")

    def contains(self, other: Window) -> bool:
        return (
            self.clock_domain_id == other.clock_domain_id
            and self.start_ns <= other.start_ns <= other.end_ns <= self.end_ns
        )

    @property
    def duration_ns(self) -> int:
        return self.end_ns - self.start_ns


@dataclass(frozen=True, slots=True)
class Coverage:
    kind: CoverageKind = CoverageKind.UNESTABLISHED
    windows: tuple[Window, ...] = ()
    requested: Window | None = None

    def __post_init__(self) -> None:
        windows = tuple(self.windows)
        if not isinstance(self.kind, CoverageKind) or (
            self.kind == CoverageKind.UNESTABLISHED and windows
        ):
            raise ValueError("Type de couverture incohérent")
        if any(
            a.clock_domain_id != b.clock_domain_id or b.start_ns < a.end_ns
            for a, b in zip(windows, windows[1:])
        ):
            raise ValueError("Fenêtres de couverture incompatibles ou recouvrantes")
        if self.requested is not None and any(
            not self.requested.contains(window) for window in windows
        ):
            raise ValueError("Couverture hors fenêtre demandée")
        if self.kind == CoverageKind.COMPLETE and (
            not windows
            or (
                self.requested is not None
                and (
                    windows[0].start_ns != self.requested.start_ns
                    or windows[-1].end_ns != self.requested.end_ns
                    or sum(window.duration_ns for window in windows)
                    != self.requested.duration_ns
                )
            )
            or any(a.end_ns != b.start_ns for a, b in zip(windows, windows[1:]))
        ):
            raise ValueError("Couverture complète incohérente")
        if self.kind == CoverageKind.POINTS and any(
            window.duration_ns for window in windows
        ):
            raise ValueError("Une couverture ponctuelle exige des points")
        object.__setattr__(self, "windows", windows)

    @property
    def duration_ns(self) -> int:
        return sum(window.duration_ns for window in self.windows)


@dataclass(frozen=True, slots=True)
class Reference:
    kind: str
    id: str
    run_id: str | None = None
    phase_id: str | None = None
    capability_id: str | None = None

    def __post_init__(self) -> None:
        if (
            not self.kind
            or not self.id
            or (self.phase_id is not None and not self.run_id)
        ):
            raise ValueError("Référence incomplète")


@dataclass(frozen=True, slots=True)
class TraceInput:
    role: str
    unit: str
    value: Number | str | None
    origins: tuple[Origin, ...] = ()
    reference: Reference | None = None
    used: bool = True

    def __post_init__(self) -> None:
        if (
            not self.role
            or not self.unit
            or any(not isinstance(origin, Origin) for origin in self.origins)
        ):
            raise ValueError("Entrée de trace incohérente")
        if self.origins and self.reference is None:
            raise ValueError("Référence requise pour une observation")
        object.__setattr__(self, "origins", tuple(sorted(set(self.origins))))


@dataclass(frozen=True, slots=True)
class CalculationTrace:
    id: str
    method: str
    version: str
    formula: str
    inputs: tuple[TraceInput, ...]
    hypotheses: tuple[str, ...]
    steps: tuple[str, ...]
    numeric_policy: str
    output_unit: str
    exact_value: Fraction | None
    reason: str | None

    def __post_init__(self) -> None:
        for field in ("inputs", "hypotheses", "steps"):
            object.__setattr__(self, field, tuple(getattr(self, field)))
        if not all(
            (
                self.id,
                self.method,
                self.version,
                self.formula,
                self.inputs,
                self.numeric_policy,
                self.output_unit,
            )
        ):
            raise ValueError("Trace de calcul incomplète")

    @property
    def provenance(self) -> tuple[Origin, ...]:
        return tuple(
            sorted(
                {origin for item in self.inputs if item.used for origin in item.origins}
            )
        )


@dataclass(frozen=True, slots=True)
class MetricResult:
    id: str
    category: Category
    quantity: str
    definition: str
    value: int | Decimal | None
    unit: str
    status: Status
    scope: Scope
    coverage: Coverage
    trace: CalculationTrace
    limits: tuple[str, ...]
    reason: str | None = None

    def __post_init__(self) -> None:
        if (
            not self.id
            or not self.quantity
            or not self.definition
            or not isinstance(self.category, Category)
            or not isinstance(self.status, Status)
        ):
            raise ValueError("Résultat métrique incomplet")
        object.__setattr__(self, "limits", tuple(self.limits))
        if self.status in (Status.UNAVAILABLE, Status.NOT_APPLICABLE):
            if (
                self.value is not None
                or not self.reason
                or self.trace.exact_value is not None
            ):
                raise ValueError("Une absence exige un motif et aucune valeur")
        elif (
            self.value is None
            or self.reason is not None
            or self.trace.exact_value is None
        ):
            raise ValueError("Résultat numérique sans valeur ou avec motif d'absence")
        if self.unit != self.trace.output_unit or self.reason != self.trace.reason:
            raise ValueError("Résultat et trace incohérents")

    @property
    def references(self) -> tuple[Reference, ...]:
        return tuple(
            dict.fromkeys(
                item.reference
                for item in self.trace.inputs
                if item.reference is not None
            )
        )

    @property
    def provenance(self) -> str | None:
        origins = self.trace.provenance
        if len(origins) > 1:
            return "mixed"
        return origins[0].value if origins else None

    @property
    def run_ids(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                ref.run_id for ref in self.references if ref.run_id is not None
            )
        )


UNITS = {
    "B": ("B", 1),
    "Kio": ("B", 1024),
    "Mio": ("B", 1024**2),
    "Gio": ("B", 1024**3),
    "Go": ("B", 10**9),
    "s": ("s", 1),
    "ms": ("s", Fraction(1, 1000)),
    "ns": ("s", Fraction(1, 10**9)),
    "J": ("J", 1),
    "mJ": ("J", Fraction(1, 1000)),
    "µJ": ("J", Fraction(1, 10**6)),
    "uJ": ("J", Fraction(1, 10**6)),
    "Wh": ("J", 3600),
    "kWh": ("J", 3600000),
    "W": ("W", 1),
    "mW": ("W", Fraction(1, 1000)),
    "cycles": ("cycles", 1),
    "instructions": ("instructions", 1),
    "operations": ("operations", 1),
    "allocations": ("allocations", 1),
    "candidats": ("candidats", 1),
    "1": ("1", 1),
}
INTEGER_UNITS = {
    "B",
    "cycles",
    "instructions",
    "operations",
    "allocations",
    "candidats",
}
NUMERIC_POLICY = "Rationnels exacts, flottants natifs représentés par leur valeur binaire exacte, restitution décimale à 34 chiffres significatifs au pair; entiers exacts."


def rational(value: Number) -> Fraction:
    if type(value) is int or isinstance(value, Fraction):
        return Fraction(value)
    if (type(value) is float and isfinite(value)) or (
        isinstance(value, Decimal) and value.is_finite()
    ):
        return Fraction(value)
    raise ValueError("Valeur numérique invalide")


def normalize(value: Number, native_unit: str, unit: str) -> Fraction:
    target, scale = UNITS.get(native_unit, (None, None))
    if target != unit:
        raise ValueError("Unité incompatible")
    converted = rational(value) * scale
    if converted < 0 or (unit in INTEGER_UNITS and converted.denominator != 1):
        raise ValueError("Valeur hors domaine")
    return converted


def unit_factor(native_unit: str, unit: str) -> TraceInput:
    target, scale = UNITS.get(native_unit, (None, None))
    return TraceInput(
        "facteur_unité", f"{unit}/{native_unit}", scale if target == unit else None
    )


def _display(value: Fraction) -> int | Decimal:
    if value.denominator == 1:
        return value.numerator
    with localcontext(
        Context(prec=34, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)
    ):
        return Decimal(value.numerator) / Decimal(value.denominator)


def result(
    category: Category,
    quantity: str,
    definition: str,
    unit: str,
    scope: Scope,
    *,
    method: str,
    formula: str,
    value: Number | None = None,
    inputs: tuple[TraceInput, ...] = (),
    coverage: Coverage = Coverage(),
    status: Status = Status.CALCULATED,
    reason: str | None = None,
    hypotheses: tuple[str, ...] = (),
    steps: tuple[str, ...] = (),
    limits: tuple[str, ...] = (),
) -> MetricResult:
    exact = rational(value) if value is not None else None
    if reason is not None and status != Status.NOT_APPLICABLE:
        status = Status.UNAVAILABLE
    inputs = tuple(inputs) or (TraceInput("disponibilité", "1", None),)
    key = repr(
        (
            category,
            quantity,
            definition,
            unit,
            scope,
            method,
            formula,
            exact,
            inputs,
            coverage,
            status,
            reason,
            hypotheses,
            steps,
            limits,
        )
    )
    digest = sha256(key.encode("utf-8")).hexdigest()
    trace = CalculationTrace(
        f"trace-{digest}",
        method,
        "1",
        formula,
        inputs,
        tuple(hypotheses),
        tuple(steps) or (formula,),
        NUMERIC_POLICY,
        unit,
        exact,
        reason,
    )
    metric_limits = tuple(limits) + ("Incertitude métrologique non évaluée en D05.",)
    if not trace.provenance:
        metric_limits += ("Aucune observation de provenance établie.",)
    return MetricResult(
        f"metric-{digest}",
        category,
        quantity,
        definition,
        _display(exact) if exact is not None else None,
        unit,
        status,
        scope,
        coverage,
        trace,
        metric_limits,
        reason,
    )


@dataclass(frozen=True, slots=True)
class RecordedValue:
    value: Number
    unit: str
    scope: Scope
    evidence: Reference
    origin: Origin
    coverage: Coverage = Coverage()
    estimated: bool = False
    method: str | None = None
    hypotheses: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "hypotheses", tuple(self.hypotheses))
        if not isinstance(self.origin, Origin) or (
            self.estimated and (not self.method or not self.hypotheses)
        ):
            raise ValueError("Provenance, modèle ou hypothèses d'estimation manquants")

    def trace_input(self, role: str) -> TraceInput:
        return TraceInput(role, self.unit, self.value, (self.origin,), self.evidence)


def recorded_metric(
    category: Category,
    quantity: str,
    definition: str,
    unit: str,
    evidence: RecordedValue | None,
    scope: Scope,
) -> MetricResult:
    reason, value, inputs = None, None, ()
    if evidence is None:
        reason = "observation_absente"
    else:
        inputs = (evidence.trace_input("observation"), unit_factor(evidence.unit, unit))
        try:
            if evidence.scope != scope:
                raise ValueError("Périmètre incompatible")
            value = normalize(evidence.value, evidence.unit, unit)
        except ValueError as error:
            reason = str(error)
    return result(
        category,
        quantity,
        definition,
        unit,
        scope,
        method=(evidence.method if evidence else None) or "lecture_directe",
        formula="x = lecture × facteur_unité",
        hypotheses=evidence.hypotheses if evidence else (),
        value=value,
        inputs=inputs,
        reason=reason,
        coverage=evidence.coverage if evidence else Coverage(),
        status=(
            Status.ESTIMATED
            if evidence and evidence.estimated
            else Status.CALCULATED
            if evidence and evidence.unit != unit
            else Status.MEASURED
        ),
    )


def upstream(metric: MetricResult, role: str) -> TraceInput:
    phases = {ref.phase_id for ref in metric.references if ref.phase_id is not None}
    run_id = metric.run_ids[0] if len(metric.run_ids) == 1 else None
    return TraceInput(
        role,
        metric.unit,
        metric.trace.exact_value,
        metric.trace.provenance,
        Reference(
            "metric",
            metric.id,
            run_id,
            next(iter(phases)) if run_id and len(phases) == 1 else None,
        ),
    )


def derived_status(*metrics: MetricResult) -> Status:
    return (
        Status.ESTIMATED
        if any(metric.status == Status.ESTIMATED for metric in metrics)
        else Status.CALCULATED
    )
