"""Finds Qt bindings for the GUI, installing a private copy when the system has none.

Distro images can drop python3-pyside6 or move to a new Python at any update, so the
GUI must not depend on the system copy. The CLI and panel widget never need Qt.
"""

from __future__ import annotations

import fcntl
import importlib
import os
import shutil
import subprocess
import sys

DATA_DIR = os.path.join(
    os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
    "plasma-color-control",
)
VENV_DIR = os.path.join(DATA_DIR, "venv")
VENV_PYTHON = os.path.join(VENV_DIR, "bin", "python3")
REQUIREMENT = "PySide6-Essentials>=6.6"
_REEXEC_FLAG = "PCC_QT_REEXEC"
_PROBE = "import PySide6.QtWidgets"


def has_qt() -> bool:
    """True if this interpreter can load the bindings gui.py uses."""
    for name in ("PySide6.QtWidgets", "PyQt6.QtWidgets"):
        try:
            importlib.import_module(name)
            return True
        except ImportError:
            continue
    return False


def venv_works() -> bool:
    """False if the venv is missing, or was left behind by an older system Python."""
    try:
        return subprocess.run(
            [VENV_PYTHON, "-c", _PROBE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode == 0
    except OSError:
        return False


def notify(message: str) -> None:
    """Report on stderr and as a desktop notification (launcher starts have no terminal)."""
    print(message, file=sys.stderr)
    if shutil.which("notify-send"):
        subprocess.run(
            ["notify-send", "-a", "Plasma Color Control",
             "-i", "io.github.geanyl17.plasma-color-control",
             "Plasma Color Control", message],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def install_venv() -> None:
    """Create the private venv, unless another launch already did while we waited."""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, "venv.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if venv_works():
            return
        notify("Installing the Qt libraries the window needs. This happens once and may take a minute.")
        subprocess.run([sys.executable, "-m", "venv", "--clear", VENV_DIR], check=True)
        subprocess.run(
            [VENV_PYTHON, "-m", "pip", "install", "--disable-pip-version-check",
             "--no-cache-dir", "--only-binary", ":all:", REQUIREMENT],
            check=True,
        )


def ensure_qt(entry_script: str) -> bool:
    """Return True if Qt is usable here; otherwise re-exec entry_script in the private venv.

    Returns False (after telling the user) only when Qt could not be set up.
    """
    if has_qt():
        return True
    if not os.environ.get(_REEXEC_FLAG):
        try:
            if not venv_works():
                install_venv()
        except (OSError, subprocess.CalledProcessError) as exc:
            print(exc, file=sys.stderr)
        if venv_works():
            env = dict(os.environ, **{_REEXEC_FLAG: "1"})
            os.execve(VENV_PYTHON, [VENV_PYTHON, entry_script, *sys.argv[1:]], env)
    notify("Could not set up the Qt libraries. Check your internet connection and try again, "
           "or install python3-pyside6. The panel widget and command line still work.")
    return False
