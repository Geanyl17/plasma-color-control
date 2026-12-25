"""Native Qt6 (PySide6 / PyQt6) desktop UI for Plasma Color Control."""

from __future__ import annotations

import sys
from typing import Callable, Dict, List, Optional

try:
    from PySide6.QtCore import Qt, QThread, QTimer, Signal
    from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
    from PySide6.QtWidgets import (
        QApplication,
        QComboBox,
        QDoubleSpinBox,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QInputDialog,
        QLabel,
        QMessageBox,
        QPushButton,
        QScrollArea,
        QSlider,
        QSpinBox,
        QTabWidget,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal as Signal  # type: ignore
    from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen  # type: ignore
    from PyQt6.QtWidgets import (  # type: ignore
        QApplication,
        QComboBox,
        QDoubleSpinBox,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QInputDialog,
        QLabel,
        QMessageBox,
        QPushButton,
        QScrollArea,
        QSlider,
        QSpinBox,
        QTabWidget,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

from . import APP_ID, APP_NAME, __version__
from . import ddc
from .kscreen import OutputInfo, apply_settings, list_outputs
from .model import (
    BUILTIN_PRESETS,
    ColorSettings,
    all_presets,
    load_state,
    load_user_presets,
    save_user_presets,
)


class ColorReferenceBar(QWidget):
    """Visual reference strip (grayscale ramp + near-black/white + RGBCMY + skin tones)."""

    SWATCHES = [
        "#080808", "#141414", "#242424", "#e0e0e0", "#f0f0f0", "#f8f8f8",
        "#e53935", "#fb8c00", "#fdd835", "#43a047", "#00acc1", "#1e88e5", "#8e24aa",
        "#f2ccb7", "#d69c7a", "#8d5524",
    ]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(44)
        self.setToolTip("Live visual reference: grayscale ramp, shadow/highlight steps, colors & skin tones")

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w = self.width()
        h = self.height()
        half = h // 2

        # Top half: smooth grayscale gradient
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor(0, 0, 0))
        grad.setColorAt(0.5, QColor(128, 128, 128))
        grad.setColorAt(1.0, QColor(255, 255, 255))
        p.fillRect(0, 0, w, half, grad)

        # Bottom half: color & near-black/near-white swatches
        n = len(self.SWATCHES)
        sw = w / n
        for idx, hex_col in enumerate(self.SWATCHES):
            x0 = int(idx * sw)
            x1 = int((idx + 1) * sw)
            p.fillRect(x0, half, x1 - x0, h - half, QColor(hex_col))

        p.setPen(QPen(QColor(120, 120, 120, 120), 1))
        p.drawRect(0, 0, w - 1, h - 1)
        p.end()


class SliderRow(QWidget):
    """Reusable labeled slider + numeric box + one-click reset button."""

    valueCommitted = Signal()

    def __init__(
        self,
        label: str,
        minimum: float,
        maximum: float,
        default: float,
        suffix: str = "%",
        decimals: int = 0,
        step: float = 1.0,
        accent_color: Optional[str] = None,
        tooltip: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._default = default
        self._decimals = decimals
        self._scale = 10 ** decimals
        self._updating = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)

        self.label = QLabel(label)
        self.label.setFixedWidth(122)
        if accent_color:
            self.label.setStyleSheet(f"color: {accent_color}; font-weight: 600;")
        if tooltip:
            self.label.setToolTip(tooltip)
            self.setToolTip(tooltip)
        layout.addWidget(self.label)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(int(round(minimum * self._scale)), int(round(maximum * self._scale)))
        self.slider.setValue(int(round(default * self._scale)))
        self.slider.setSingleStep(max(1, int(round(step * self._scale))))
        layout.addWidget(self.slider, 1)

        if decimals == 0:
            self.spin = QSpinBox()
            self.spin.setRange(int(minimum), int(maximum))
            self.spin.setSingleStep(int(step))
            self.spin.setSuffix(suffix)
            self.spin.setValue(int(default))
        else:
            self.spin = QDoubleSpinBox()
            self.spin.setDecimals(decimals)
            self.spin.setRange(minimum, maximum)
            self.spin.setSingleStep(step)
            self.spin.setSuffix(suffix)
            self.spin.setValue(default)
        self.spin.setFixedWidth(84)
        layout.addWidget(self.spin)

        self.reset_btn = QToolButton()
        self.reset_btn.setText("↺")
        self.reset_btn.setToolTip(f"Reset {label} to default")
        self.reset_btn.setFixedWidth(26)
        layout.addWidget(self.reset_btn)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(160)
        self._debounce.timeout.connect(self.valueCommitted.emit)

        self.slider.valueChanged.connect(self._on_slider_changed)
        self.slider.sliderReleased.connect(self._on_slider_released)
        self.spin.valueChanged.connect(self._on_spin_changed)
        self.reset_btn.clicked.connect(self.reset_to_default)

    def value(self) -> float:
        return float(self.spin.value())

    def int_value(self) -> int:
        return int(round(self.spin.value()))

    def set_value(self, val: float, emit: bool = False) -> None:
        self._updating = True
        try:
            self.slider.setValue(int(round(val * self._scale)))
            if self._decimals == 0:
                self.spin.setValue(int(round(val)))
            else:
                self.spin.setValue(float(val))
        finally:
            self._updating = False
        if emit:
            self.valueCommitted.emit()

    def reset_to_default(self) -> None:
        self.set_value(self._default, emit=True)

    def _on_slider_changed(self, raw: int) -> None:
        if self._updating:
            return
        self._updating = True
        try:
            val = raw / self._scale
            if self._decimals == 0:
                self.spin.setValue(int(round(val)))
            else:
                self.spin.setValue(val)
        finally:
            self._updating = False
        if not self.slider.isSliderDown():
            self._debounce.start()

    def _on_slider_released(self) -> None:
        self._debounce.stop()
        self.valueCommitted.emit()

    def _on_spin_changed(self, val: float) -> None:
        if self._updating:
            return
        self._updating = True
        try:
            self.slider.setValue(int(round(float(val) * self._scale)))
        finally:
            self._updating = False
        self._debounce.start()


class DdcProbeThread(QThread):
    """Reads DDC/CI capabilities & current values off the UI thread."""

    finished_probe = Signal(object)

    def __init__(self, connector: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._connector = connector

    def run(self) -> None:
        displays = ddc.detect_displays()
        info = displays.get(self._connector)
        if not info:
            self.finished_probe.emit(None)
            return
        values = {}
        for feat in ("brightness", "contrast", "red", "green", "blue"):
            res = ddc.get_vcp(info.bus, feat)
            if res is not None:
                values[feat] = res
        self.finished_probe.emit({"bus": info.bus, "model": info.model, "values": values})


class DdcSetThread(QThread):
    finished_set = Signal(str, int, bool)

    def __init__(self, bus: int, feature: str, value: int, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._bus = bus
        self._feature = feature
        self._value = value

    def run(self) -> None:
        ok = ddc.set_vcp(self._bus, self._feature, self._value)
        self.finished_set.emit(self._feature, self._value, ok)


class MonitorPanel(QWidget):
    """Full per-monitor control panel (Software ICC + RGB Channels + Hardware DDC/CI)."""

    statusMessage = Signal(str)

    def __init__(self, output: OutputInfo, initial: ColorSettings, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.output = output
        self._bus: Optional[int] = None
        self._ddc_workers: List[QThread] = []
        self._batch_updating = False

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        # Reference strip
        root.addWidget(ColorReferenceBar())

        # Sub-tabs: Color & Tone | RGB Channels | Monitor Hardware (DDC/CI)
        self.subtabs = QTabWidget()
        root.addWidget(self.subtabs, 1)

        # --- Tab 1: Color & Tone ---
        tone_page = QWidget()
        tone_lay = QVBoxLayout(tone_page)
        tone_lay.setSpacing(6)

        self.vibrance = SliderRow(
            "Digital Vibrance", -100, 100, initial.vibrance, "%", 0, 1,
            tooltip="Color saturation (-100% = grayscale, 0% = default, +100% = 2x saturation)",
        )
        self.brightness = SliderRow(
            "Brightness", -50, 50, initial.brightness, "%", 0, 1,
            tooltip="Software luminance offset (-50% to +50%)",
        )
        self.contrast = SliderRow(
            "Contrast", -50, 50, initial.contrast, "%", 0, 1,
            tooltip="Contrast around mid-gray (-50% to +50%)",
        )
        self.gamma = SliderRow(
            "Gamma", 0.50, 2.50, initial.gamma, "", 2, 0.05,
            tooltip="Midtone gamma (1.00 = default, higher = brighter shadows/midtones)",
        )
        self.hue = SliderRow(
            "Hue", -180, 180, initial.hue, "°", 0, 1,
            tooltip="Rotate color hue around neutral gray (-180° to +180°)",
        )
        self.temperature = SliderRow(
            "Temperature", -100, 100, initial.temperature, "", 0, 1,
            tooltip="White balance tint (-100 = cooler/blue, +100 = warmer/amber)",
        )

        self._sw_sliders: List[SliderRow] = [
            self.vibrance,
            self.brightness,
            self.contrast,
            self.gamma,
            self.hue,
            self.temperature,
        ]
        for row in self._sw_sliders:
            row.valueCommitted.connect(self._on_software_changed)
            tone_lay.addWidget(row)
        tone_lay.addStretch(1)
        self.subtabs.addTab(tone_page, "Color && Tone")

        # --- Tab 2: RGB Channels ---
        rgb_page = QWidget()
        rgb_lay = QVBoxLayout(rgb_page)
        rgb_lay.setSpacing(10)

        gain_box = QGroupBox("Channel Gain")
        gain_lay = QVBoxLayout(gain_box)
        self.red = SliderRow("Red Gain", -50, 50, initial.red, "%", 0, 1, accent_color="#e5534b")
        self.green = SliderRow("Green Gain", -50, 50, initial.green, "%", 0, 1, accent_color="#57ab5a")
        self.blue = SliderRow("Blue Gain", -50, 50, initial.blue, "%", 0, 1, accent_color="#539bf5")
        for row in (self.red, self.green, self.blue):
            row.valueCommitted.connect(self._on_software_changed)
            gain_lay.addWidget(row)
        rgb_lay.addWidget(gain_box)

        gamma_box = QGroupBox("Channel Gamma")
        gamma_lay = QVBoxLayout(gamma_box)
        self.red_gamma = SliderRow("Red Gamma", 0.50, 2.00, initial.red_gamma, "", 2, 0.05, accent_color="#e5534b")
        self.green_gamma = SliderRow("Green Gamma", 0.50, 2.00, initial.green_gamma, "", 2, 0.05, accent_color="#57ab5a")
        self.blue_gamma = SliderRow("Blue Gamma", 0.50, 2.00, initial.blue_gamma, "", 2, 0.05, accent_color="#539bf5")
        for row in (self.red_gamma, self.green_gamma, self.blue_gamma):
            row.valueCommitted.connect(self._on_software_changed)
            gamma_lay.addWidget(row)
        rgb_lay.addWidget(gamma_box)
        rgb_lay.addStretch(1)
        self.subtabs.addTab(rgb_page, "RGB Channels")

        # --- Tab 3: Monitor Hardware (DDC/CI) ---
        self.ddc_page = QWidget()
        self.ddc_lay = QVBoxLayout(self.ddc_page)
        self.ddc_status = QLabel("Detecting monitor DDC/CI hardware controls…")
        self.ddc_status.setWordWrap(True)
        self.ddc_lay.addWidget(self.ddc_status)
        self.ddc_rows_container = QVBoxLayout()
        self.ddc_lay.addLayout(self.ddc_rows_container)
        self.ddc_lay.addStretch(1)
        self.subtabs.addTab(self.ddc_page, "Hardware (DDC/CI)")

        self._start_ddc_probe()

    def current_settings(self) -> ColorSettings:
        return ColorSettings(
            vibrance=self.vibrance.int_value(),
            brightness=self.brightness.int_value(),
            contrast=self.contrast.int_value(),
            gamma=self.gamma.value(),
            hue=self.hue.int_value(),
            temperature=self.temperature.int_value(),
            red=self.red.int_value(),
            green=self.green.int_value(),
            blue=self.blue.int_value(),
            red_gamma=self.red_gamma.value(),
            green_gamma=self.green_gamma.value(),
            blue_gamma=self.blue_gamma.value(),
        ).clamped()

    def load_settings(self, s: ColorSettings, apply_now: bool = True) -> None:
        self._batch_updating = True
        try:
            c = s.clamped()
            self.vibrance.set_value(c.vibrance)
            self.brightness.set_value(c.brightness)
            self.contrast.set_value(c.contrast)
            self.gamma.set_value(c.gamma)
            self.hue.set_value(c.hue)
            self.temperature.set_value(c.temperature)
            self.red.set_value(c.red)
            self.green.set_value(c.green)
            self.blue.set_value(c.blue)
            self.red_gamma.set_value(c.red_gamma)
            self.green_gamma.set_value(c.green_gamma)
            self.blue_gamma.set_value(c.blue_gamma)
        finally:
            self._batch_updating = False
        if apply_now:
            self.apply_current()

    def _on_software_changed(self) -> None:
        if not self._batch_updating:
            self.apply_current()

    def apply_current(self, persist: bool = True) -> None:
        s = self.current_settings()
        try:
            apply_settings(self.output.name, s, persist_state=persist)
            if s.is_default():
                self.statusMessage.emit(f"{self.output.name}: Reset to default sRGB")
            else:
                self.statusMessage.emit(
                    f"{self.output.name}: Applied (Vibrance {s.vibrance:+d}%, "
                    f"Brightness {s.brightness:+d}%, Contrast {s.contrast:+d}%, Gamma {s.gamma:.2f})"
                )
        except Exception as exc:
            self.statusMessage.emit(f"{self.output.name}: Error applying profile — {exc}")

    def preview_default(self, enable_original: bool) -> None:
        """Temporarily show default sRGB while holding 'Compare', without overwriting saved state."""
        try:
            if enable_original:
                apply_settings(self.output.name, ColorSettings(), persist_state=False)
                self.statusMessage.emit(f"{self.output.name}: Showing original sRGB (release to restore)")
            else:
                self.apply_current(persist=False)
        except Exception as exc:
            self.statusMessage.emit(f"{self.output.name}: Compare error — {exc}")

    def _start_ddc_probe(self) -> None:
        if not ddc.is_available():
            self.ddc_status.setText("ddcutil is not installed. Hardware DDC/CI controls are unavailable.")
            return
        worker = DdcProbeThread(self.output.name, self)
        worker.finished_probe.connect(self._on_ddc_probed)
        self._ddc_workers.append(worker)
        worker.start()

    def _on_ddc_probed(self, result) -> None:
        if not result or not result.get("values"):
            self.ddc_status.setText(
                "DDC/CI hardware controls were not detected on this monitor "
                "(enable DDC/CI in your monitor OSD or check /dev/i2c-* permissions)."
            )
            return
        self._bus = result["bus"]
        self.ddc_status.setText(
            f"Connected via I²C bus {self._bus} ({result['model']}). "
            "Changes here adjust the physical monitor hardware directly."
        )
        labels = [
            ("brightness", "Backlight", None),
            ("contrast", "HW Contrast", None),
            ("red", "HW Red Gain", "#e5534b"),
            ("green", "HW Green Gain", "#57ab5a"),
            ("blue", "HW Blue Gain", "#539bf5"),
        ]
        for key, label, color in labels:
            if key not in result["values"]:
                continue
            cur, mx = result["values"][key]
            row = SliderRow(label, 0, mx, cur, "", 0, 1, accent_color=color)
            row.valueCommitted.connect(lambda k=key, r=row: self._set_ddc(k, r.int_value()))
            self.ddc_rows_container.addWidget(row)

    def _set_ddc(self, feature: str, value: int) -> None:
        if self._bus is None:
            return
        self.statusMessage.emit(f"{self.output.name}: Setting monitor hardware {feature} -> {value}…")
        worker = DdcSetThread(self._bus, feature, value, self)
        worker.finished_set.connect(
            lambda feat, val, ok: self.statusMessage.emit(
                f"{self.output.name}: Monitor hardware {feat} set to {val}"
                if ok
                else f"{self.output.name}: Failed to set hardware {feat}"
            )
        )
        self._ddc_workers.append(worker)
        worker.start()


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(560, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        # Header & Preset bar
        top = QHBoxLayout()
        top.setSpacing(8)

        preset_lbl = QLabel("Preset:")
        top.addWidget(preset_lbl)

        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(180)
        top.addWidget(self.preset_combo)

        apply_preset_btn = QPushButton("Apply")
        apply_preset_btn.setToolTip("Apply selected preset to the active monitor")
        apply_preset_btn.clicked.connect(self._apply_selected_preset)
        top.addWidget(apply_preset_btn)

        save_preset_btn = QPushButton("Save…")
        save_preset_btn.setToolTip("Save current monitor sliders as a custom preset")
        save_preset_btn.clicked.connect(self._save_preset)
        top.addWidget(save_preset_btn)

        self.delete_preset_btn = QPushButton("Delete")
        self.delete_preset_btn.setToolTip("Delete selected custom preset")
        self.delete_preset_btn.clicked.connect(self._delete_preset)
        top.addWidget(self.delete_preset_btn)

        top.addStretch(1)

        self.compare_btn = QPushButton("Hold to Compare")
        self.compare_btn.setToolTip("Press and hold to preview default sRGB")
        self.compare_btn.pressed.connect(lambda: self._compare(True))
        self.compare_btn.released.connect(lambda: self._compare(False))
        top.addWidget(self.compare_btn)

        root.addLayout(top)

        # Monitor tabs
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self.panels: List[MonitorPanel] = []
        state = load_state()
        outputs = list_outputs()

        if not outputs:
            empty = QLabel("No active Wayland displays detected via kscreen-doctor.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            root.addWidget(empty)
        else:
            for out in outputs:
                initial = state.get(out.name, ColorSettings())
                if out.color_source.lower() == "srgb" and not out.icc_path:
                    initial = ColorSettings()
                panel = MonitorPanel(out, initial)
                panel.statusMessage.connect(self._set_status)
                self.panels.append(panel)
                self.tabs.addTab(panel, out.label)

        # Bottom action bar
        bottom = QHBoxLayout()
        self.status_label = QLabel("Drag any slider; changes apply live on release.")
        bottom.addWidget(self.status_label, 1)

        reset_one = QPushButton("Reset Display")
        reset_one.clicked.connect(self._reset_current)
        bottom.addWidget(reset_one)

        reset_all = QPushButton("Reset All (sRGB)")
        reset_all.clicked.connect(self._reset_all)
        bottom.addWidget(reset_all)

        root.addLayout(bottom)

        self._reload_presets()
        self.preset_combo.currentTextChanged.connect(self._update_delete_enabled)
        self._update_delete_enabled()

    def _active_panel(self) -> Optional[MonitorPanel]:
        idx = self.tabs.currentIndex()
        if 0 <= idx < len(self.panels):
            return self.panels[idx]
        return None

    def _set_status(self, msg: str) -> None:
        self.status_label.setText(msg)

    def _reload_presets(self, select: Optional[str] = None) -> None:
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        for name in all_presets():
            self.preset_combo.addItem(name)
        if select:
            idx = self.preset_combo.findText(select)
            if idx >= 0:
                self.preset_combo.setCurrentIndex(idx)
        self.preset_combo.blockSignals(False)
        self._update_delete_enabled()

    def _update_delete_enabled(self) -> None:
        name = self.preset_combo.currentText()
        self.delete_preset_btn.setEnabled(name not in BUILTIN_PRESETS and bool(name))

    def _apply_selected_preset(self) -> None:
        panel = self._active_panel()
        if not panel:
            return
        name = self.preset_combo.currentText()
        presets = all_presets()
        if name in presets:
            panel.load_settings(presets[name], apply_now=True)
            self._set_status(f"{panel.output.name}: Applied preset '{name}'")

    def _save_preset(self) -> None:
        panel = self._active_panel()
        if not panel:
            return
        name, ok = QInputDialog.getText(self, "Save Preset", "Preset name:")
        name = name.strip()
        if not ok or not name:
            return
        if name in BUILTIN_PRESETS:
            QMessageBox.warning(self, "Reserved Name", f"'{name}' is a built-in preset name. Choose another name.")
            return
        user_presets = load_user_presets()
        user_presets[name] = panel.current_settings()
        save_user_presets(user_presets)
        self._reload_presets(select=name)
        self._set_status(f"Saved custom preset '{name}'")

    def _delete_preset(self) -> None:
        name = self.preset_combo.currentText()
        if not name or name in BUILTIN_PRESETS:
            return
        user_presets = load_user_presets()
        if name in user_presets:
            del user_presets[name]
            save_user_presets(user_presets)
            self._reload_presets()
            self._set_status(f"Deleted preset '{name}'")

    def _compare(self, original: bool) -> None:
        panel = self._active_panel()
        if panel:
            panel.preview_default(original)

    def _reset_current(self) -> None:
        panel = self._active_panel()
        if panel:
            panel.load_settings(ColorSettings(), apply_now=True)

    def _reset_all(self) -> None:
        for panel in self.panels:
            panel.load_settings(ColorSettings(), apply_now=True)
        self._set_status("All displays reset to default sRGB")


def run_gui() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    if hasattr(app, "setDesktopFileName"):
        app.setDesktopFileName(APP_ID)
    win = MainWindow()
    win.show()
    return app.exec() if hasattr(app, "exec") else app.exec_()
