"""Cross-platform system + GPU detection used by the dashboard and encoder picker."""
from __future__ import annotations

import platform
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Optional

import psutil


@dataclass
class GPUInfo:
    vendor: str
    name: str
    memory_mb: Optional[int] = None
    driver: Optional[str] = None


@dataclass
class SystemSnapshot:
    os: str
    os_version: str
    cpu_name: str
    cpu_cores_physical: int
    cpu_cores_logical: int
    total_ram_mb: int
    gpus: list[GPUInfo] = field(default_factory=list)
    hostname: str = ""
    python_version: str = ""


def _detect_cpu_name() -> str:
    try:
        if platform.system() == "Windows":
            import winreg  # type: ignore[import-not-found]
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                return winreg.QueryValueEx(k, "ProcessorNameString")[0]
        if platform.system() == "Linux":
            with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("model name"):
                        return line.split(":", 1)[1].strip()
        if platform.system() == "Darwin":
            out = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True)
            return out.strip()
    except Exception:  # noqa: BLE001
        pass
    return platform.processor() or "Unknown CPU"


def _detect_nvidia() -> list[GPUInfo]:
    if shutil.which("nvidia-smi") is None:
        return []
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
             "--format=csv,noheader,nounits"],
            text=True, stderr=subprocess.DEVNULL, timeout=4,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        return []
    gpus: list[GPUInfo] = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3:
            try:
                mem = int(parts[1])
            except ValueError:
                mem = None
            gpus.append(GPUInfo(vendor="NVIDIA", name=parts[0], memory_mb=mem, driver=parts[2]))
    return gpus


def _detect_windows_gpus() -> list[GPUInfo]:
    if platform.system() != "Windows":
        return []
    try:
        out = subprocess.check_output(
            ["wmic", "path", "win32_VideoController", "get", "name,AdapterRAM,DriverVersion", "/format:csv"],
            text=True, stderr=subprocess.DEVNULL, timeout=4,
        )
    except Exception:  # noqa: BLE001
        return []
    gpus: list[GPUInfo] = []
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    for line in lines[1:]:
        cols = line.split(",")
        if len(cols) < 4:
            continue
        # CSV: Node, AdapterRAM, DriverVersion, Name
        try:
            ram_bytes = int(cols[1]) if cols[1].isdigit() else 0
        except ValueError:
            ram_bytes = 0
        vendor = _guess_vendor(cols[3])
        gpus.append(GPUInfo(
            vendor=vendor, name=cols[3],
            memory_mb=ram_bytes // (1024 * 1024) if ram_bytes else None,
            driver=cols[2],
        ))
    return gpus


def _detect_linux_gpus() -> list[GPUInfo]:
    if platform.system() != "Linux":
        return []
    try:
        out = subprocess.check_output(["lspci", "-mm"], text=True, stderr=subprocess.DEVNULL, timeout=3)
    except Exception:  # noqa: BLE001
        return []
    gpus: list[GPUInfo] = []
    for line in out.splitlines():
        if " \"VGA " in line or " \"3D " in line or " \"Display " in line:
            # `lspci -mm` quotes the fields.
            tokens = re.findall(r'"([^"]*)"', line)
            if len(tokens) >= 4:
                vendor = _guess_vendor(tokens[2] + " " + tokens[3])
                gpus.append(GPUInfo(vendor=vendor, name=f"{tokens[2]} {tokens[3]}"))
    return gpus


def _guess_vendor(name: str) -> str:
    n = name.lower()
    if "nvidia" in n or "geforce" in n or "quadro" in n or "rtx" in n or "gtx" in n:
        return "NVIDIA"
    if "amd" in n or "radeon" in n or "rx " in n:
        return "AMD"
    if "intel" in n or "iris" in n or "uhd" in n:
        return "Intel"
    return "Unknown"


def detect_gpus() -> list[GPUInfo]:
    """Return a deduplicated list of detected GPUs across all probes."""
    seen: set[tuple[str, str]] = set()
    gpus: list[GPUInfo] = []
    for probe in (_detect_nvidia, _detect_windows_gpus, _detect_linux_gpus):
        for gpu in probe():
            key = (gpu.vendor, gpu.name)
            if key in seen:
                continue
            seen.add(key)
            gpus.append(gpu)
    return gpus


def snapshot() -> SystemSnapshot:
    return SystemSnapshot(
        os=platform.system(),
        os_version=platform.release(),
        cpu_name=_detect_cpu_name(),
        cpu_cores_physical=psutil.cpu_count(logical=False) or 0,
        cpu_cores_logical=psutil.cpu_count(logical=True) or 0,
        total_ram_mb=int(psutil.virtual_memory().total / (1024 * 1024)),
        gpus=detect_gpus(),
        hostname=platform.node(),
        python_version=platform.python_version(),
    )
