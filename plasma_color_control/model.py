"""Data models, presets, and JSON persistence for Plasma Color Control."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from typing import Dict, Any

CONFIG_DIR = os.path.expanduser("~/.config/plasma-color-control")
STATE_PATH = os.path.join(CONFIG_DIR, "state.json")
PRESETS_PATH = os.path.join(CONFIG_DIR, "presets.json")


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


@dataclass
class ColorSettings:
    """Per-monitor software color adjustments applied via KWin 3D-CLUT ICC profile."""

    vibrance: int = 0        # -100 (grayscale) .. +100 (2x saturation)
    brightness: int = 0      # -50 .. +50
    contrast: int = 0        # -50 .. +50
    gamma: float = 1.0       # 0.50 .. 2.50 (1.00 = neutral; >1 brightens midtones)
    hue: int = 0             # -180 .. +180 degrees
    temperature: int = 0     # -100 (cool) .. +100 (warm)
    red: int = 0             # -50 .. +50 (% channel gain)
    green: int = 0           # -50 .. +50 (% channel gain)
    blue: int = 0            # -50 .. +50 (% channel gain)
    red_gamma: float = 1.0   # 0.50 .. 2.00
    green_gamma: float = 1.0 # 0.50 .. 2.00
    blue_gamma: float = 1.0  # 0.50 .. 2.00

    def clamped(self) -> "ColorSettings":
        return ColorSettings(
            vibrance=int(round(_clamp(self.vibrance, -100, 100))),
            brightness=int(round(_clamp(self.brightness, -50, 50))),
            contrast=int(round(_clamp(self.contrast, -50, 50))),
            gamma=round(_clamp(float(self.gamma), 0.50, 2.50), 2),
            hue=int(round(_clamp(self.hue, -180, 180))),
            temperature=int(round(_clamp(self.temperature, -100, 100))),
            red=int(round(_clamp(self.red, -50, 50))),
            green=int(round(_clamp(self.green, -50, 50))),
            blue=int(round(_clamp(self.blue, -50, 50))),
            red_gamma=round(_clamp(float(self.red_gamma), 0.50, 2.00), 2),
            green_gamma=round(_clamp(float(self.green_gamma), 0.50, 2.00), 2),
            blue_gamma=round(_clamp(float(self.blue_gamma), 0.50, 2.00), 2),
        )

    def is_default(self) -> bool:
        c = self.clamped()
        return (
            c.vibrance == 0
            and c.brightness == 0
            and c.contrast == 0
            and abs(c.gamma - 1.0) < 1e-6
            and c.hue == 0
            and c.temperature == 0
            and c.red == 0
            and c.green == 0
            and c.blue == 0
            and abs(c.red_gamma - 1.0) < 1e-6
            and abs(c.green_gamma - 1.0) < 1e-6
            and abs(c.blue_gamma - 1.0) < 1e-6
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self.clamped())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ColorSettings":
        fields = {f: data[f] for f in cls.__dataclass_fields__ if f in data}
        return cls(**fields).clamped()

    def short_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()[:10]


BUILTIN_PRESETS: Dict[str, ColorSettings] = {
    "Default (sRGB)": ColorSettings(),
    "Vivid": ColorSettings(vibrance=35, contrast=6),
    "Gaming Pop": ColorSettings(vibrance=55, contrast=10, gamma=1.12),
    "FPS Visibility": ColorSettings(vibrance=65, brightness=4, contrast=8, gamma=1.25),
    "Cinema": ColorSettings(vibrance=15, contrast=12, gamma=0.92, temperature=12),
    "Warm / Cozy": ColorSettings(vibrance=10, temperature=35),
    "Crisp / Cool": ColorSettings(vibrance=20, contrast=5, temperature=-20),
    "Grayscale": ColorSettings(vibrance=-100),
}


def load_state(path: str = STATE_PATH) -> Dict[str, ColorSettings]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return {k: ColorSettings.from_dict(v) for k, v in raw.items() if isinstance(v, dict)}
    except (OSError, ValueError, TypeError):
        return {}


def save_state(state: Dict[str, ColorSettings], path: str = STATE_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {k: v.to_dict() for k, v in state.items()}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


def load_user_presets(path: str = PRESETS_PATH) -> Dict[str, ColorSettings]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return {k: ColorSettings.from_dict(v) for k, v in raw.items() if isinstance(v, dict)}
    except (OSError, ValueError, TypeError):
        return {}


def save_user_presets(presets: Dict[str, ColorSettings], path: str = PRESETS_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {k: v.to_dict() for k, v in presets.items()}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


def all_presets(path: str = PRESETS_PATH) -> Dict[str, ColorSettings]:
    merged = dict(BUILTIN_PRESETS)
    merged.update(load_user_presets(path))
    return merged
