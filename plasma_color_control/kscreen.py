"""KDE Plasma 6 kscreen-doctor integration."""

from __future__ import annotations

from dataclasses import dataclass
import glob
import json
import os
import subprocess
from typing import List

from .icc import ICC_DIR, generate_icc
from .model import ColorSettings, load_state, save_state


@dataclass
class OutputInfo:
    name: str
    model: str
    vendor: str
    width: int
    height: int
    refresh: float
    icc_path: str
    color_source: str

    @property
    def label(self) -> str:
        head = f"{self.name} · {self.model}" if self.model else self.name
        if self.width and self.height:
            hz = f"@{int(round(self.refresh))}Hz" if self.refresh else ""
            return f"{head} ({self.width}×{self.height}{hz})"
        return head


def list_outputs() -> List[OutputInfo]:
    raw = subprocess.check_output(["kscreen-doctor", "-j"], stderr=subprocess.DEVNULL)
    data = json.loads(raw)
    outputs: List[OutputInfo] = []
    for o in data.get("outputs", []):
        if not (o.get("enabled") and o.get("connected")):
            continue
        size = o.get("size") or {}
        width = int(size.get("width", 0))
        height = int(size.get("height", 0))
        refresh = 0.0
        cur_mode = o.get("currentModeId")
        for m in o.get("modes", []):
            if m.get("id") == cur_mode:
                refresh = float(m.get("refreshRate", 0.0))
                if not width:
                    ms = m.get("size") or {}
                    width = int(ms.get("width", 0))
                    height = int(ms.get("height", 0))
                break
        edid = o.get("edid") or {}
        model = str(o.get("model") or edid.get("name") or "").strip()
        vendor = str(o.get("vendor") or edid.get("vendor") or "").strip()
        outputs.append(
            OutputInfo(
                name=str(o["name"]),
                model=model,
                vendor=vendor,
                width=width,
                height=height,
                refresh=refresh,
                icc_path=str(o.get("iccProfilePath") or ""),
                color_source=str(o.get("colorProfileSource") or ""),
            )
        )
    return outputs


def _cleanup_old_profiles(output_name: str, keep_basename: str | None) -> None:
    pattern = os.path.join(ICC_DIR, f"pcc-{output_name}-*.icc")
    for path in glob.glob(pattern):
        if os.path.basename(path) != keep_basename:
            try:
                os.remove(path)
            except OSError:
                pass


def apply_settings(output_name: str, settings: ColorSettings, persist_state: bool = True) -> None:
    """Apply ColorSettings to an output via KWin ICC profile (or reset to sRGB if default)."""
    clean = settings.clamped()
    if clean.is_default():
        args = [
            f"output.{output_name}.colorProfileSource.sRGB",
            f"output.{output_name}.colorPowerTradeoff.preferEfficiency",
        ]
        keep = None
    else:
        path = generate_icc(output_name, clean)
        args = [
            f"output.{output_name}.iccprofile.{path}",
            f"output.{output_name}.colorProfileSource.ICC",
            f"output.{output_name}.colorPowerTradeoff.preferAccuracy",
        ]
        keep = os.path.basename(path)

    subprocess.run(
        ["kscreen-doctor", *args],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _cleanup_old_profiles(output_name, keep)

    if persist_state:
        state = load_state()
        if clean.is_default():
            state.pop(output_name, None)
        else:
            state[output_name] = clean
        save_state(state)


def reset_all_outputs() -> None:
    for out in list_outputs():
        apply_settings(out.name, ColorSettings(), persist_state=True)
