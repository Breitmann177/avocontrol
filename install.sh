#!/usr/bin/env bash
# Avocontrol – installer for Fedora, Ubuntu, Linux Mint, Debian, Arch and openSUSE
# Run as a normal user:  ./install.sh   (asks for sudo once)
set -euo pipefail

# Messages follow the system language: German for de*, English otherwise.
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) GH_DE=1 ;; *) GH_DE=0 ;; esac
t() { if [[ $GH_DE == 1 ]]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX=/opt/avocontrol
LIBEXEC=/usr/libexec/avocontrol

green() { printf '\e[1;32m==>\e[0m %s\n' "$*"; }
warn()  { printf '\e[1;33m!! \e[0m %s\n' "$*"; }

if [[ $EUID -eq 0 ]]; then
    t "Bitte als normaler Nutzer starten (nicht mit sudo) – das Skript fragt selbst nach sudo." \
      "Please run as a normal user (not with sudo) – the script asks for sudo itself."; echo
    exit 1
fi
. /etc/os-release 2>/dev/null || true
DISTRO="${PRETTY_NAME:-Linux}"
if command -v dnf >/dev/null; then PM=dnf
elif command -v apt-get >/dev/null; then PM=apt
elif command -v pacman >/dev/null; then PM=pacman
elif command -v zypper >/dev/null; then PM=zypper
else
    warn "$(t "Keine unterstützte Paketverwaltung gefunden (dnf, apt, pacman, zypper)." \
              "No supported package manager found (dnf, apt, pacman, zypper).")"
    exit 1
fi
VENDOR="$(cat /sys/class/dmi/id/sys_vendor 2>/dev/null || true)"
if [[ "$VENDOR" != *ASUS* ]]; then
    warn "$(t "Kein ASUS-Gerät erkannt (Hersteller: ${VENDOR:-unbekannt})." \
              "No ASUS device detected (vendor: ${VENDOR:-unknown}).")"
    read -r -p "$(t "Trotzdem installieren? [j/N] " "Install anyway? [y/N] ")" ans
    [[ "$ans" =~ ^[jJyY]$ ]] || exit 1
fi
# Admin-Gruppe: wheel (Fedora, Arch, openSUSE) oder sudo/admin (Ubuntu, Mint, Debian)
if ! id -nG "$USER" | grep -qwE 'wheel|sudo|admin'; then
    warn "$(t "Nutzer $USER ist in keiner Admin-Gruppe (wheel/sudo) – Hardware-Änderungen fragen dann nach dem Passwort." \
              "User $USER is in no admin group (wheel/sudo) – hardware changes will ask for the password.")"
fi

green "$(t "Abhängigkeiten installieren ($DISTRO, $PM)" "Installing dependencies ($DISTRO, $PM)")"
GNOME=0; [[ "${XDG_CURRENT_DESKTOP:-}" == *GNOME* ]] && GNOME=1
case $PM in
    dnf)
        PKGS=(python3 python3-gobject python3-cairo gtk4 libadwaita python3-evdev colord polkit wireplumber playerctl)
        [[ $GNOME == 1 ]] && PKGS+=(gnome-shell-extension-appindicator)
        sudo dnf install -y "${PKGS[@]}" ;;
    apt)
        PKGS=(python3 python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-graphene-1.0 python3-evdev colord
              wireplumber playerctl)
        sudo apt-get update
        # Ab Ubuntu 24.04 / Debian 12 ist pkexec ein eigenes Paket, davor heißt es policykit-1
        if apt-cache show pkexec >/dev/null 2>&1; then PKGS+=(polkitd pkexec); else PKGS+=(policykit-1); fi
        [[ $GNOME == 1 ]] && ! dpkg -s ubuntu-desktop >/dev/null 2>&1 && PKGS+=(gnome-shell-extension-appindicator)
        sudo apt-get install -y "${PKGS[@]}" ;;
    pacman)
        PKGS=(python python-gobject python-cairo gtk4 libadwaita python-evdev colord polkit wireplumber playerctl)
        [[ $GNOME == 1 ]] && PKGS+=(gnome-shell-extension-appindicator)
        sudo pacman -S --needed --noconfirm "${PKGS[@]}" ;;
    zypper)
        PKGS=(python3 python3-gobject python3-gobject-cairo python3-gobject-Gdk typelib-1_0-Gtk-4_0 typelib-1_0-Adw-1
              typelib-1_0-Graphene-1_0 python3-evdev colord polkit wireplumber playerctl)
        [[ $GNOME == 1 ]] && PKGS+=(gnome-shell-extension-appindicator)
        sudo zypper --non-interactive install "${PKGS[@]}" ;;
