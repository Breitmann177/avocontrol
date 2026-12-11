<p align="center"><img src="data/io.github.breitmann177.Avocontrol.svg" width="120" alt="Avocontrol logo"></p>

<h1 align="center">Avocontrol</h1>

<p align="center"><b>Fans, performance, GPU, screen and keyboard lighting of your ASUS laptop – in one small app.</b><br>
The look and features of <a href="https://github.com/seerge/g-helper">G-Helper</a>, for <b>Linux</b> and <b>Windows</b>.</p>

<p align="center">
  <a href="https://github.com/Breitmann177/avocontrol/releases/latest/download/Avocontrol-Setup.exe"><img src="https://img.shields.io/badge/Download_for-Windows-2b7de9?style=for-the-badge&logo=windows&logoColor=white" alt="Download Avocontrol for Windows"></a>
  &nbsp;
  <a href="https://github.com/Breitmann177/avocontrol/releases/latest/download/Avocontrol.tar.gz"><img src="https://img.shields.io/badge/Download_for-Linux-3f7d2c?style=for-the-badge&logo=linux&logoColor=white" alt="Download Avocontrol for Linux"></a>
</p>

<p align="center">
  <a href="https://github.com/Breitmann177/avocontrol/releases/latest"><img src="https://img.shields.io/github/v/release/Breitmann177/avocontrol?label=version" alt="Latest release"></a>
  <a href="https://github.com/Breitmann177/avocontrol/releases"><img src="https://img.shields.io/github/downloads/Breitmann177/avocontrol/total" alt="Downloads"></a>
  <a href="https://github.com/Breitmann177/avocontrol/actions/workflows/tests.yml"><img src="https://github.com/Breitmann177/avocontrol/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Breitmann177/avocontrol" alt="License: GPL-3.0"></a>
</p>

<p align="center">
  <img src="docs/screenshots/main.png" height="440" alt="Avocontrol main window">
  &nbsp;
  <img src="docs/screenshots/fans.png" height="440" alt="Fans and power: fan curves and power limits">
</p>

<table align="center">
  <tr>
    <td align="center">⚡ <b>Performance</b><br>Silent · Balanced · Turbo<br>power limits &amp; fan curves</td>
    <td align="center">🎮 <b>GPU modes</b><br>Eco · Standard<br>Ultimate · Optimized</td>
    <td align="center">🖥️ <b>Screen</b><br>60/240 Hz, dimming,<br>colour modes, OLED care</td>
    <td align="center">⌨️ <b>Lighting</b><br>Aura keyboard,<br>Slash, FN-Lock</td>
    <td align="center">🔋 <b>Battery</b><br>charge limit,<br>auto mode on AC/battery</td>
  </tr>
</table>

## Get started

