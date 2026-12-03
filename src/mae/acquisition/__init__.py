"""Coordination ponctuelle d'instruments déjà sondés.

Un run est piloté par un seul appelant. Les rapports sont des instantanés
cumulatifs, sans journalisation ni transfert automatique.
"""

from dataclasses import dataclass, field

from mae.instruments.base import Instrument
from mae.instruments.contracts import (
    CloseReport,
    Configuration,
    DatumKind,
    Incident,
    InstrumentCapability,
    InstrumentError,
    InstrumentState,
    Origin,
    Reading,
    Session,
    StopReport,
)


@dataclass(frozen=True, slots=True)
class AcquisitionTarget:
    instrument: Instrument
    configuration: Configuration


@dataclass(frozen=True, slots=True)
class InstrumentCapture:
    instrument_id: str
    capabilities: tuple[InstrumentCapability, ...]
    session: Session | None
    readings: tuple[Reading, ...]
    excluded_readings: tuple[Reading, ...]
    closed_segments: tuple[tuple[str, str], ...]
    incidents: tuple[Incident, ...]
    release_confirmed: bool | None
    stop_report: StopReport | None = None
    effective_configuration: Configuration | None = None


@dataclass(frozen=True, slots=True)
class AcquisitionReport:
    run_id: str
    origin: Origin
    captures: tuple[InstrumentCapture, ...]
    closed: bool
    interrupted: bool


@dataclass(slots=True)
class _Capture:
    target: AcquisitionTarget
    capabilities: dict[str, InstrumentCapability]
    session: Session | None = None
    effective_configuration: Configuration | None = None
    readings: list[Reading] = field(default_factory=list)
    excluded_readings: list[Reading] = field(default_factory=list)
    seen: set[tuple[str, str, int]] = field(default_factory=set)
    segment_by_capability: dict[str, str] = field(default_factory=dict)
    segments: dict[tuple[str, str], Reading] = field(default_factory=dict)
    incidents: list[Incident] = field(default_factory=list)
    history: tuple[Incident, ...] = ()
    stop_seen: StopReport | None = None
    owned: bool = False
    active: bool = False
    closed_capabilities: set[str] = field(default_factory=set)
    release_confirmed: bool | None = None

    def _continuity_error(
        self, reading: Reading, previous: Reading | None
    ) -> str | None:
        capability = self.capabilities.get(reading.capability_id)
        if (
            capability is None
            or reading.origin != self.target.instrument.identity.origin
        ):
            return "unexpected_reading"
        if reading.origin == Origin.REAL and not reading.clock_domain_id:
            return "missing_clock_domain"
        segment = self.segment_by_capability.get(reading.capability_id)
        if segment is not None and segment != reading.segment_id:
            return "segment_changed_without_reprobe"
        if previous is None:
            return None
        if reading.clock_domain_id != previous.clock_domain_id:
            return "clock_domain_changed"
        if reading.t0_ns < previous.t0_ns or reading.t1_ns < previous.t1_ns:
            return "monotonic_bounds_regressed"
        if reading.sequence != previous.sequence + 1:
            return "sequence_discontinuity"
        if capability.kind == DatumKind.COUNTER:
            if reading.value < previous.value:
                return "counter_reset_or_wrap"
        return None

    def close_capabilities(self) -> None:
        self.closed_capabilities.update(self.capabilities)

    def note(self, incident: Incident) -> None:
        self.incidents.append(incident)
        affected = incident.capability_ids
        if affected and all(identifier in self.capabilities for identifier in affected):
            self.closed_capabilities.update(affected)
        else:
            self.close_capabilities()

    def keep(self, readings: tuple[Reading, ...]) -> None:
        for reading in readings:
            key = (reading.capability_id, reading.segment_id)
            reference = (*key, reading.sequence)
            if reference in self.seen:
                self.note(
                    Incident(
                        "acquisition", "duplicate_reading", (reading.capability_id,)
                    )
                )
                continue
            self.seen.add(reference)
            if reading.capability_id in self.closed_capabilities:
                self.incidents.append(
                    Incident(
                        "acquisition",
                        "reading_after_segment_closed",
                        (reading.capability_id,),
                    )
                )
                self.excluded_readings.append(reading)
                continue
            failure = self._continuity_error(reading, self.segments.get(key))
            if failure is not None:
                self.note(Incident("acquisition", failure, (reading.capability_id,)))
                self.excluded_readings.append(reading)
                continue
            self.segment_by_capability[reading.capability_id] = reading.segment_id
            self.segments[key] = reading
            self.readings.append(reading)

    def absorb_close(self, report: CloseReport) -> None:
        if report.stop is not None and report.stop is not self.stop_seen:
            self.keep(report.stop.batch.readings)
            self.stop_seen = report.stop
        # Le cycle de vie conserve un historique cumulatif après une reprise.
        start = (
            len(self.history)
            if report.incidents[: len(self.history)] == self.history
            else 0
        )
        self.incidents.extend(report.incidents[start:])
        self.history = report.incidents
        self.release_confirmed = report.release_confirmed
        self.active = False
        self.close_capabilities()

    def snapshot(self) -> InstrumentCapture:
        return InstrumentCapture(
            self.target.instrument.identity.id,
            tuple(self.capabilities.values()),
            self.session,
            tuple(self.readings),
            tuple(self.excluded_readings),
            tuple(key for key in self.segments if key[0] in self.closed_capabilities),
            tuple(self.incidents),
            self.release_confirmed,
            self.stop_seen,
            self.effective_configuration,
        )


