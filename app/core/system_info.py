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
    out = _run_silent(
        ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
         "--format=csv,noheader,nounits"],
        timeout=3.0,
    )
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


_CREATE_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW flag for Windows subprocess.


def _run_silent(cmd: list[str], timeout: float = 3.0) -> str:
    """Run a command with stdout/stderr suppressed and no console flash on Windows.

    Returns an empty string on any failure, never raises.
    """
    creationflags = _CREATE_NO_WINDOW if platform.system() == "Windows" else 0
    try:
        return subprocess.check_output(
            cmd, text=True, stderr=subprocess.DEVNULL, timeout=timeout,
            creationflags=creationflags,
        )
    except Exception:  # noqa: BLE001
        return ""


def _detect_windows_gpus() -> list[GPUInfo]:
    if platform.system() != "Windows":
        return []

    # Prefer PowerShell Get-CimInstance (works on Win10/11 22H2+ where wmic is removed).
    ps_script = (
        "Get-CimInstance Win32_VideoController | "
        "Select-Object Name,AdapterRAM,DriverVersion | ConvertTo-Json -Compress"
    )
    out = _run_silent(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script], timeout=4.0)
    if out.strip():
        gpus = _parse_ps_video_controllers(out)
        if gpus:
            return gpus

    # Fallback: legacy wmic (deprecated but may still exist on older builds).
    out = _run_silent(
        ["wmic", "path", "win32_VideoController", "get",
         "name,AdapterRAM,DriverVersion", "/format:csv"],
        timeout=3.0,
    )
    if not out.strip():
        return []
    gpus: list[GPUInfo] = []
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    for line in lines[1:]:
        cols = line.split(",")
        if len(cols) < 4:
            continue
        try:
            ram_bytes = int(cols[1]) if cols[1].isdigit() else 0
        except ValueError:
            ram_bytes = 0
        gpus.append(GPUInfo(
            vendor=_guess_vendor(cols[3]), name=cols[3],
            memory_mb=ram_bytes // (1024 * 1024) if ram_bytes else None,
            driver=cols[2],
        ))
    return gpus


def _parse_ps_video_controllers(json_text: str) -> list[GPUInfo]:
    import json as _json
    try:
        data = _json.loads(json_text)
    except Exception:  # noqa: BLE001
        return []
    if isinstance(data, dict):
        data = [data]
    gpus: list[GPUInfo] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("Name") or "").strip()
        if not name:
            continue
        ram = entry.get("AdapterRAM")
        try:
            ram_mb = int(ram) // (1024 * 1024) if ram else None
        except Exception:  # noqa: BLE001
            ram_mb = None
        gpus.append(GPUInfo(
            vendor=_guess_vendor(name), name=name,
            memory_mb=ram_mb, driver=str(entry.get("DriverVersion") or ""),
        ))
    return gpus


def _detect_linux_gpus() -> list[GPUInfo]:
    if platform.system() != "Linux":
        return []
    out = _run_silent(["lspci", "-mm"], timeout=2.0)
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


_SNAPSHOT_CACHE: Optional[SystemSnapshot] = None


def snapshot(refresh: bool = False) -> SystemSnapshot:
    """Return a cached system snapshot. The first call probes hardware; later
    calls reuse the cached result unless ``refresh=True``.

    Probes are short and time-bounded, but caching avoids any chance of the UI
    re-running ``wmic``/``nvidia-smi`` on every panel rebuild.
    """
    global _SNAPSHOT_CACHE
    if _SNAPSHOT_CACHE is not None and not refresh:
        return _SNAPSHOT_CACHE
    _SNAPSHOT_CACHE = SystemSnapshot(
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
    return _SNAPSHOT_CACHE