| Your system | Download | How |
| --- | --- | --- |
| **Windows** 10/11 | [**Avocontrol-Setup.exe**](https://github.com/Breitmann177/avocontrol/releases/latest/download/Avocontrol-Setup.exe) (or the [ZIP](https://github.com/Breitmann177/avocontrol/releases/latest/download/Avocontrol-Windows.zip)) | Open it, click **Install** – done. Avocontrol starts by itself and lives in the tray (bottom right). |
| **Linux** – Fedora, Ubuntu, Mint, Debian, Arch, openSUSE | [**Avocontrol.tar.gz**](https://github.com/Breitmann177/avocontrol/releases/latest/download/Avocontrol.tar.gz) | Extract, run `./install.sh` – see [Installation](#installation). |

No account, no telemetry, no administrator rights needed on Windows. Settings stay when you update.

<details>
<summary><b>More screenshots</b></summary>
<p align="center">
  <img src="docs/screenshots/extra.png" height="480" alt="Extra settings: key bindings, lighting, OLED care">
  &nbsp;
  <img src="docs/screenshots/updates.png" width="560" alt="Updates: Avocontrol, ASUS BIOS and drivers">
  <br><br>
  <img src="docs/screenshots/setup.png" width="420" alt="Windows installer">
</p>
</details>

## About

An unofficial reimplementation of [G-Helper](https://github.com/seerge/g-helper) 0.291.0 for ASUS laptops. The Linux edition (Fedora, Ubuntu, Linux Mint, Debian, Arch, openSUSE; GNOME, KDE or Cinnamon) is written in Python 3 with PyGObject, GTK4 and Libadwaita; the [Windows edition](#windows-edition) has the same interface. It was developed on an ASUS ROG Zephyrus G16 GU606AP; at runtime it detects the hardware of the laptop it runs on and only shows the controls that model supports. The Linux and Windows downloads are separate.

> **Note:** This project is not affiliated with ASUS or seerge/G-Helper. It writes power, fan and battery settings directly to the hardware. Use it at your own risk; see the warranty disclaimer of the GPL-3.0.

## Features

- Performance modes Silent, Balanced and Turbo, plus custom modes, each with platform profile, EPP, CPU boost, power limits, CPU temperature limit and fan curves
- GPU modes Eco, Standard, Ultimate (MUX, only where available and enabled) and Optimized (Eco on battery, Standard on AC)
- Display refresh rate (Auto / lowest / highest rate of the panel), flicker-free software dimming, color temperature and an sRGB gamut profile
- Smooth 240 Hz: in Eco and Standard mode (the Intel graphics drives the panel) at a refresh rate of 200 Hz or more, the Intel graphics keeps a minimum frequency of 1000 MHz (switch "Smooth 240 Hz" in Fans + Power, on by default). Without it the GPU clocks down to ~500 MHz and drops frames; on the GU606AP this cost 26–29 % of the frames at 500 MHz and 0.1–0.2 % at 1000 MHz, with no measurable extra idle power. The switch reacts only to events (start, GPU mode change, refresh-rate change, resume, switch). At 60 Hz, in Ultimate or when switched off, the original minimum frequency is restored.
- Keyboard lighting (mode, color, brightness, power states), restored at boot before the login screen; Slash Lighting and FN-Lock where the hardware supports them
- OLED care: an optional Pixel Shift for the top bar only (a GNOME Shell extension moves the top bar's icons and clock by at most 2 physical pixels every 3 minutes, inside the bar; windows and the rest of the screen are not moved), an OLED protection preset (screen off after 3 minutes, dark style, auto-hiding dock, no clock seconds; your previous values are restored when you turn it off) and a 2-minute screen saver (very dark, slow, colourless pattern, at most 12 % brightness, stops on any input, does not block normal screen blanking) after which the panel is turned off. The app shows which protection is actually active
- Battery charge limit with restoration after boot and resume, and a one-time charge to 100%
- Configurable keys (ROG/M4, Fn+F5, Copilot, …), tray icon and autostart; opening Avocontrol again brings the existing window to the front
- Updates like G-Helper: every 12 hours Avocontrol looks for a new release and asks whether to install it (you can skip a version or turn the check off). The Updates button also checks the **ASUS BIOS** for your model on ASUS's support site, kernel/asusctl/supergfxctl packages and fwupd firmware. New BIOS files are downloaded for ASUS EZ Flash, which installs them without Windows
- User interface in German and English with automatic language detection

## Hardware support

ASUS laptops supported by the kernel's `asus-wmi` and `asus-armoury` interfaces are the intended targets: ROG Zephyrus, Strix, Flow and TUF, with a reduced feature set on some Zenbook and Vivobook systems.

| Hardware | Behavior |
| --- | --- |
| Intel or AMD Ryzen | `coretemp` or `k10temp` temperatures; Intel RAPL where available |
| NVIDIA, AMD or no dGPU | GPU controls require a second GPU; Ultimate requires a MUX |
| One to three fans | Shows the fan-curve interfaces the model provides |
| Different refresh rates | Uses the panel's available rates |
| RGB or single-color keyboard | Color controls require RGB support |
| Slash lighting | Available when the device is detected |
| Power limits | Values are clamped to firmware-reported ranges |

The GU606AP has preset profiles, including Silent at 80 W with a custom fan curve. Other models start with the firmware defaults.

When reporting compatibility, include the model and the `[hw] …` line printed by `avocontrol --no-apply`. Reports can be filed in the [issue tracker](https://github.com/Breitmann177/avocontrol/issues).

## Requirements

- An ASUS laptop with a current Linux distribution that ships **libadwaita 1.5 or newer**:

  | Distribution | Supported releases | Package manager |
  | --- | --- | --- |
  | Fedora | 40 and newer | dnf |
  | Ubuntu (and Kubuntu, Zorin OS, Pop!_OS) | 24.04 and newer | apt |
  | Linux Mint | 22 and newer | apt |
  | Debian | 13 (trixie) and newer | apt |
  | Arch Linux, EndeavourOS, Manjaro | current | pacman |
  | openSUSE Tumbleweed | current | zypper |

- `sudo` rights for the installation
- `install.sh` installs Python 3, PyGObject (with its cairo binding), GTK 4, libadwaita, python-evdev, colord, polkit/pkexec, WirePlumber and playerctl with your package manager (plus the AppIndicator extension on GNOME, except on Ubuntu where it is built in).
- `asusctl`/`supergfxctl` are optional. On Fedora the installer adds them from the `lukenukem/asus-linux` COPR; on other distributions see [asus-linux.org](https://asus-linux.org). Avocontrol talks to the kernel interfaces directly, so all controls work without them.

## Installation

Download **Avocontrol.tar.gz** with the Linux button above, extract it and run the installer as a normal user; it asks for `sudo` itself and picks the right package manager for your distribution.

```bash
tar xzf Avocontrol.tar.gz
cd avocontrol
./install.sh
```

Or clone the repository:

```bash
git clone https://github.com/Breitmann177/avocontrol.git
cd avocontrol
./install.sh
```

Log out and back in once so the tray icon and the ROG key work. To update, run `git pull` and `./install.sh` again.

The installer copies the application to `/opt/avocontrol`, the privileged helper to `/usr/libexec/avocontrol`, and installs a Polkit action and rule, udev rules, a boot service that restores the charge limit and keyboard lighting, a supergfxd drop-in, a session environment generator and a desktop entry. The Polkit rule lets **active local** members of the admin group (`wheel`, or `sudo` on Ubuntu, Mint and Debian) run the helper without a password; other users are asked for administrator authentication.

## Usage

Start Avocontrol from the application menu or with `avocontrol`.

| Option | Behavior |
| --- | --- |
| `--hidden` | Start in the tray |
| `--fans` | Open the "Fans and Power" window |
| `--extra` | Open the Extra settings window |
| `--no-apply` | Test mode: show the interface without writing anything to the hardware |

For a preview from a source checkout, run `python3 -m avocontrol --no-apply`.

## Language

The interface is available in German and English. In **Extra settings → Other → Language** you can choose:

- **Automatic (system language)** – the default. German is used for `de`, `de_DE`, `de_AT`, `de_CH` and other German locales; English for `en`, `en_US`, `en_GB` and so on. Unknown, unsupported or missing locales (including `C`/`POSIX`) fall back to English. The effective locale is taken from `LC_ALL`, `LC_MESSAGES` or `LANG`, and a `LANGUAGE` list is respected.
- **Deutsch** or **English** – an explicit choice that overrides the system language.

The choice is stored in `~/.config/avocontrol/config.json` (`"language": "auto" | "de" | "en"`) and survives restarts. Because the windows are built once, Avocontrol offers to restart itself after a change. Technical identifiers such as GPU mode values, hardware attributes and Windows power-mode names are not translated; the installer messages follow the system language. No network access or translation service is used.

## Configuration

Settings are stored per user in `~/.config/avocontrol/config.json` and are kept when the application is updated or removed. Older configuration files without a language entry keep all their settings and start in automatic mode. The privileged helper stores the charge limit and the last keyboard lighting in `/etc/avocontrol/` (`charge_limit`, `keyboard.json`) and, while the iGPU minimum frequency is raised, the original value in `/run/avocontrol/igpu_min_freq` (cleared at every reboot).

## Hardware interfaces

| Feature | Interface |
| --- | --- |
| Silent, Balanced, Turbo | ASUS platform profile and SoC power profile |
| Power mode | Per-core EPP |
| CPU boost | `intel_pstate/no_turbo` or `cpufreq/boost` |
| iGPU minimum frequency | xe: `tile*/gt*/freq0/min_freq` of the render GT; i915: `gt_min_freq_mhz` (card with the connected eDP); original value kept in `/run/avocontrol/igpu_min_freq` |
| PL1 and PL2 | ASUS PPT attributes and Intel RAPL limits |
| GPU-to-CPU Dynamic Boost | `nv_dynamic_boost`, only while the dGPU is confirmed running |
| CPU temperature limit | TCC offset |
| Fan curves | `asus_custom_fan_curve` hwmon points and enable flags |
| Firmware Eco and Standard | Privileged helper, ASUS dGPU switch, PCI and driver checks |
| Ultimate | MUX control through supergfxctl |
| Optimized | UPower battery state selects the configured GPU target |
| Refresh rate | GNOME Mutter DisplayConfig or KDE kscreen-doctor |
| Dimming and color temperature | Mutter gamma ramps |
| sRGB gamut | Generated ICC profile through colord |
| Keyboard lighting | ASUS USB HID and keyboard-backlight interfaces |
| Slash lighting | USB HID device `0B05:19B6` |
| Charge limit | asusctl, battery sysfs and a systemd restore service |
| Battery power | Voltage multiplied by current |

## Safety and privacy

- The GUI never runs as root. All hardware writes go through `/usr/libexec/avocontrol/avocontrol-helper`, which accepts only a fixed list of operations, determines all sysfs paths itself and checks every value against fixed and firmware-reported ranges. Malformed requests are rejected without a traceback.
- The MUX (`gpu_mux_mode`) cannot be written directly; it is only switched through supergfxctl.
- Fan curves are validated: temperatures must increase, PWM values must not decrease, and at 85 °C or above the fan must run at least at 20%.
- Firmware Eco refuses to switch while programs hold the NVIDIA GPU, while NVIDIA is the primary GPU or while an NVIDIA display output is in use. The helper does not kill processes; Avocontrol asks you to close them or to schedule Eco for the next restart.
- The helper can start or stop only `asusd`, `supergfxd`, `tuned`, `tuned-ppd` and `power-profiles-daemon`.
- Custom key commands are executed without a shell (split with `shlex`), as the user, not as root.
- Avocontrol sends no personal data. Every 12 hours it asks GitHub for the latest Avocontrol release (anonymously, or through your logged-in `gh` CLI for a private repository); this can be turned off in Extra settings. The Updates button additionally asks ASUS's support site (`rog.asus.com`) for the BIOS list of your laptop model, exactly as G-Helper does, and runs `asusctl info`, `supergfxctl -v`, your package manager's update check and `fwupdmgr get-updates` locally.

## Windows edition

The Windows edition (`windows/`) is a 1:1 port of the Linux interface – same windows, layout, colours, texts (German/English) and features – for Windows 10/11. Instead of Linux kernel drivers it talks to the firmware through ASUS's `ATKACPI` driver ("ASUS System Control Interface", installed with MyASUS or Windows Update), with the same device IDs G-Helper uses, and to the keyboard/Slash controller over USB HID. It is written in Python with Qt (PySide6). All windows have a fixed size like on Linux.

- Performance modes (also your own), Windows power mode, CPU boost, power limits and fan curves for CPU, GPU and middle fan; from 85 °C every fan runs at least 20 %
- GPU modes Eco, Standard, Optimized (Eco on battery) and Ultimate (MUX, asks for a restart). Before Eco, Avocontrol checks with `nvidia-smi` whether programs use the RTX and asks (cancel / retry / after restart); the switch waits until Windows has really removed or added the NVIDIA adapter
- Screen: refresh rate (Auto / lowest / highest), flicker-free dimming, Splendid modes, colour temperature and gamut (ASUS colour profiles), OLED care with OLED protection and the 2-minute screen saver
- Keyboard lighting and power states (Aura over USB HID), Slash Lighting, FN-Lock, M-keys/Copilot key bindings, boot sound, charge limit (also one-time 100 %), automation on AC/battery, ASUS services start/stop, tray icon, autostart, updates (Avocontrol, ASUS BIOS/firmware and drivers)

**Installation:** download `Avocontrol-Setup.exe`, start it, choose the folder if you like and click **Install** – Avocontrol is installed for your user (no administrator rights, default `%LOCALAPPDATA%\Programs\Avocontrol`, Start menu entry, autostart) and starts by itself. Like G-Helper it has no taskbar button and lives in the notification area (tray). Updates from inside the app install the same way. Remove it under *Settings → Apps → Installed apps*; your settings in `%APPDATA%\Avocontrol` are kept. Without the setup: extract `Avocontrol-Windows.zip` and double-click `Avocontrol.exe`, which opens the same install window.

`Avocontrol.exe` is the unmodified, Authenticode-signed `pythonw.exe` of the Python Software Foundation (all other binaries are signed by Python, Qt or Microsoft or come unchanged from PyPI), so Windows 11 *Smart App Control* lets the installed app run. The setup itself is not signed: SmartScreen may warn ("More info" → "Run anyway"), and on PCs with Smart App Control turned on Windows may block it – then use the ZIP. Do not run Armoury Crate at the same time. `Avocontrol.exe -m avocontrol_win --selftest --report report.json` writes a hardware report for bug reports.

**Development:** `cd windows && pip install -r requirements.txt && python -m avocontrol_win` (`--demo` simulates a laptop). Unit tests: `python -m unittest discover -s tests`. Build: `python tools/build_dist.py` (dist folder + ZIP) and `pyinstaller setup.spec` (setup).

## Platform, Windows and dual boot

The Linux edition never touches the EFI system partition, the boot loader (GRUB, shim), Secure Boot, BitLocker or Windows files.

On a dual-boot laptop some settings live in the ASUS firmware and are therefore shared with Windows:

| Setting | Kept when you boot Windows? | Notes |
| --- | --- | --- |
| GPU Eco (`dgpu_disable`) | Yes | Same firmware switch G-Helper uses. Windows starts without the NVIDIA GPU until Avocontrol for Windows, G-Helper or Armoury Crate selects Standard. |
| Ultimate (MUX) | Yes | Changed only through supergfxctl; takes effect after a reboot, for both systems. |
| Panel overdrive, boot sound | Yes | Firmware settings. |
| Keyboard and Slash lighting | Usually | Stored in the keyboard/Slash controller; Windows tools set their own values. |
| Charge limit | Depends on the model | Windows tools apply their own limit. |
| Performance mode, power limits, fan curves | Reset or overwritten by Windows tools | Avocontrol reapplies its mode at every start and after resume. |
| iGPU minimum frequency, CPU temperature limit, EPP, refresh rate, gamma, ICC profile | No | Linux runtime or per-user settings. |

## Known limitations

The following observations were recorded on the GU606AP with kernel 7.3.4 and asusctl 6.3.8.

- Slash control uses reverse-engineered HID packets because asusd exposes no matching Slash interface.
- FN-Lock has no writable kernel interface on this setup. Use Fn+Esc; the application stores the preference.
- The Cross Loading Processor Power attribute is unavailable; its control only stores a value.
- ASUS PPT attributes report unavailable, so Intel RAPL provides the effective power limits.
- EC fan curves provide no hysteresis. The corresponding controls only store preferences.
- Fan RPM axes use percentages mapped to PWM, based on 6400/6400/10000 RPM maxima. Actual RPM may differ.
- Wayland window placement is managed by the compositor.
- GPU availability depends on firmware state, the NVIDIA driver and active clients. Firmware Eco can be blocked by applications holding GPU device files.
- The session environment generator selects Intel/Mesa for ordinary application launches in Hybrid mode. Processes that are already running need to be restarted to inherit those settings.
- GNOME shows OSD feedback as notifications when layer-shell overlays are unavailable.
- GNOME Night Light can overwrite gamma settings; the application reapplies its ramp periodically. Software dimming is unavailable on KDE.
- tuned-ppd or power-profiles-daemon may change the profile or EPP on AC-power changes; Avocontrol follows such external profile changes.
- A language change takes effect after Avocontrol restarts.
- The iGPU minimum frequency follows events of the running app. If the refresh rate is changed while Avocontrol is not running, the value is adjusted at the next start; quitting Avocontrol keeps the current value until the next reboot.
- While the NVIDIA GPU is awake (Standard), the dGPU temperature is read with `nvidia-smi` at most every 5 seconds (each call starts a separate process).
- `uninstall.sh` keeps the supergfxd settings written by the installer (`hotplug_type`, `logout_timeout_s`) and the firmware GPU mode.
- OLED care is software only. The ASUS firmware attributes and asusctl offer no panel, Pixel Shift or OLED Care interface on Linux, and whether the panel shifts or compensates on its own cannot be read out. The screen saver does not repair burn-in. A whole-screen Pixel Shift is deliberately not offered: moving the entire GNOME Shell picture by fractions of a pixel (fractional scaling) left bright lines at the right and bottom screen edge.

## Optional Cardwire backend

The default uses the firmware path. Cardwire is an optional Eco/Standard backend for Intel/NVIDIA systems in Hybrid MUX mode on Wayland. Its Eco mode keeps the NVIDIA driver bound. The interface distinguishes blocked GPU access from PCI power states such as D0, D3hot and D3cold.

Before switching backends, make the GPU available in firmware Standard. Check package conflicts. Run cardwired only with supergfxd and switcheroo-control stopped and protected against reactivation. Disable Cardwire's independent battery and display automation.

After closing the existing tray instance, launch

```bash
AVOCONTROL_GPU_BACKEND=cardwire avocontrol
```

Eco and Standard then use Cardwire Integrated and Hybrid. Ultimate remains a firmware operation. Profiles, fans, lighting and charge limits remain managed by Avocontrol.

To return, select Hybrid in Cardwire, stop cardwired, remove the temporary service and D-Bus changes, and restore the original GPU services. Start Avocontrol without the backend variable and verify PCI detection, driver binding and UVM.

### Recorded live test

An earlier project test on Fedora 45, GNOME/Wayland, Intel Xe, an RTX 5070 Laptop GPU, NVIDIA 620.70.06 and Cardwire 0.12.3 (signed Terra package, Cardwire automation disabled) measured whole-laptop battery power from voltage and current, sampled every two seconds after an eight-second wait.

| Mode | Samples | Whole-laptop power, range and median | RTX state |
| --- | ---: | --- | --- |
| Firmware Standard | 8 | 17.21–17.41 W, median 17.34 W | D0, active |
| Firmware Eco | 0 | Not measured; Chromium and Ptyxis blocked switching | — |
| Cardwire Eco 1 | 8 | 17.65–18.39 W, median 17.91 W | D0 |
| Cardwire Eco 2 | 8 | 17.49–17.70 W, median 17.56 W | D0 |
| Cardwire Eco 3 | 8 | 17.15–17.36 W, median 17.25 W | D0 |

Three Eco–Standard cycles completed, but all 24 Eco samples remained at D0, so these results show no reproducible power saving. A complete comparison requires firmware Eco after clients release the GPU, followed by equivalent Cardwire measurements. These are historical results and were not rerun for this documentation.

## Development and tests

```bash
python3 -m unittest discover -s tests -v   # no hardware access, no root
python3 -m avocontrol --no-apply               # GUI test mode, nothing is written
```

The tests cover locale detection and fallback, manual language choice and persistence, the completeness of the German/English catalog (including placeholders and leftover untranslated strings), configuration migration, and the helper's request and value validation. Hardware switching (GPU modes, fan curves, power limits) has to be tested manually on a real device. GitHub Actions runs the same tests on every push and pull request (`.github/workflows/tests.yml`).

| Path | Purpose |
| --- | --- |
| `install.sh`, `uninstall.sh` | Installation and removal |
| `helper/avocontrol-helper` | Privileged operations invoked through pkexec |
| `helper/avocontrol-supergfx-sync` | Aligns the supergfxd configuration with the firmware state |
| `data/` | Polkit, udev, systemd, desktop entry and icon |
| `avocontrol/app.py` | Application lifecycle, windows, tray and telemetry |
| `avocontrol/controller.py` | Modes, GPU switching, display and automation |
| `avocontrol/config.py` | Settings and presets |
| `avocontrol/i18n.py` | Language detection and the English catalog (German is the source language) |
| `avocontrol/hardware.py` | Hardware detection and helper queue |
| `avocontrol/display.py`, `icc.py` | Display modes, gamma and color profiles |
| `avocontrol/tray.py`, `hotkeys.py` | Tray and evdev hotkeys |
| `avocontrol/ui_*.py`, `widgets.py`, `style.css` | Interface |
| `tests/` | Automated tests |

New user-visible text is written in German inside `_("…")` (or `N_("…")` for tables) and needs an English entry in `avocontrol/i18n.py`; the tests fail otherwise.

## Uninstallation

```bash
./uninstall.sh
```

This stops a running instance, restores the original iGPU minimum frequency and removes the program files, helper, Polkit, udev and systemd files and the autostart entry. Your settings in `~/.config/avocontrol/` are kept.

## Attribution and license

The original layout, colors, controls, chart colors, German strings and icons derive from seerge/G-Helper. See the [upstream project](https://github.com/seerge/g-helper).

Icons8 assets included upstream retain their attribution. See `avocontrol/icons/LICENSE-ICONS.txt` and [Icons8](https://icons8.com).

Copyright (C) 2026 Breitmann177. Based on G-Helper, copyright seerge and contributors. Licensed under GPL-3.0; see [LICENSE](LICENSE). The Linux application is a Python/GTK4 reimplementation.
