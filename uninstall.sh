#!/usr/bin/env bash
# Remove Avocontrol (settings in ~/.config/avocontrol are kept)
set -euo pipefail
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) GH_DE=1 ;; *) GH_DE=0 ;; esac
# Laufende Instanz beenden und den ursprünglichen iGPU-Mindesttakt zurückgeben, solange der Helfer
# noch da ist (sonst bliebe der angehobene Wert bis zum nächsten Neustart aktiv).
pkill -u "$USER" -f 'python3 -m avocontrol' 2>/dev/null || true
if [[ -x /usr/libexec/avocontrol/avocontrol-helper && -f /run/avocontrol/igpu_min_freq ]]; then
    echo '{"ops": [{"op": "igpu_min_freq", "action": "restore"}]}' \
        | sudo /usr/libexec/avocontrol/avocontrol-helper >/dev/null 2>&1 || true
fi
sudo rm -rf /run/avocontrol /run/avocontrol-gpu.lock
sudo systemctl disable avocontrol-charge-limit.service 2>/dev/null || true
sudo rm -f /etc/systemd/system/avocontrol-charge-limit.service /etc/systemd/system/supergfxd.service.d/avocontrol.conf \
    /etc/systemd/system/nvidia-fallback.service.d/avocontrol.conf
sudo systemctl daemon-reload
sudo rm -rf /opt/avocontrol /usr/libexec/avocontrol /etc/avocontrol
sudo rm -f /usr/local/bin/avocontrol \
    /usr/share/polkit-1/actions/io.github.breitmann177.avocontrol.policy \
    /etc/polkit-1/rules.d/49-avocontrol.rules \
    /etc/udev/rules.d/90-avocontrol.rules \
    /etc/systemd/user-environment-generators/90-avocontrol \
    /usr/share/applications/io.github.breitmann177.Avocontrol.desktop \
    /usr/share/icons/hicolor/scalable/apps/io.github.breitmann177.Avocontrol.svg
sudo udevadm control --reload-rules
for EXT in avocontrol-pixelshift@breitmann177.github.io avocontrol-panelshift@breitmann177.github.io; do
    gnome-extensions disable "$EXT" 2>/dev/null || true
    sudo rm -rf "/usr/share/gnome-shell/extensions/$EXT"
done
rm -f "$HOME/.config/autostart/avocontrol.desktop" "$HOME/.config/environment.d/90-avocontrol.conf" \
    "$HOME/.config/systemd/user-environment-generators/90-avocontrol"
systemctl --user daemon-reload || true
if [[ $GH_DE == 1 ]]; then
    echo "Avocontrol entfernt. Einstellungen bleiben in ~/.config/avocontrol."
else
    echo "Avocontrol removed. Settings remain in ~/.config/avocontrol."
fi
