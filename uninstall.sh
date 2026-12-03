#!/usr/bin/env bash
# Remove G-Helper Linux (settings in ~/.config/g-helper-linux are kept)
set -euo pipefail
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) GH_DE=1 ;; *) GH_DE=0 ;; esac
sudo systemctl disable g-helper-linux-charge-limit.service 2>/dev/null || true
sudo rm -f /etc/systemd/system/g-helper-linux-charge-limit.service /etc/systemd/system/supergfxd.service.d/g-helper-linux.conf \
    /etc/systemd/system/nvidia-fallback.service.d/g-helper-linux.conf
sudo systemctl daemon-reload
sudo rm -rf /opt/g-helper-linux /usr/libexec/g-helper-linux /etc/g-helper-linux
sudo rm -f /usr/local/bin/g-helper-linux \
    /usr/share/polkit-1/actions/io.github.ghelper-linux.policy \
    /etc/polkit-1/rules.d/49-g-helper-linux.rules \
    /etc/udev/rules.d/90-g-helper-linux.rules \
    /etc/systemd/user-environment-generators/90-g-helper-linux \
    /usr/share/applications/g-helper-linux.desktop \
    /usr/share/icons/hicolor/scalable/apps/g-helper-linux.svg
sudo udevadm control --reload-rules
rm -f "$HOME/.config/autostart/g-helper-linux.desktop" "$HOME/.config/environment.d/90-g-helper-linux.conf" \
    "$HOME/.config/systemd/user-environment-generators/90-g-helper-linux"
systemctl --user daemon-reload || true
if [[ $GH_DE == 1 ]]; then
    echo "G-Helper Linux entfernt. Einstellungen bleiben in ~/.config/g-helper-linux."
else
    echo "G-Helper Linux removed. Settings remain in ~/.config/g-helper-linux."
fi
