"""Optional hardware monitor controls via ddcutil (DDC/CI)."""

from __future__ import annotations

from dataclasses import dataclass
import re
import shutil
import subprocess
from typing import Dict, Optional, Tuple

VCP_CODES = {
    "brightness": "10",
    "contrast": "12",
    "red": "16",
    "green": "18",
    "blue": "1A",
}


@dataclass
class DdcDisplay:
    connector: str
    bus: int
    model: str


def is_available() -> bool:
    return shutil.which("ddcutil") is not None


def detect_displays() -> Dict[str, DdcDisplay]:
    """Return mapping of DRM connector name (e.g. 'DP-2') -> DdcDisplay."""
    if not is_available():
        return {}
    try:
        out = subprocess.check_output(
            ["ddcutil", "detect", "--brief"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return {}

    result: Dict[str, DdcDisplay] = {}
    cur_bus: Optional[int] = None
    cur_conn: Optional[str] = None
    cur_model = ""

    def _flush():
        if cur_bus is not None and cur_conn:
            result[cur_conn] = DdcDisplay(connector=cur_conn, bus=cur_bus, model=cur_model)

    for line in out.splitlines():
        if line.startswith("Display "):
            _flush()
            cur_bus = None
            cur_conn = None
            cur_model = ""
            continue
        m_bus = re.search(r"/dev/i2c-(\d+)", line)
        if m_bus:
            cur_bus = int(m_bus.group(1))
        m_conn = re.search(r"DRM connector:\s+card\d+-(.+)", line)
        if m_conn:
            cur_conn = m_conn.group(1).strip()
        m_mod = re.search(r"Monitor:\s+(.+)", line)
        if m_mod:
            cur_model = m_mod.group(1).strip()
    _flush()
    return result


def get_vcp(bus: int, feature: str) -> Optional[Tuple[int, int]]:
    """Read (current, max) for a VCP code on an I2C bus."""
    if not is_available():
        return None
    code = VCP_CODES.get(feature, feature)
    try:
        out = subprocess.check_output(
            ["ddcutil", "--bus", str(bus), "getvcp", code, "--brief"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None
    # Example brief output: "VCP 10 C 77 100"
    parts = out.split()
    if len(parts) >= 5 and parts[2] == "C":
        try:
            return int(parts[3]), int(parts[4])
        except ValueError:
            return None
    return None


def set_vcp(bus: int, feature: str, value: int) -> bool:
    if not is_available():
        return False
    code = VCP_CODES.get(feature, feature)
    try:
        subprocess.run(
            ["ddcutil", "--bus", str(bus), "setvcp", code, str(int(value))],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False
