# Avocontrol – notes for contributors and coding agents

- Reference system: ASUS ROG Zephyrus G16 (GU606AP) with Intel iGPU and RTX 5070 on Fedora, GNOME, Wayland.
- Firmware Eco uses the ASUS dGPU switch only with a confirmed hybrid MUX. Success requires firmware value 1 and the NVIDIA GPU being gone from the PCI bus. Open GPU device files, NVIDIA as primary GPU or a used NVIDIA display output block the switch. The helper sends no signals to processes and performs no broad PCI removal; after a failure it tries to restore the previous state.
- Standard checks PCI detection, NVIDIA driver binding and NVIDIA UVM. The state can be unknown for a moment; the GUI reports success only after reading the hardware state again.
- The udev rule that hides the NVIDIA card from Mutter only applies in hybrid MUX mode (display/MUX safety). The fan safety limit (at least 20% from 85 °C) in the helper must stay. Opening the app does not trigger an automatic GPU switch.
- A model loaded by a local LLM server (for example Ollama) can keep the GPU busy and block Eco even when no request is running; unload it before switching.
- Live hardware tests need a safe moment for GPU switching and the installed, root-owned helper. Never run the helper from a user-writable source checkout.
- User-visible text: German source strings in `_()` / `N_()`, English in `avocontrol/i18n.py`; helper messages in the `EN` table of `helper/avocontrol-helper`. Run `python3 -m unittest discover -s tests` before committing.
- Documentation is English only (README.md); the app itself picks German or English from the system language.
- `install.sh` supports dnf, apt, pacman and zypper and needs libadwaita ≥ 1.5. asusctl/supergfxctl stay optional; the Polkit rule accepts the `wheel`, `sudo` and `admin` groups.
- The boot service (`avocontrol-charge-limit.service`, `avocontrol-helper --restore`) restores the charge limit and the last keyboard lighting from `/etc/avocontrol/` before the login screen.
- OLED care lives in `avocontrol/oled.py` and the GNOME extension in `data/gnome-extension/`. Test the extension in a headless shell (`dbus-run-session` + `gnome-shell --headless --unsafe-mode`) with a temporary HOME, never in the user's session.
- The hotkey listener must keep running: it rescans for lost input devices instead of exiting.
- `VERSION` in `avocontrol/config.py` is the Avocontrol release version (tag `vX.Y.Z`, compared by the Updates button); `GHELPER_BASE` is the G-Helper version whose interface is reproduced.
- Reopening the app must raise the existing window (tested in a headless shell by comparing the window stacking order).
