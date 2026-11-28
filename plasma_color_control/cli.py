"""Command-line interface for Plasma Color Control (also used by the Plasma widget)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import __version__
from . import ddc
from .kscreen import apply_settings, list_outputs, reset_all_outputs
from .model import ColorSettings, all_presets, load_state


def _get_output_settings(name: str, state: dict) -> ColorSettings:
    return state.get(name, ColorSettings()).clamped()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="plasma-color-control",
        description="Per-monitor color controls (vibrance, brightness, contrast, gamma, hue, temperature, RGB & DDC/CI) for KDE Plasma 6 Wayland.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--list", action="store_true", help="Print connected outputs and current settings as JSON")
    p.add_argument("--presets", action="store_true", help="Print available presets as JSON")
    p.add_argument("--set", metavar="OUTPUT", help="Apply settings to a specific output (e.g. DP-2)")
    p.add_argument("--preset", metavar="NAME", help="Apply a named preset (with --set OUTPUT, or all outputs if omitted)")
    p.add_argument("--reset", nargs="?", const="ALL", metavar="OUTPUT", help="Reset OUTPUT (or all outputs) to sRGB")

    # Individual adjustment flags used with --set OUTPUT
    p.add_argument("--vibrance", type=int, help="Digital vibrance / saturation (-100..100)")
    p.add_argument("--brightness", type=int, help="Brightness (-50..50)")
    p.add_argument("--contrast", type=int, help="Contrast (-50..50)")
    p.add_argument("--gamma", type=float, help="Master gamma (0.50..2.50)")
    p.add_argument("--hue", type=int, help="Hue rotation in degrees (-180..180)")
    p.add_argument("--temperature", type=int, help="Color temperature (-100 cool .. +100 warm)")
    p.add_argument("--red", type=int, help="Red channel gain (-50..50)")
    p.add_argument("--green", type=int, help="Green channel gain (-50..50)")
    p.add_argument("--blue", type=int, help="Blue channel gain (-50..50)")
    p.add_argument("--red-gamma", type=float, help="Red channel gamma (0.50..2.00)")
    p.add_argument("--green-gamma", type=float, help="Green channel gamma (0.50..2.00)")
    p.add_argument("--blue-gamma", type=float, help="Blue channel gamma (0.50..2.00)")

    # Optional DDC/CI hardware commands
    p.add_argument("--ddc-list", action="store_true", help="List DDC/CI capable displays as JSON")
    p.add_argument("--ddc-set", nargs=3, metavar=("OUTPUT", "FEATURE", "VALUE"),
                   help="Set hardware DDC feature (brightness|contrast|red|green|blue) on OUTPUT")
    return p


def run_cli(argv: Optional[List[str]] = None) -> Optional[int]:
    """Run CLI actions if CLI flags are present; return None to launch the GUI."""
    args_list = sys.argv[1:] if argv is None else argv
    if not args_list:
        return None

    parser = build_parser()
    args = parser.parse_args(args_list)

    if args.list:
        state = load_state()
        outputs = list_outputs()
        payload = []
        for o in outputs:
            s = _get_output_settings(o.name, state)
            # If KWin is currently on sRGB, reflect default unless state matches active ICC
            if o.color_source.lower() == "srgb" and not o.icc_path:
                s = ColorSettings()
            payload.append({
                "name": o.name,
                "label": o.label,
                "model": o.model,
                "width": o.width,
                "height": o.height,
                "refresh": round(o.refresh, 1),
                "settings": s.to_dict(),
            })
        print(json.dumps(payload, indent=2))
        return 0

    if args.presets:
        presets = {name: s.to_dict() for name, s in all_presets().items()}
        print(json.dumps(presets, indent=2))
        return 0

    if args.ddc_list:
        displays = {
            k: {"connector": v.connector, "bus": v.bus, "model": v.model}
            for k, v in ddc.detect_displays().items()
        }
        print(json.dumps(displays, indent=2))
        return 0

    if args.ddc_set:
        output_name, feature, raw_val = args.ddc_set
        displays = ddc.detect_displays()
        if output_name not in displays:
            print(f"Error: No DDC/CI display found for {output_name}", file=sys.stderr)
            return 1
        ok = ddc.set_vcp(displays[output_name].bus, feature, int(raw_val))
        return 0 if ok else 1

    if args.reset is not None:
        if args.reset == "ALL":
            reset_all_outputs()
        else:
            apply_settings(args.reset, ColorSettings())
        return 0

    if args.preset is not None:
        presets = all_presets()
        if args.preset not in presets:
            print(f"Error: Unknown preset '{args.preset}'. Available: {', '.join(presets)}", file=sys.stderr)
            return 1
        target_settings = presets[args.preset]
        if args.set:
            apply_settings(args.set, target_settings)
        else:
            for o in list_outputs():
                apply_settings(o.name, target_settings)
        return 0

    if args.set:
        state = load_state()
        cur = _get_output_settings(args.set, state)
        updated = ColorSettings(
            vibrance=cur.vibrance if args.vibrance is None else args.vibrance,
            brightness=cur.brightness if args.brightness is None else args.brightness,
            contrast=cur.contrast if args.contrast is None else args.contrast,
            gamma=cur.gamma if args.gamma is None else args.gamma,
            hue=cur.hue if args.hue is None else args.hue,
            temperature=cur.temperature if args.temperature is None else args.temperature,
            red=cur.red if args.red is None else args.red,
            green=cur.green if args.green is None else args.green,
            blue=cur.blue if args.blue is None else args.blue,
            red_gamma=cur.red_gamma if args.red_gamma is None else args.red_gamma,
            green_gamma=cur.green_gamma if args.green_gamma is None else args.green_gamma,
            blue_gamma=cur.blue_gamma if args.blue_gamma is None else args.blue_gamma,
        ).clamped()
        apply_settings(args.set, updated)
        return 0

    parser.print_help()
    return 0
