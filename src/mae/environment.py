"""Sondage local ponctuel. Aucun instrument scientifique n'est activé."""

import ctypes
import os
import platform
import struct
import subprocess
import sysconfig
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from mae import __version__
from mae.models import (
    DetectionStatus,
    EnvironmentProfile,
    ExecutionContext,
    MechanismStatus,
    MemoryResources,
    Observation,
    PermissionStatus,
)


def _observe[T](source: str, read: Callable[[], T | None]) -> Observation[T]:
    try:
        value = read()
    except PermissionError:
        return Observation(
            DetectionStatus.UNAVAILABLE,
            source,
            reason="permission_denied",
            permission=PermissionStatus.DENIED,
        )
    except FileNotFoundError:
        return Observation(DetectionStatus.UNAVAILABLE, source, reason="source_missing")
    except NotImplementedError:
        return Observation(DetectionStatus.UNSUPPORTED, source, reason="not_supported")
    except subprocess.TimeoutExpired:
        return Observation(DetectionStatus.ERROR, source, reason="timeout")
    except (OSError, ValueError, subprocess.SubprocessError):
        return Observation(DetectionStatus.ERROR, source, reason="read_failed")
    if value is None or value == "":
        return Observation(DetectionStatus.UNKNOWN, source, reason="value_not_reported")
    return Observation(
        DetectionStatus.VERIFIED, source, value, permission=PermissionStatus.ALLOWED
    )


def _linux_memory() -> MemoryResources | None:
    values = {}
    with Path("/proc/meminfo").open(encoding="ascii") as stream:
        for line in stream:
            key, _, content = line.partition(":")
            if key in {"MemTotal", "MemAvailable"}:
                number, unit = content.split()
                if unit != "kB":
                    raise ValueError("Unité de mémoire inattendue")
                values[key] = int(number) * 1024
    if "MemTotal" not in values:
        return None
    return MemoryResources(values["MemTotal"], values.get("MemAvailable"))


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32),
        ("load", ctypes.c_uint32),
        ("total_physical", ctypes.c_uint64),
        ("available_physical", ctypes.c_uint64),
        ("total_page_file", ctypes.c_uint64),
        ("available_page_file", ctypes.c_uint64),
        ("total_virtual", ctypes.c_uint64),
        ("available_virtual", ctypes.c_uint64),
        ("extended_virtual", ctypes.c_uint64),
    ]


def _windows_memory() -> MemoryResources:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    read = kernel.GlobalMemoryStatusEx
    read.argtypes = [ctypes.POINTER(_MemoryStatus)]
    read.restype = ctypes.c_int
    status = _MemoryStatus(length=ctypes.sizeof(_MemoryStatus))
    if not read(ctypes.byref(status)):
        raise ctypes.WinError(ctypes.get_last_error())
    return MemoryResources(status.total_physical, status.available_physical)


def _macos_memory() -> MemoryResources:
    result = subprocess.run(
        ["/usr/sbin/sysctl", "-n", "hw.memsize"],
        capture_output=True,
        check=True,
        text=True,
        timeout=2,
    )
    return MemoryResources(int(result.stdout), None)


def _memory(system: str | None) -> Observation[MemoryResources]:
    match system:
        case "Windows":
            return _observe("GlobalMemoryStatusEx", _windows_memory)
        case "Linux":
            return _observe("/proc/meminfo", _linux_memory)
        case "Darwin":
            return _observe("sysctl hw.memsize", _macos_memory)
        case None:
            return Observation(DetectionStatus.UNKNOWN, "memory", reason="os_unknown")
        case _:
            return Observation(
                DetectionStatus.UNSUPPORTED, "memory", reason="os_unsupported"
            )


def _context() -> Observation[ExecutionContext]:
    if (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    ):
        return Observation(
            DetectionStatus.VERIFIED,
            "GitHub Actions: GITHUB_ACTIONS, RUNNER_ENVIRONMENT",
            ExecutionContext.CLOUD,
        )
    return Observation(
        DetectionStatus.UNKNOWN, "execution_context", reason="no_host_evidence"
    )


def _mechanisms(
    system: str | None, memory: Observation[MemoryResources]
) -> tuple[MechanismStatus, ...]:
    clock = _observe("time.monotonic_ns", time.monotonic_ns)
    measured = (
        MechanismStatus(
            "monotonic_clock",
            clock.status,
            clock.source,
            clock.permission,
            clock.reason or "single_read; resolution_and_accuracy_not_characterized",
        ),
        MechanismStatus(
            "system_memory_snapshot",
            memory.status,
            memory.source,
            memory.permission,
            memory.reason or "system_scope; not_a_process_limit",
        ),
    )
    candidates = []
    for name, supported_system in (
        ("windows_performance_counters", "Windows"),
        ("linux_perf_events", "Linux"),
        ("macos_powermetrics", "Darwin"),
        ("whole_machine_energy", None),
    ):
        applicable = supported_system is None or system in (None, supported_system)
        candidates.append(
            MechanismStatus(
                name,
                DetectionStatus.UNKNOWN if applicable else DetectionStatus.UNSUPPORTED,
                "D02",
                PermissionStatus.UNKNOWN,
                "not_probed" if applicable else "requires_another_os",
            )
        )
    return measured + tuple(candidates)


def detect_environment() -> EnvironmentProfile:
    """Retourner un profil ponctuel sans collecte d'identifiants personnels."""
    observed_at = datetime.now(UTC)
    os_name = _observe("platform.system", platform.system)
    system = os_name.value
    if system == "Darwin":
        os_version = _observe("platform.mac_ver", lambda: platform.mac_ver()[0])
    elif system == "Windows":
        os_version = _observe("platform.version", platform.version)
    else:
        os_version = _observe("platform.release", platform.release)
    memory = _memory(system)
    return EnvironmentProfile(
        id=uuid4().hex,
        observed_at=observed_at,
        os_name=os_name,
        os_version=os_version,
        system_architecture=_observe("platform.machine", platform.machine),
        process_bits=_observe("sizeof(void*)", lambda: struct.calcsize("P") * 8),
        python_platform=_observe("sysconfig.get_platform", sysconfig.get_platform),
        python_implementation=_observe(
            "platform.python_implementation", platform.python_implementation
        ),
        python_version=_observe("platform.python_version", platform.python_version),
        mae_version=_observe("mae package metadata", lambda: __version__),
        processor=_observe("platform.processor", platform.processor),
        usable_logical_cpus=_observe("os.process_cpu_count", os.process_cpu_count),
        memory=memory,
        execution_context=_context(),
        mechanisms=_mechanisms(system, memory),
    )