esac

# Die Oberfläche braucht libadwaita 1.5 oder neuer (Fedora 40+, Ubuntu 24.04+, Mint 22+, Debian 13+)
if ! /usr/bin/python3 -I -c 'import gi, sys; gi.require_version("Adw", "1"); from gi.repository import Adw; sys.exit(0 if (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 5) else 1)' 2>/dev/null; then
    warn "$(t "libadwaita 1.5 oder neuer fehlt. Bitte eine neuere Version der Distribution verwenden (z. B. Ubuntu 24.04, Linux Mint 22, Debian 13, Fedora 40)." \
              "libadwaita 1.5 or newer is missing. Please use a newer release of your distribution (for example Ubuntu 24.04, Linux Mint 22, Debian 13, Fedora 40).")"
    exit 1
fi

# asusctl/supergfxctl sind optional: Avocontrol schreibt direkt über die Kernel-Schnittstellen.
if ! command -v asusctl >/dev/null || ! command -v supergfxctl >/dev/null; then
    if [[ $PM == dnf ]]; then
        green "$(t "asusctl/supergfxctl fehlen – asus-linux COPR aktivieren" "asusctl/supergfxctl missing – enabling the asus-linux COPR")"
        sudo dnf copr enable -y lukenukem/asus-linux
        sudo dnf install -y asusctl supergfxctl
    else
        warn "$(t "asusctl/supergfxctl nicht installiert (optional). Anleitung für $DISTRO: https://asus-linux.org" \
                  "asusctl/supergfxctl not installed (optional). Instructions for $DISTRO: https://asus-linux.org")"
    fi
fi

# Umstieg vom früheren Namen „G-Helper Linux“: alte Installation entfernen, Ladelimit und Autostart
# übernehmen. Die Einstellungen in ~/.config/g-helper-linux übernimmt das Programm beim ersten Start.
OLD_AUTOSTART="$HOME/.config/autostart/g-helper-linux.desktop"
if [[ -e /usr/libexec/g-helper-linux || -e /opt/g-helper-linux || -e "$OLD_AUTOSTART" ]]; then
    green "$(t "Frühere Installation „G-Helper Linux“ wird ersetzt" "Replacing the former “G-Helper Linux” installation")"
    pkill -u "$USER" -f 'python3 -m ghelper' 2>/dev/null || true
    if [[ -f /etc/g-helper-linux/charge_limit && ! -f /etc/avocontrol/charge_limit ]]; then
        sudo install -D -m 0644 /etc/g-helper-linux/charge_limit /etc/avocontrol/charge_limit
    fi
    sudo systemctl disable g-helper-linux-charge-limit.service 2>/dev/null || true
    sudo rm -rf /opt/g-helper-linux /usr/libexec/g-helper-linux /etc/g-helper-linux
    sudo rm -f /etc/systemd/system/g-helper-linux-charge-limit.service \
        /etc/systemd/system/supergfxd.service.d/g-helper-linux.conf \
        /etc/systemd/system/nvidia-fallback.service.d/g-helper-linux.conf \
        /usr/local/bin/g-helper-linux \
        /usr/share/polkit-1/actions/io.github.ghelper-linux.policy \
        /etc/polkit-1/rules.d/49-g-helper-linux.rules \
        /etc/udev/rules.d/90-g-helper-linux.rules \
        /etc/systemd/user-environment-generators/90-g-helper-linux \
        /usr/share/applications/g-helper-linux.desktop \
        /usr/share/icons/hicolor/scalable/apps/g-helper-linux.svg
    if [[ -f "$OLD_AUTOSTART" ]]; then
        rm -f "$OLD_AUTOSTART"
        install -D -m 0644 /dev/stdin "$HOME/.config/autostart/avocontrol.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Avocontrol
