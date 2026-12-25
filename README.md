# Plasma Color Control

NVIDIA Control Panel / AMD Adrenalin-style **per-monitor desktop color controls** for **KDE Plasma 6 on Wayland** — works on standard sRGB monitors, needs no hardware colorimeter, needs no root access or kernel modules, and persists across reboots natively through KWin.

> **Credit:** Built on the KWin `B2A` 3D-CLUT ICC profile technique created by **Matias Celiz** in [Celiz/plasma-vibrance](https://github.com/Celiz/plasma-vibrance).

## Features

- **Per-Monitor Color & Tone Controls**
  - **Digital Vibrance / Saturation** (`-100%` grayscale to `+100%` 2× vibrant, applied in gamma space like NVIDIA/AMD drivers on Windows)
  - **Brightness** (`-50%` to `+50%`)
  - **Contrast** (`-50%` to `+50%`)
  - **Gamma** (`0.50` to `2.50`, NVIDIA-style where `> 1.0` lifts shadows/midtones)
  - **Hue Rotation** (`-180°` to `+180°`, luma/gray-axis preserving)
  - **Color Temperature** (`-100` Cool ↔ `+100` Warm)
- **Per-Channel RGB Controls**
  - Independent **Red / Green / Blue Gain** (`-50%` to `+50%`)
  - Independent **Red / Green / Blue Gamma** (`0.50` to `2.00`)
- **Built-in & Custom Presets**
  - Ships with *Default (sRGB)*, *Vivid*, *Gaming Pop*, *FPS Visibility*, *Cinema*, *Warm / Cozy*, *Crisp / Cool*, and *Grayscale*
  - Save, apply, and delete your own custom presets
- **Visual Reference & Comparison**
  - Built-in grayscale ramp, shadow/highlight step patches, color & skin-tone swatches
  - **Hold to Compare** button to instantly preview original sRGB
- **Optional Monitor Hardware (DDC/CI) Tab**
  - Adjusts physical monitor backlight brightness, hardware contrast, and hardware RGB gains directly via `ddcutil` (when supported)
- **KDE Plasma 6 Panel Widget + Full CLI**
  - Quick sliders and preset switcher right in your panel
  - Zero background daemon required — KWin persists your active ICC profile across reboots

## Requirements

- **KDE Plasma 6** on **Wayland** (`kscreen-doctor`, KWin 6.1+)
- **Python 3.10+** and **`liblcms2`** (already installed with KWin)
- **PySide6** (or **PyQt6**) for the desktop window. If the system has neither, the app installs its own private copy in `~/.local/share/plasma-color-control/venv` (needs internet once, and again if a system update changes the Python version)
- *(Optional)* **`ddcutil`** for the Hardware (DDC/CI) tab

## Installation

```bash
git clone https://github.com/Geanyl17/plasma-color-control.git
cd plasma-color-control
./install.sh          # installs app, CLI, icon, desktop launcher & panel widget
./install.sh --panel  # also adds the widget directly to your Plasma panel
```

## Usage

### Desktop App & Panel Widget
- Launch **Plasma Color Control** from your application menu or run `plasma-color-control`.
- Click the **Plasma Color Control** widget on your panel for quick per-monitor sliders and preset switching.

### CLI
```bash
# Show connected monitors and current settings (JSON)
plasma-color-control --list

# Adjust individual parameters on a monitor
plasma-color-control --set DP-2 --vibrance 40 --contrast 8 --gamma 1.10

# Apply a named preset to one monitor or all monitors
plasma-color-control --set DP-2 --preset "Gaming Pop"
plasma-color-control --preset "Warm / Cozy"

# List presets
plasma-color-control --presets

# Reset a monitor (or all monitors) back to default sRGB
plasma-color-control --reset DP-2
plasma-color-control --reset
```

## How It Works

On Wayland, the compositor (KWin) owns the display output pipeline rather than `nvidia-settings` or X11 gamma tools. Since Plasma 6.1, KWin supports LUT-based ICC profiles (`B2A0`/`B2A1` `lut16Type` tags) evaluated directly in KWin's GPU shader when `preferAccuracy` is enabled.

Plasma Color Control generates a compact 25×25×25 3D-CLUT ICC v2 profile via `liblcms2` encoding your exact color transform in gamma space (matching the visual feel of Windows GPU drivers), applies it per output via `kscreen-doctor`, and stores your slider state in `~/.config/plasma-color-control/`. When all sliders are at default, it switches the output cleanly back to native `sRGB` (`preferEfficiency`).

## Uninstall

```bash
./uninstall.sh
```

## Credits & Acknowledgments

Huge credit to **Matias Celiz** ([@Celiz](https://github.com/Celiz)), creator of [plasma-vibrance](https://github.com/Celiz/plasma-vibrance) (MIT License). The core technique that makes this possible on KDE Plasma 6 Wayland — generating a v2 `lut16Type` `B2A0`/`B2A1` 3D-CLUT ICC profile via `liblcms2` in gamma space and applying it through KWin with `preferAccuracy` — comes directly from his work on `plasma-vibrance`. Plasma Color Control builds on that foundation to add brightness, contrast, gamma, hue, color temperature, per-channel RGB gain/gamma, presets, and DDC/CI hardware controls.

## License

MIT — see [LICENSE](LICENSE).