class Acquisition:
    """Possède les instruments confiés pour un run, sans planification automatique."""

    def __init__(
        self,
        run_id: str,
        targets: tuple[AcquisitionTarget, ...],
        *,
        origin: Origin = Origin.REAL,
    ) -> None:
        if not run_id or not targets:
            raise ValueError("Identifiant de run et instruments requis")
        identities = [target.instrument.identity for target in targets]
        if len({identity.id for identity in identities}) != len(identities):
            raise ValueError("Instruments distincts requis")
        if not isinstance(origin, Origin) or any(
            identity.origin != origin for identity in identities
        ):
            raise ValueError("Provenance du run incompatible avec les instruments")
        self._run_id = run_id
        self._origin = origin
        self._targets = []
        for target in targets:
            caps = {
                cap.id: cap
                for cap in target.instrument.capabilities()
                if cap.id in target.configuration.capability_ids
            }
            self._targets.append(_Capture(target, caps))
        self._started = False
        self._finishing = False
        self._interrupted = False

    def snapshot(self) -> AcquisitionReport:
        closed = self._finishing and all(
            not capture.owned or capture.release_confirmed is True
            for capture in self._targets
        )
        return AcquisitionReport(
            self._run_id,
            self._origin,
            tuple(capture.snapshot() for capture in self._targets),
            closed,
            self._interrupted,
        )

    def start(self) -> AcquisitionReport:
        if self._started or self._finishing:
            raise RuntimeError("Ce run ne peut être démarré qu'une fois")
        self._started = True
        try:
            for capture in self._targets:
                instrument = capture.target.instrument
                if instrument.state != InstrumentState.PROBED:
                    capture.incidents.append(Incident("start", "instrument_not_probed"))
                    continue
                capture.owned = True
                try:
                    capture.effective_configuration = instrument.configure(
                        capture.target.configuration
                    )
                    capture.session = instrument.start(self._run_id)
                    capture.active = True
                except InstrumentError as error:
                    capture.keep(error.batch.readings)
                    capture.history = error.batch.incidents
                    capture.incidents.extend(
                        capture.history or (Incident("start", error.code),)
                    )
                    capture.close_capabilities()
                    if instrument.state == InstrumentState.CLEANUP_PENDING:
                        capture.release_confirmed = False
                    else:
                        self._close_target(capture)
                    if error.code == "interrupted":
                        return self._interrupt(capture)
        except KeyboardInterrupt:
            return self._interrupt()
        return self.snapshot()

    def sample(self, timeout_ns: int | None = None) -> AcquisitionReport:
        if not self._started or self._finishing:
            raise RuntimeError("Le run ne collecte pas")
        try:
            for capture in self._targets:
                if not capture.active:
                    continue
                try:
                    batch = capture.target.instrument.sample(timeout_ns)
                except InstrumentError as error:
                    capture.keep(error.batch.readings)
                    capture.incidents.extend(
                        error.batch.incidents or (Incident("sample", error.code),)
                    )
                    if error.close_report is not None:
                        # Le bilan automatique reprend déjà les incidents de l'interruption.
                        capture.history = error.batch.incidents
                        capture.absorb_close(error.close_report)
                    if error.code == "interrupted":
                        return self._interrupt(
                            capture if error.close_report is not None else None
                        )
                    capture.close_capabilities()
                    if error.close_report is None:
                        self._close_target(capture)
                else:
                    capture.keep(batch.readings)
                    for incident in batch.incidents:
                        capture.note(incident)
                    if not capture.capabilities.keys() - capture.closed_capabilities:
                        self._close_target(capture)
        except KeyboardInterrupt:
            return self._interrupt()
        return self.snapshot()

    def close(self) -> AcquisitionReport:
        self._finishing = True
        for capture in self._targets:
            self._close_target(capture)
        return self.snapshot()

    def _interrupt(self, skip: _Capture | None = None) -> AcquisitionReport:
        self._interrupted = self._finishing = True
        for capture in self._targets:
            if capture is not skip:
                self._close_target(capture)
        return self.snapshot()

    @staticmethod
    def _close_target(capture: _Capture) -> None:
        if capture.owned and capture.release_confirmed is not True:
            capture.absorb_close(capture.target.instrument.close())
