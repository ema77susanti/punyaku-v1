"""Nuitka build driver — runs the Python Nuitka compiler with the right
options to produce ``build_dist/ASMR-Broadcaster.exe`` on Windows.

This script is invoked by ``build_exe.bat``. It works on macOS / Linux as
well, producing platform-native binaries.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "build_dist"
ICON = ROOT / "assets" / "icons" / "app.ico"
SPLASH = ROOT / "assets" / "splash.png"


def main() -> int:
    DIST.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable, "-m", "nuitka",
        "--standalone",
        "--assume-yes-for-downloads",
        "--enable-plugin=pyside6",
        "--include-package=app",
        "--include-package=fastapi",
        "--include-package=uvicorn",
        "--include-package=apscheduler",
        "--include-package=sqlalchemy",
        "--include-package=cryptography",
        "--include-package=pydantic",
        "--include-package-data=app",
        "--include-data-dir=assets=assets",
        "--include-data-dir=themes=themes",
        "--output-dir", str(DIST),
        "--output-filename", "ASMR-Broadcaster",
        "--company-name=ASMR Broadcaster",
        "--product-name=ASMR Broadcaster",
        "--product-version=1.0.0.0",
        "--file-description=ASMR Broadcaster 24/7 Live Streaming Engine",
        "--copyright=Proprietary",
        "--remove-output",
    ]

    if sys.platform == "win32":
        cmd.append("--windows-console-mode=disable")
        if ICON.exists():
            cmd.append(f"--windows-icon-from-ico={ICON}")
        if SPLASH.exists():
            cmd.append(f"--onefile-windows-splash-screen-image={SPLASH}")
        cmd.append("--onefile")
    elif sys.platform == "darwin":
        cmd.append("--macos-create-app-bundle")
        if (ROOT / "assets" / "icons" / "app.icns").exists():
            cmd.append(f"--macos-app-icon={ROOT / 'assets' / 'icons' / 'app.icns'}")
    else:
        cmd.append("--linux-onefile-icon=" + str(ROOT / "assets" / "icons" / "app.png"))

    cmd.append("main.py")

    print("Running:")
    print("  " + " ".join(shlex.quote(c) for c in cmd))
    proc = subprocess.run(cmd, cwd=ROOT)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