Exec=avocontrol --hidden
Icon=io.github.breitmann177.Avocontrol
X-GNOME-Autostart-enabled=true
NoDisplay=false
Terminal=false
EOF
    fi
fi

green "$(t "Programmdateien nach $PREFIX kopieren" "Copying program files to $PREFIX")"
sudo rm -rf "$PREFIX"
sudo install -d -m 0755 "$PREFIX"
sudo cp -r "$SRC/avocontrol" "$PREFIX/"
sudo find "$PREFIX" -name '__pycache__' -prune -exec rm -rf {} +
sudo chown -R root:root "$PREFIX"
sudo chmod -R u=rwX,go=rX "$PREFIX"

green "$(t "Root-Helfer nach $LIBEXEC installieren" "Installing the root helper to $LIBEXEC")"
sudo install -d -m 0755 "$LIBEXEC"
sudo install -m 0755 -o root -g root "$SRC/helper/avocontrol-helper" "$LIBEXEC/avocontrol-helper"
sudo install -m 0755 -o root -g root "$SRC/helper/avocontrol-supergfx-sync" "$LIBEXEC/avocontrol-supergfx-sync"
# supergfxd vor jedem Start an den echten GPU-Zustand angleichen
sudo install -D -m 0644 "$SRC/data/supergfxd-avocontrol.conf" /etc/systemd/system/supergfxd.service.d/avocontrol.conf
# nvidia-fallback (akmod-nvidia) im Hybrid-Betrieb nicht nouveau laden lassen (blockiert Standard)
sudo install -D -m 0644 "$SRC/data/nvidia-fallback-avocontrol.conf" /etc/systemd/system/nvidia-fallback.service.d/avocontrol.conf
sudo systemctl daemon-reload

green "$(t "Starter /usr/local/bin/avocontrol" "Launcher /usr/local/bin/avocontrol")"
sudo tee /usr/local/bin/avocontrol >/dev/null <<EOF
#!/bin/sh
export PYTHONPATH="$PREFIX\${PYTHONPATH:+:\$PYTHONPATH}"
# G-Helper selbst nur über Intel/Mesa zeichnen lassen – sonst hält die App die
# NVIDIA-Karte offen und der Eco-Modus kann sie nicht abschalten.
[ -f /usr/share/glvnd/egl_vendor.d/50_mesa.json ] && export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
[ -f /usr/share/vulkan/icd.d/intel_icd.x86_64.json ] && export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/intel_icd.x86_64.json
export __GLX_VENDOR_LIBRARY_NAME=mesa
# Aus einem neutralen Ordner starten: "python3 -m" lädt Module zuerst aus dem aktuellen Ordner –
# aus dem Quellcode-Ordner gestartet liefe sonst der Quellcode statt der installierten Fassung.
cd /
exec /usr/bin/python3 -m avocontrol "\$@"
EOF
sudo chmod 0755 /usr/local/bin/avocontrol

green "$(t "Polkit-Aktion und -Regel (kein Passwort für Admin-Gruppe)" "Polkit action and rule (no password for the admin group)")"
sudo install -m 0644 "$SRC/data/io.github.breitmann177.avocontrol.policy" /usr/share/polkit-1/actions/
sudo install -m 0644 "$SRC/data/49-avocontrol.rules" /etc/polkit-1/rules.d/

