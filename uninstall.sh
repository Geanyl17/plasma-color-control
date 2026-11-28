#!/usr/bin/env bash
# Resets displays to sRGB and removes Plasma Color Control for the current user.
set -euo pipefail

APP_ID="io.github.geanyl17.plasma-color-control"

if [[ -x "$HOME/.local/bin/plasma-color-control" ]]; then
    "$HOME/.local/bin/plasma-color-control" --reset || true
fi

rm -f "$HOME/.local/bin/plasma-color-control"
rm -rf "$HOME/.local/share/plasma-color-control"
rm -f "$HOME/.local/share/applications/${APP_ID}.desktop"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/${APP_ID}.svg"
rm -f "$HOME/.local/share/color/icc/pcc-"*.icc

if command -v kpackagetool6 >/dev/null 2>&1; then
    kpackagetool6 -t Plasma/Applet -r "${APP_ID}" >/dev/null 2>&1 || true
fi
rm -rf "$HOME/.local/share/plasma/plasmoids/${APP_ID}"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
fi
if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
fi

echo "Uninstalled Plasma Color Control and reset displays to default sRGB."
echo "(Saved presets/config kept at ~/.config/plasma-color-control — remove manually if desired.)"
