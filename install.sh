#!/usr/bin/env bash
# Installs Plasma Color Control (app, CLI, desktop entry, icon, and KDE Plasma 6 panel widget).
set -euo pipefail
cd "$(dirname "$0")"

APP_ID="io.github.geanyl17.plasma-color-control"
INSTALL_DIR="$HOME/.local/share/plasma-color-control"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"

# Install Python package + executable
rm -rf "$INSTALL_DIR/plasma_color_control"
cp -r plasma_color_control "$INSTALL_DIR/plasma_color_control"
install -m 755 plasma-color-control "$INSTALL_DIR/plasma-color-control"
ln -sf "$INSTALL_DIR/plasma-color-control" "$BIN_DIR/plasma-color-control"

# Qt bindings for the window (private copy, only if the system has none)
if ! PYTHONPATH="$INSTALL_DIR" /usr/bin/python3 -c \
    'import sys; from plasma_color_control import qt_env as q; q.has_qt() or q.venv_works() or q.install_venv(); sys.exit(not (q.has_qt() or q.venv_works()))'; then
    echo "Could not install Qt bindings now; the app will retry when you open it." >&2
fi

# Desktop entry & icon
sed "s|@BIN@|$BIN_DIR|" "share/applications/${APP_ID}.desktop.in" > "$APPS_DIR/${APP_ID}.desktop"
install -m 644 "share/icons/hicolor/scalable/apps/${APP_ID}.svg" "$ICON_DIR/${APP_ID}.svg"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
fi
if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
fi

# KDE Plasma 6 panel widget
if command -v kpackagetool6 >/dev/null 2>&1; then
    if kpackagetool6 -t Plasma/Applet -l 2>/dev/null | grep -q "^${APP_ID}$"; then
        kpackagetool6 -t Plasma/Applet -u "plasmoid/${APP_ID}"
    else
        kpackagetool6 -t Plasma/Applet -i "plasmoid/${APP_ID}"
    fi
else
    echo "kpackagetool6 not found: skipping Plasma 6 panel widget" >&2
fi

echo
echo "Installed Plasma Color Control!"
echo "  - Run 'plasma-color-control' or search for 'Plasma Color Control' in the launcher."
echo "  - Add the panel widget: Right-click panel -> Add or Manage Widgets -> Plasma Color Control"
echo "    or run: ./install.sh --panel"

if [[ "${1:-}" == "--panel" ]]; then
    QDBUS=$(command -v qdbus6 || command -v qdbus || true)
    if [[ -n "$QDBUS" ]]; then
        "$QDBUS" org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript \
            "var ps = panels(); var found = false;
             for (var i = 0; i < ps.length; i++) for (var j = 0; j < ps[i].widgets().length; j++)
                 if (ps[i].widgets()[j].type == '${APP_ID}') found = true;
             if (!found && ps.length > 0) ps[0].addWidget('${APP_ID}');"
        echo "  - Panel widget added to your Plasma panel."
    fi
fi
