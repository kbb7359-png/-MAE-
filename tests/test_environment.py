import ctypes
import os
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, mock_open

import pytest

from mae import environment
from mae.environment import detect_environment
from mae.models import (
    DetectionStatus,
    ExecutionContext,
    MemoryResources,
    Observation,
    PermissionStatus,
)


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("RUNNER_ENVIRONMENT", raising=False)
    monkeypatch.setattr(environment.platform, "machine", lambda: "ARM64")
    monkeypatch.setattr(environment.platform, "processor", lambda: "")
    monkeypatch.setattr(environment.platform, "python_version", lambda: "3.13.18")
    monkeypatch.setattr(
        environment.platform, "python_implementation", lambda: "CPython"
    )
    monkeypatch.setattr(environment.os, "process_cpu_count", lambda: 4)
    monkeypatch.setattr(environment.sysconfig, "get_platform", lambda: "example-x86")
    monkeypatch.setattr(environment.struct, "calcsize", lambda _fmt: 4)


@pytest.mark.parametrize(
    ("system", "native", "other", "version", "available"),
    [
        (
            "Windows",
            "windows_performance_counters",
            "linux_perf_events",
            "10.0.26300",
            1024,
        ),
        ("Linux", "linux_perf_events", "macos_powermetrics", "6.17.0", 2048),
        ("Darwin", "macos_powermetrics", "windows_performance_counters", "15.0", None),
    ],
)
def test_platform_profiles(
    monkeypatch, desktop, system, native, other, version, available
):
    monkeypatch.setattr(environment.platform, "system", lambda: system)
    monkeypatch.setattr(environment.platform, "release", lambda: version)
    monkeypatch.setattr(environment.platform, "version", lambda: version)
    monkeypatch.setattr(environment.platform, "mac_ver", lambda: (version, (), ""))

    def windows_read(pointer):
        status = ctypes.cast(
            pointer, ctypes.POINTER(environment._MemoryStatus)
        ).contents
        assert status.length == ctypes.sizeof(environment._MemoryStatus)
        status.total_physical = 4096
        status.available_physical = 1024
        return 1

    monkeypatch.setattr(
        environment.ctypes,
        "WinDLL",
        lambda *_args, **_kwargs: SimpleNamespace(
            GlobalMemoryStatusEx=Mock(side_effect=windows_read)
        ),
        raising=False,
    )
    meminfo = mock_open(read_data="MemTotal: 4 kB\nMemAvailable: 2 kB\n")
    monkeypatch.setattr(Path, "open", meminfo)
    macos_read = Mock(return_value=SimpleNamespace(stdout="4096\n"))
    monkeypatch.setattr(environment.subprocess, "run", macos_read)

    profile = detect_environment()
    assert profile.os_name.value == system
    assert profile.os_version.value == version
    assert profile.system_architecture.value == "ARM64"
    assert profile.process_bits.value == 32
    assert profile.python_platform.value == "example-x86"
    assert profile.python_version.value == "3.13.18"
    assert profile.python_implementation.value == "CPython"
    assert profile.usable_logical_cpus.value == 4
    assert profile.processor.status == DetectionStatus.UNKNOWN
    assert profile.memory.value == MemoryResources(4096, available)
    assert profile.observed_at.utcoffset().total_seconds() == 0
    assert profile.execution_context.status == DetectionStatus.UNKNOWN

    mechanisms = {entry.name: entry for entry in profile.mechanisms}
    assert mechanisms[native].status == DetectionStatus.UNKNOWN
    assert mechanisms[native].permission == PermissionStatus.UNKNOWN
    assert mechanisms[other].status == DetectionStatus.UNSUPPORTED
    assert mechanisms["whole_machine_energy"].status == DetectionStatus.UNKNOWN
    assert mechanisms["system_memory_snapshot"].status == DetectionStatus.VERIFIED
    if system == "Darwin":
        assert macos_read.call_args.args[0] == ["/usr/sbin/sysctl", "-n", "hw.memsize"]
        assert macos_read.call_args.kwargs["timeout"] == 2


@pytest.mark.parametrize(
    ("failure", "status", "reason", "permission"),
    [
        (
            PermissionError,
            DetectionStatus.UNAVAILABLE,
            "permission_denied",
            PermissionStatus.DENIED,
        ),
        (
            FileNotFoundError,
            DetectionStatus.UNAVAILABLE,
            "source_missing",
            PermissionStatus.UNKNOWN,
        ),
        (OSError, DetectionStatus.ERROR, "read_failed", PermissionStatus.UNKNOWN),
    ],
)
def test_memory_failure(monkeypatch, failure, status, reason, permission):
    monkeypatch.setattr(environment.platform, "system", lambda: "Linux")
    monkeypatch.setattr(Path, "open", Mock(side_effect=failure("private detail")))
    profile = detect_environment()
    assert profile.memory == Observation(
        status, "/proc/meminfo", reason=reason, permission=permission
    )
    capability = next(
        m for m in profile.mechanisms if m.name == "system_memory_snapshot"
    )
    assert (capability.status, capability.permission) == (status, permission)


@pytest.mark.parametrize(
    ("data", "status", "expected"),
    [
        ("MemTotal: 8 kB\n", DetectionStatus.VERIFIED, MemoryResources(8192, None)),
        ("MemAvailable: 2 kB\n", DetectionStatus.UNKNOWN, None),
        ("MemTotal: 2 kB\nMemAvailable: 4 kB\n", DetectionStatus.ERROR, None),
        ("MemTotal: 8 MB\n", DetectionStatus.ERROR, None),
    ],
)
def test_linux_memory_values(monkeypatch, data, status, expected):
    monkeypatch.setattr(environment.platform, "system", lambda: "Linux")
    monkeypatch.setattr(Path, "open", mock_open(read_data=data))
    observation = detect_environment().memory
    assert observation.status == status
    assert observation.value == expected


def test_unknown_os_and_immutability(monkeypatch):
    monkeypatch.setattr(environment.platform, "system", lambda: "OtherOS")
    profile = detect_environment()
    assert profile.memory.status == DetectionStatus.UNSUPPORTED
    assert profile.id != detect_environment().id
    with pytest.raises(FrozenInstanceError):
        profile.id = "changed"
    with pytest.raises(FrozenInstanceError):
        profile.os_name.value = "changed"
    with pytest.raises(ValueError):
        Observation(DetectionStatus.UNKNOWN, "test", 0, "missing")


@pytest.mark.parametrize(
    ("runner", "expected"),
    [("github-hosted", ExecutionContext.CLOUD), ("self-hosted", None)],
)
def test_runner_context_without_provenance(monkeypatch, runner, expected):
    monkeypatch.setattr(
        os, "environ", {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": runner}
    )
    profile = detect_environment()
    assert profile.execution_context.value == expected
    assert profile.execution_context.status == (
        DetectionStatus.VERIFIED if expected else DetectionStatus.UNKNOWN
    )
    assert not hasattr(profile, "provenance")
    assert next(
        m for m in profile.mechanisms if m.name == "whole_machine_energy"
    ).status == (DetectionStatus.UNKNOWN)


def test_current_environment_read_only_probe():
    profile = detect_environment()
    assert profile.os_name.status == DetectionStatus.VERIFIED
    assert profile.process_bits.value in (32, 64)
    assert profile.python_version.value.startswith(("3.13.", "3.14."))
    assert profile.mechanisms[0].status == DetectionStatus.VERIFIED
    if (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    ):
        assert profile.execution_context.value == ExecutionContext.CLOUD
    else:
        assert profile.execution_context.status == DetectionStatus.UNKNOWN