green "$(t "udev-Regel für ROG-/M4-Taste" "udev rule for the ROG/M4 key")"
sudo install -m 0644 "$SRC/data/90-avocontrol.rules" /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=input || true
for c in /sys/class/drm/card[0-9]*; do              # nur die NVIDIA-Karte neu taggen
    [[ "$(cat "$c/device/vendor" 2>/dev/null)" == 0x10de && "$c" != *-* ]] && sudo udevadm trigger --action=change "$c" || true
done

green "$(t "systemd-Dienst für das Ladelimit" "systemd service for the charge limit")"
sudo install -m 0644 "$SRC/data/avocontrol-charge-limit.service" /etc/systemd/system/
sudo install -d -m 0755 /etc/avocontrol
if [[ ! -f /etc/avocontrol/charge_limit ]]; then
    for b in /sys/class/power_supply/BAT*/charge_control_end_threshold; do
        [[ -r $b ]] && sudo sh -c "cat '$b' > /etc/avocontrol/charge_limit" && break
    done
fi
sudo systemctl daemon-reload
sudo systemctl enable avocontrol-charge-limit.service

green "$(t "asusd / supergfxd aktivieren" "Enabling asusd / supergfxd")"
sudo systemctl enable --now asusd.service || warn "$(t "asusd konnte nicht gestartet werden" "asusd could not be started")"
sudo systemctl enable --now supergfxd.service || warn "$(t "supergfxd konnte nicht gestartet werden" "supergfxd could not be started")"
# Eco bei geladenem NVIDIA-Treiber: supergfxd schaltet beim Abmelden um.
# logout_timeout_s=0 → unbegrenzt warten (Standard 180 s verwirft den Wechsel sonst).
if [[ -f /etc/supergfxd.conf ]] && ! grep -q '"logout_timeout_s": 0' /etc/supergfxd.conf; then
    # Write to a temporary file and rename, so an interrupted run never leaves a truncated config.
    sudo python3 -I -c 'import json,os; p="/etc/supergfxd.conf"; c=json.load(open(p)); c["logout_timeout_s"]=0; c["no_logind"]=False; f=open(p+".tmp","w"); json.dump(c,f,indent=2); f.close(); os.replace(p+".tmp",p)'
    sudo systemctl restart supergfxd.service
fi
# hotplug_type=Asus + Modus passend zur Hardware (sonst schaltet supergfxd die dGPU nach Eco
# bei jedem Neustart wieder ein). Das Sync-Skript läuft als ExecStartPre des Neustarts.
if [[ -f /etc/supergfxd.conf ]] && ! grep -q '"hotplug_type": "Asus"' /etc/supergfxd.conf; then
    sudo systemctl daemon-reload
    sudo systemctl restart supergfxd.service
fi

green "$(t "Programme zeichnen über die Intel-Grafik (NVIDIA bleibt frei für Eco)" "Applications render on Intel graphics (NVIDIA stays free for Eco)")"
# Programme öffnen beim Start sonst über EGL/Vulkan auch die NVIDIA-Karte (Browser,
# Terminal, …) und blockieren damit Eco. Der Generator setzt das beim Anmelden nur im
# Hybrid-Betrieb; „Mit dedizierter Grafikkarte starten“ nutzt weiterhin NVIDIA.
rm -f "$HOME/.config/environment.d/90-avocontrol.conf" \
    "$HOME/.config/systemd/user-environment-generators/90-avocontrol"
sudo install -D -m 0755 "$SRC/data/90-avocontrol-env" \
    /etc/systemd/user-environment-generators/90-avocontrol
systemctl --user daemon-reload || warn "$(t "Grafikumgebung wird bei der nächsten Anmeldung geladen." "The graphics environment is loaded at the next login.")"

green "$(t "Desktop-Eintrag und Icon" "Desktop entry and icon")"
sudo install -m 0644 "$SRC/data/io.github.breitmann177.Avocontrol.desktop" /usr/share/applications/
sudo install -D -m 0644 "$SRC/data/io.github.breitmann177.Avocontrol.svg" /usr/share/icons/hicolor/scalable/apps/io.github.breitmann177.Avocontrol.svg
sudo gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true

