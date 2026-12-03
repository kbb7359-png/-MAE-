"""Charges internes bornées et preuves logiques des opérations."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from mmap import PAGESIZE
from pathlib import Path
from tempfile import TemporaryDirectory

from mae.experiment import OperationContext
from mae.experiment.contracts import Value, canonical_json, freeze_value
from mae.experiments import conversion
from mae.experiments.plans import ENERGY_PHASES, KIB, MIB, SECOND

PATTERN = bytes(range(251))


@dataclass(frozen=True, slots=True)
class Evidence:
    kind: str
    details: Mapping[str, Value]


@dataclass(slots=True)
class Work:
    clock: Callable[[], int]
    wait: Callable[[float], None]
    workspace: Path | None
    evidence: list[Evidence] = field(default_factory=list)

    def note(self, kind: str, **details: Value) -> None:
        self.evidence.append(Evidence(kind, freeze_value(details)))

    @contextmanager
    def files(self) -> Iterator[Path]:
        directory = None
        try:
            with TemporaryDirectory(prefix="mae-", dir=self.workspace) as name:
                directory = Path(name)
                yield directory
        finally:
            if directory is not None:
                removed = not directory.exists()
                self.note(
                    "owned_directory_cleanup",
                    removed=removed,
                    remaining_name=None if removed else directory.name,
                )

    def duration(
        self, ctx: OperationContext, duration_ns: int, step: Callable[[int], None]
    ) -> int:
        start = self.clock()
        end = start
        while end - start < duration_ns:
            ctx.checkpoint()
            step(duration_ns - (end - start))
            ctx.checkpoint()
            end = self.clock()
        return end - start

    def idle(self, remaining_ns: int) -> None:
        self.wait(min(remaining_ns, SECOND // 10) / SECOND)

    def storage(self, ctx: OperationContext) -> Value:
        size = ctx.config.parameters["size"]
        block = None
        try:
            with phase(ctx, "allocate"):
                ctx.consume("logical_memory", size)
                block = bytearray(size)
                allocated_bytes = len(block)
                self.note("logical_allocation", bytes=allocated_bytes, allocations=1)
            with phase(ctx, "touch"):
                touches = touch_pages(ctx, block)
                self.note("page_touch", page_stride_bytes=PAGESIZE, writes=touches)
            with phase(ctx, "hold"):
                duration = self.duration(
                    ctx, ctx.config.parameters["hold_ns"], self.idle
                )
                self.note("logical_hold", observed_ns=duration)
            with phase(ctx, "release"):
                block = None
                self.note("logical_release", bytes=size)
        finally:
            if block is not None:
                block = None
                self.note("logical_release", bytes=size, during_cleanup=True)
        return {
            "size": allocated_bytes,
            "hold_ns": duration,
            "touches": touches,
            "released": True,
        }

    def copy(self, ctx: OperationContext) -> Value:
        size = ctx.config.parameters["size"]
        buffer = ctx.config.parameters["buffer"]
        with self.files() as directory:
            src, dst = directory / "source.bin", directory / "destination.bin"
            with phase(ctx, "prepare"):
                reference = generate(ctx, src, size)
                self.note("file_reference", size=size, sha256=reference)
            with phase(ctx, "copy"):
                self.copy_file(ctx, src, dst, buffer)
            with phase(ctx, "verify"):
                return self.verify_copy(ctx, src, dst, reference)

    def copy_file(
        self, ctx: OperationContext, source: Path, destination: Path, buffer_size: int
    ) -> None:
        written = 0
        completed = False
        try:
            with source.open("rb") as reader, destination.open("xb") as writer:
                while data := reader.read(buffer_size):
                    ctx.consume("file_writes", len(data))
                    count = writer.write(data)
                    written += count
                    if count != len(data):
                        raise OSError("Écriture incomplète du fichier de destination")
            completed = True
        finally:
            self.note(
                "logical_copy",
                bytes_written=written,
                buffer_bytes=buffer_size,
                streams_closed_normally=completed,
            )

    def verify_copy(
        self, ctx: OperationContext, source: Path, destination: Path, reference: str
    ) -> dict[str, Value]:
        source_size, source_hash = fingerprint(ctx, source)
        self.note("source_fingerprint", size=source_size, sha256=source_hash)
        destination_size, destination_hash = fingerprint(ctx, destination)
        self.note(
            "destination_fingerprint", size=destination_size, sha256=destination_hash
        )
        return {
            "source_size": source_size,
            "destination_size": destination_size,
            "reference_sha256": reference,
            "source_sha256": source_hash,
            "destination_sha256": destination_hash,
        }

    def sum(self, ctx: OperationContext) -> Value:
        n = ctx.config.parameters["n"]
        method = ctx.config.parameters["method"]
        with phase(ctx, "transform"):
            if method == "formula":
                result = n * (n + 1) // 2
            else:
                result = 0
                for first in range(1, n + 1, 4096):
                    last = min(first + 4096, n + 1)
                    ctx.consume("terms", last - first)
                    for term in range(first, last):
                        result += term
            self.note("integer_sum", value=result, n=n, method=method)
        return {"sum": result}

    def table(self, ctx: OperationContext, seed: bytes = b"") -> bytes:
        count = ctx.config.parameters["count"]
        ctx.consume("records", count)

        def records():
            for index, row in enumerate(conversion.rows(count)):
                if index % 256 == 0:
                    ctx.checkpoint()
                if seed:
                    row["id"] = index * 256 + seed[index % len(seed)]
                yield row

        encoded = conversion.json_bytes(records())
        self.note(
            "tabular_input",
            profile=conversion.PROFILE,
            count=count,
            bytes=len(encoded),
            sha256=sha256(encoded).hexdigest(),
        )
        return encoded

    def convert(self, ctx: OperationContext, original: bytes) -> dict[str, Value]:
        with phase(ctx, "to_csv"):
            csv_data = conversion.json_to_csv(original, ctx.checkpoint)
            self.note(
                "csv_output", bytes=len(csv_data), sha256=sha256(csv_data).hexdigest()
            )
        with phase(ctx, "from_csv"):
            returned = conversion.csv_to_json(csv_data, ctx.checkpoint)
            self.note(
                "json_output", bytes=len(returned), sha256=sha256(returned).hexdigest()
            )
        return {
            "count": ctx.config.parameters["count"],
            "round_trip_identical": original == returned,
        }

    def conversion(self, ctx: OperationContext) -> Value:
        with phase(ctx, "prepare"):
            original = self.table(ctx)
        result = self.convert(ctx, original)
        with phase(ctx, "verify"):
            self.note("typed_round_trip", identical=result["round_trip_identical"])
        return result

    def energy(self, ctx: OperationContext) -> Value:
        phase_ns = ctx.config.parameters["phase_ns"]
        durations = []
        for key in ENERGY_PHASES:
            with phase(ctx, key):
                if key == "cpu_activity":
                    observed = self.energy_window(ctx, key, phase_ns, cpu_batch)
                elif key == "memory_activity":
                    size = ctx.config.parameters["memory_bytes"]
                    ctx.consume("logical_memory", size)
                    block = bytearray(size)
                    try:
                        observed = self.energy_window(
                            ctx, key, phase_ns, lambda _: touch_pages(ctx, block)
                        )
                    finally:
                        del block
                        self.note("logical_release", bytes=size)
                else:
                    observed = self.energy_window(ctx, key, phase_ns, self.idle)
                durations.append(observed)
                self.note(
                    "activity_window",
                    activity=key,
                    requested_ns=phase_ns,
                    observed_ns=observed,
                )
        return {"activities": ENERGY_PHASES, "durations_ns": tuple(durations)}

    def energy_window(
        self,
        ctx: OperationContext,
        key: str,
        phase_ns: int,
        step: Callable[[int], None],
    ) -> int:
        first = self.duration(ctx, phase_ns // 2, step)
        with phase(ctx, f"{key}_midpoint"):
            pass
        return first + self.duration(ctx, phase_ns - phase_ns // 2, step)

    def integrated(self, ctx: OperationContext) -> Value:
        size = ctx.config.parameters["size"]
        with self.files() as directory:
            src, dst = directory / "source.bin", directory / "destination.bin"
            with phase(ctx, "generate"):
                reference = generate(ctx, src, size)
                self.note("file_reference", size=size, sha256=reference)
            block = None
            try:
                with phase(ctx, "load"):
                    ctx.consume("logical_memory", size)
                    block = bytearray(size)
                    with src.open("rb") as reader:
                        for offset in range(0, size, MIB):
                            ctx.checkpoint()
                            window = memoryview(block)[offset : offset + MIB]
                            if reader.readinto(window) != len(window):
                                raise OSError("Source déterministe incomplète")
                            del window
                    self.note("logical_allocation", bytes=len(block), allocations=1)
                with phase(ctx, "copy"):
                    self.copy_file(ctx, src, dst, ctx.config.parameters["buffer"])
                with phase(ctx, "transform"):
                    total = 0
                    with memoryview(block) as view:
                        for offset in range(0, size, MIB):
                            ctx.checkpoint()
                            total += sum(view[offset : offset + MIB])
                    self.note("byte_sum", value=total)
                with phase(ctx, "table"):
                    original = self.table(ctx, bytes(block[:251]))
                table = self.convert(ctx, original)
                with phase(ctx, "verify"):
                    copied = self.verify_copy(ctx, src, dst, reference)
                    self.note(
                        "typed_round_trip", identical=table["round_trip_identical"]
                    )
                    return {**copied, **table, "sum": total}
            finally:
                if block is not None:
                    block = None
                    self.note("logical_release", bytes=size)


@contextmanager
def phase(ctx: OperationContext, key: str) -> Iterator[None]:
    ctx.begin_phase(key)
    yield
    ctx.end_phase(key)


def touch_pages(ctx: OperationContext, block: bytearray) -> int:
    count = 0
    for offset in range(0, len(block), PAGESIZE):
        if count % 256 == 0:
            ctx.checkpoint()
        block[offset] ^= 1
        count += 1
    # Une allocation non alignée peut couvrir une page supplémentaire.
    if (len(block) - 1) % PAGESIZE:
        block[-1] ^= 1
        count += 1
    return count


def cpu_batch(_: int) -> None:
    state = 0
    for index in range(4096):
        state = (state + index) ^ (index >> 1)


def generate(ctx: OperationContext, path: Path, size: int) -> str:
    digest = sha256()
    chunk = PATTERN * (64 * KIB // len(PATTERN))
    with path.open("xb") as file:
        for offset in range(0, size, len(chunk)):
            data = chunk[: min(size - offset, len(chunk))]
            ctx.consume("file_writes", len(data))
            if file.write(data) != len(data):
                raise OSError("Écriture incomplète du fichier de référence")
            digest.update(data)
    return digest.hexdigest()


def fingerprint(ctx: OperationContext, path: Path) -> tuple[int, str]:
    digest = sha256()
    size = 0
    with path.open("rb") as file:
        while chunk := file.read(64 * KIB):
            ctx.checkpoint()
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def equivalent(observed: Value, expected: Value) -> bool:
    if not isinstance(observed, Mapping) or not isinstance(expected, Mapping):
        return False
    if "size" in expected and "hold_ns" not in expected:
        if (
            observed.get("source_size") != expected["size"]
            or observed.get("destination_size") != expected["size"]
        ):
            return False
        reference = observed.get("reference_sha256")
        if (
            not reference
            or reference != observed.get("source_sha256")
            or reference != observed.get("destination_sha256")
        ):
            return False
    if "hold_ns" in expected:
        return (
            observed.get("size") == expected["size"]
            and type(observed.get("hold_ns")) is int
            and observed["hold_ns"] >= expected["hold_ns"]
            and type(observed.get("touches")) is int
            and observed["touches"] > 0
            and observed.get("released") is True
        )
    if "activities" in expected:
        durations = observed.get("durations_ns")
        return (
            observed.get("activities") == expected["activities"]
            and isinstance(durations, tuple)
            and len(durations) == len(expected["activities"])
            and all(type(ns) is int and ns >= expected["phase_ns"] for ns in durations)
        )
    if "count" in expected and (
        observed.get("count") != expected["count"]
        or observed.get("round_trip_identical") is not True
    ):
        return False
    return "sum" not in expected or canonical_json(
        observed.get("sum")
    ) == canonical_json(expected["sum"])
