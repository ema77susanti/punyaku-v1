"""Offline license + trial system.

Format
------
Licenses are short ASCII strings::

    ASMR-XXXXXXXX-YYYYYYYY-ZZZZZZZZ-SIG

The first three groups encode (UTF-8 → base32):

* Device id (or ``*`` for transferable licenses)
* ISO-formatted expiry date (or ``LIFETIME``)
* Feature flags (comma-separated)

``SIG`` is the truncated HMAC-SHA256 of the canonical payload, computed with
:data:`_SECRET`. Replace ``_SECRET`` with your vendor key before distribution
— users can still validate the trial keys produced at runtime even if the
secret is replaced because trial keys are signed by the same module.

The implementation is intentionally simple — it provides device binding,
expiry, and tamper-evidence, but it is **not** a substitute for a real DRM
service. The README is upfront about that.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.config.paths import license_file
from app.core.crypto import stable_device_id
from app.core.logger import get_logger

log = get_logger("license")

# Replace with a per-vendor secret before publishing builds.
_SECRET = os.environ.get("ASMR_LICENSE_SECRET", "asmr-broadcaster-default-vendor-key").encode("utf-8")
_TRIAL_DAYS = 7


def _b32(data: bytes) -> str:
    return base64.b32encode(data).decode("ascii").rstrip("=")


def _unb32(text: str) -> bytes:
    pad = "=" * ((8 - len(text) % 8) % 8)
    return base64.b32decode(text + pad)


def _canonical(device: str, expiry: str, features: list[str]) -> bytes:
    return f"{device}|{expiry}|{','.join(sorted(features))}".encode("utf-8")


def _sign(device: str, expiry: str, features: list[str]) -> str:
    mac = hmac.new(_SECRET, _canonical(device, expiry, features), hashlib.sha256).digest()
    return _b32(mac[:16])


def generate_license(device_id: str, expiry: _dt.date | None, features: list[str]) -> str:
    """Vendor-side helper to mint a key. Exposed for tests and trial generation."""
    expiry_str = expiry.isoformat() if expiry else "LIFETIME"
    dev_part = _b32(device_id.encode("utf-8"))
    exp_part = _b32(expiry_str.encode("utf-8"))
    feat_part = _b32(",".join(sorted(features)).encode("utf-8") or b"-")
    sig = _sign(device_id, expiry_str, features)
    return f"ASMR-{dev_part}-{exp_part}-{feat_part}-{sig}"


@dataclass
class LicenseInfo:
    valid: bool
    device_bound_to: str = ""
    expires_on: Optional[_dt.date] = None
    features: list[str] = None  # type: ignore[assignment]
    is_trial: bool = False
    days_remaining: Optional[int] = None
    error: str = ""

    def status_label(self) -> str:
        if self.is_trial and self.valid:
            return f"Trial — {self.days_remaining} day(s) remaining"
        if self.valid:
            return "Activated" if not self.expires_on else f"Activated — expires {self.expires_on.isoformat()}"
        return "Inactive"


class LicenseService:
    def __init__(self) -> None:
        self._cached: Optional[LicenseInfo] = None

    def current(self) -> LicenseInfo:
        if self._cached is not None:
            return self._cached
        info = self._load_disk_license()
        if info is None:
            info = self._load_or_create_trial()
        self._cached = info
        return info

    def activate(self, key: str) -> LicenseInfo:
        info = self._validate_key(key.strip())
        if info.valid:
            self._save_disk_license(key.strip())
            self._cached = info
        return info

    def deactivate(self) -> None:
        path = license_file()
        if path.exists():
            path.unlink()
        self._cached = None

    # --- internals ---------------------------------------------------

    def _validate_key(self, key: str) -> LicenseInfo:
        try:
            head, dev_part, exp_part, feat_part, sig = key.split("-", 4)
        except ValueError:
            return LicenseInfo(valid=False, error="Malformed license key.")
        if head != "ASMR":
            return LicenseInfo(valid=False, error="Unrecognised license prefix.")
        try:
            device = _unb32(dev_part).decode("utf-8")
            expiry = _unb32(exp_part).decode("utf-8")
            features_raw = _unb32(feat_part).decode("utf-8")
            features = [f for f in features_raw.split(",") if f and f != "-"]
        except (ValueError, UnicodeDecodeError) as exc:
            return LicenseInfo(valid=False, error=f"Decoding failed: {exc}")
        expected_sig = _sign(device, expiry, features)
        if not hmac.compare_digest(expected_sig, sig):
            return LicenseInfo(valid=False, error="Signature mismatch.")
        if device != "*" and device != stable_device_id():
            return LicenseInfo(valid=False, error="License bound to a different device.")
        expires_on: Optional[_dt.date] = None
        days_remaining: Optional[int] = None
        if expiry != "LIFETIME":
            try:
                expires_on = _dt.date.fromisoformat(expiry)
            except ValueError:
                return LicenseInfo(valid=False, error="Invalid expiry date.")
            today = _dt.date.today()
            if expires_on < today:
                return LicenseInfo(valid=False, error="License expired.")
            days_remaining = (expires_on - today).days
        return LicenseInfo(
            valid=True,
            device_bound_to=device,
            expires_on=expires_on,
            features=features,
            is_trial="trial" in features,
            days_remaining=days_remaining,
        )

    def _load_disk_license(self) -> Optional[LicenseInfo]:
        path = license_file()
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return self._validate_key(data.get("key", ""))
        except (json.JSONDecodeError, OSError):
            return None

    def _save_disk_license(self, key: str) -> None:
        path = license_file()
        path.write_text(json.dumps({"key": key}), encoding="utf-8")

    def _load_or_create_trial(self) -> LicenseInfo:
        trial_path = license_file().with_suffix(".trial")
        if trial_path.exists():
            try:
                key = trial_path.read_text(encoding="utf-8").strip()
                info = self._validate_key(key)
                if info.valid:
                    info.is_trial = True
                    return info
            except OSError:
                pass
        # Generate a fresh trial key bound to this device.
        expiry = _dt.date.today() + _dt.timedelta(days=_TRIAL_DAYS)
        key = generate_license(stable_device_id(), expiry, ["trial", "core"])
        try:
            trial_path.write_text(key, encoding="utf-8")
        except OSError:
            log.warning("Could not persist trial license at %s", trial_path)
        info = self._validate_key(key)
        info.is_trial = True
        return info


_SVC: Optional[LicenseService] = None


def get_license_service() -> LicenseService:
    global _SVC
    if _SVC is None:
        _SVC = LicenseService()
    return _SVC