# Frühere Pixel-Shift-Erweiterung entfernen (verursachte helle Linien am Bildschirmrand)
OLD_EXT=avocontrol-pixelshift@breitmann177.github.io
if command -v gnome-extensions >/dev/null; then
    gnome-extensions disable "$OLD_EXT" 2>/dev/null || true
fi
if [[ -d "/usr/share/gnome-shell/extensions/$OLD_EXT" ]]; then
    sudo rm -rf "/usr/share/gnome-shell/extensions/$OLD_EXT"
fi

# Pixel Shift der oberen Leiste (verschiebt nur Leisteninhalte, eingeschaltet wird er in der App)
if command -v gnome-shell >/dev/null; then
    green "$(t "GNOME-Erweiterung für Pixel Shift (obere Leiste)" "GNOME extension for Pixel Shift (top bar)")"
    EXT=avocontrol-panelshift@breitmann177.github.io
    sudo rm -rf "/usr/share/gnome-shell/extensions/$EXT"
    sudo install -d -m 0755 "/usr/share/gnome-shell/extensions/$EXT"
    sudo install -m 0644 "$SRC/data/gnome-extension/$EXT/"{metadata.json,extension.js} "/usr/share/gnome-shell/extensions/$EXT/"
fi

if [[ "${XDG_CURRENT_DESKTOP:-}" == *GNOME* ]] && command -v gnome-extensions >/dev/null; then
    green "$(t "GNOME AppIndicator-Erweiterung für das Tray-Icon aktivieren" "Enabling the GNOME AppIndicator extension for the tray icon")"
    gnome-extensions enable appindicatorsupport@rgcjonas.gmail.com 2>/dev/null \
        || warn "$(t "Erweiterung erst nach Ab-/Anmelden verfügbar – danach erneut:" "Extension available only after logging out and in – then run again:") gnome-extensions enable appindicatorsupport@rgcjonas.gmail.com"
fi

if systemctl is-active -q tuned-ppd || systemctl is-active -q power-profiles-daemon; then
    warn "$(t "tuned-ppd / power-profiles-daemon ist aktiv und kann Leistungsmodus/EPP überschreiben." "tuned-ppd / power-profiles-daemon is active and can override the performance mode/EPP.")"
    warn "$(t "Avocontrol übernimmt Profilwechsel von außen; bei Konflikten den Dienst stoppen." "Avocontrol follows external profile changes; stop that service if it conflicts.")"
fi

# Dock-Favorit vom früheren Namen auf Avocontrol umstellen
if command -v gsettings >/dev/null && gsettings get org.gnome.shell favorite-apps 2>/dev/null | grep -q "g-helper-linux.desktop"; then
    fav=$(gsettings get org.gnome.shell favorite-apps | sed "s/'g-helper-linux.desktop'/'io.github.breitmann177.Avocontrol.desktop'/")
    gsettings set org.gnome.shell favorite-apps "$fav" || true
fi

# Eine bereits laufende Avocontrol-Instanz neu starten, damit die neue Version aktiv wird
if pgrep -u "$USER" -f 'python3 -m avocontrol' >/dev/null && [[ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]]; then
    green "$(t "Avocontrol wird neu gestartet" "Restarting Avocontrol")"
    pkill -u "$USER" -f 'python3 -m avocontrol' || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -u "$USER" -f 'python3 -m avocontrol' >/dev/null || break; sleep 0.3; done
    setsid -f /usr/local/bin/avocontrol --hidden >/dev/null 2>&1 < /dev/null || true
fi

green "$(t "Fertig. Start mit:  avocontrol   (oder über das App-Menü 'Avocontrol')" "Done. Start with:  avocontrol   (or from the app menu 'Avocontrol')")"
warn "$(t "Einmal ab- und wieder anmelden, damit Tray-Icon und ROG-Taste funktionieren." "Log out and back in once so the tray icon and ROG key work.")"
