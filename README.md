# G-Helper Linux

<p align="center">
  <a href="https://github.com/Breitmann177/g-helper-linux/releases/latest/download/G-Helper-Linux.tar.gz"><img src="https://img.shields.io/badge/Linux-Download-333333" alt="Download for Linux"></a>
</p>

An unofficial Python 3, PyGObject, GTK4, and Libadwaita implementation of G-Helper for Fedora with GNOME or KDE on Wayland. Development uses the ASUS ROG Zephyrus G16 GU606AP. Runtime hardware detection selects the controls available on each model.

This project is independent of ASUS and seerge/G-Helper. It changes hardware power, fan, and battery settings. The GPL-3.0 license includes the applicable warranty disclaimer.

Private releases require a GitHub account with repository access.

## Hardware support

ASUS laptops supported by the kernel's `asus-wmi` and `asus-armoury` interfaces are the intended targets. These include ROG Zephyrus, Strix, Flow, and TUF models, with a reduced feature set on some Zenbook and Vivobook systems.

| Hardware | Behavior |
| --- | --- |
| Intel or AMD Ryzen | `coretemp` or `k10temp` temperatures; Intel RAPL where available |
| NVIDIA, AMD, or no dGPU | GPU controls require a second GPU; Ultimate requires a MUX |
| One to three fans | Displays supported fan-curve interfaces |
| Different refresh rates | Reads the panel's available rates |
| RGB or single-color keyboard | Color controls require RGB support |
| Slash lighting | Available when the hardware is detected |
| Power limits | Values are clamped to firmware-reported ranges |

The GU606AP has preset profiles, including Quiet at 80 W with a custom fan curve. Other models begin with firmware defaults.

When reporting compatibility, include the model and the `[hw] …` output from `g-helper-linux --no-apply`. Reports can be filed in the [issue tracker](https://github.com/Breitmann177/g-helper-linux/issues).

## Installation

On a supported Fedora ASUS laptop, clone the repository or extract the Linux release.

```bash
git clone https://github.com/Breitmann177/g-helper-linux.git
cd g-helper-linux
./install.sh
```

Log out and back in after installation for input permissions and tray integration. Update with `git pull` followed by `./install.sh`.

The installer adds dependencies through dnf, a privileged helper, Polkit policies, udev rules, a charge-limit service, and a desktop entry. Its Polkit rule permits wheel-group users to invoke the helper without a password. The helper exposes predefined operations with value checks. GNOME tray support uses the AppIndicator extension.

Start from the application menu or run `g-helper-linux`.

| Option | Behavior |
| --- | --- |
| `--hidden` | Start in the tray |
| `--fans` | Open the fan and power window |
| `--no-apply` | Inspect the interface without applying hardware settings |

For a source-checkout preview, run `python3 -m ghelper --no-apply`. Uninstall with `./uninstall.sh`. User settings remain under `~/.config/g-helper-linux/`.

## Source layout

| Path | Purpose |
| --- | --- |
| `install.sh`, `uninstall.sh` | Installation and removal |
| `helper/ghelper-helper` | Privileged operations invoked through pkexec |
| `helper/ghelper-supergfx-sync` | Align supergfxd configuration with firmware state |
| `data/` | Polkit, udev, systemd, desktop entry, and icon |
| `ghelper/app.py` | Application lifecycle, windows, tray, and telemetry |
| `ghelper/controller.py` | Profiles, GPU switching, display, and automation |
| `ghelper/config.py` | Settings and presets |
| `ghelper/hardware.py` | Hardware detection and helper queue |
| `ghelper/display.py`, `icc.py` | Display modes, gamma, and color profiles |
| `ghelper/tray.py`, `hotkeys.py` | Tray and evdev hotkeys |
| `ghelper/ui_*.py`, `widgets.py`, `style.css` | Interface |

## Hardware interfaces

| Feature | Interface |
| --- | --- |
| Quiet, Balanced, Turbo | ASUS platform profile and SoC power limits |
| Power mode | Per-core EPP |
| CPU boost | `intel_pstate/no_turbo` |
| PL1 and PL2 | ASUS PPT attributes and Intel RAPL limits |
| GPU-to-CPU Dynamic Boost | `nv_dynamic_boost`, when the GPU mode permits it |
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
| Charge limit | asusctl, battery sysfs, and persisted systemd restoration |
| Battery power | Voltage multiplied by current |

Fan-curve temperatures must increase, PWM values must not decrease, and fan output at 85 °C or above must be at least 20%.

## Known hardware and desktop limitations

The following observations were recorded on the GU606AP with kernel 7.3.4 and asusctl 6.3.8.

- Slash control uses reverse-engineered HID packets because asusd exposes no matching Slash interface.
- FN-Lock has no writable kernel interface on this setup. Use Fn+Esc; the application stores the preference.
- The Cross Loading Processor Power attribute is unavailable. Its control stores a value without applying it.
- ASUS PPT attributes report unavailable, so Intel RAPL provides the effective power limits.
- EC fan curves provide no hysteresis. The corresponding controls store preferences.
- Fan RPM axes use percentages mapped to PWM, based on 6400/6400/10000 RPM maxima. Actual RPM may differ.
- Wayland window placement is managed by the compositor.
- GPU availability depends on firmware state, the NVIDIA driver, and active clients. Firmware Eco can be blocked by applications holding GPU device files.
- The session environment generator selects Intel/Mesa for ordinary application launches in Hybrid mode. Existing processes need a new launch to inherit those settings.
- On the tested laptop, Chromium can explicitly select the Intel render node with `--ozone-platform=wayland --render-node-override=/dev/dri/by-path/pci-0000:00:02.0-render`. Device paths vary between machines.
- GNOME uses notifications for OSD feedback when layer-shell overlays are unavailable.
- GNOME Night Light can overwrite gamma settings; the application reapplies its ramp periodically. Software dimming is unavailable on KDE.
- Fedora's tuned-ppd may overwrite profile or EPP settings on AC-power changes.

## Optional Cardwire backend

The default uses the firmware path. Cardwire is an optional Eco/Standard backend for Intel/NVIDIA systems in Hybrid MUX mode on Wayland. Its Eco mode keeps the NVIDIA driver bound. The interface distinguishes blocked GPU access from PCI power states such as D0, D3hot, and D3cold.

Before switching backends, make the GPU available in firmware Standard. Check package conflicts. Run cardwired only with supergfxd and switcheroo-control stopped and protected against reactivation. Disable Cardwire's independent battery and display automation.

After closing the existing tray instance, launch

```bash
GHELPER_GPU_BACKEND=cardwire g-helper-linux
```

Eco and Standard then use Cardwire Integrated and Hybrid. Ultimate remains a firmware operation. Profiles, fans, lighting, and charge limits remain managed by G-Helper.

To return, select Hybrid in Cardwire, stop cardwired, remove the temporary service and D-Bus changes, and restore the original GPU services. Start G-Helper without the backend variable and verify PCI detection, driver binding, and UVM.

### Recorded live test

The existing project record describes Fedora 45, GNOME/Wayland, Intel Xe, an RTX 5070 Laptop GPU, NVIDIA 620.70.06, and Cardwire 0.12.3 from a signed Terra package. Cardwire automation was disabled. Measurements were whole-laptop battery power calculated from voltage and current, sampled every two seconds after an eight-second wait.

| Mode | Samples | Whole-laptop power, range and median | RTX state |
| --- | ---: | --- | --- |
| Firmware Standard | 8 | 17.21–17.41 W, median 17.34 W | D0, active |
| Firmware Eco | 0 | Unmeasured; Chromium and Ptyxis blocked switching | — |
| Cardwire Eco 1 | 8 | 17.65–18.39 W, median 17.91 W | D0 |
| Cardwire Eco 2 | 8 | 17.49–17.70 W, median 17.56 W | D0 |
| Cardwire Eco 3 | 8 | 17.15–17.36 W, median 17.25 W | D0 |

Three Eco–Standard cycles completed, but all 24 Eco samples remained at D0. These results establish no reproducible power saving. A complete comparison requires firmware Eco after clients release the GPU, followed by equivalent Cardwire measurements.

The recorded Namik test used `qwen3.5:9b` at 100% CPU in Cardwire Eco and 100% GPU with 5.7 GB after Standard, while Ollama stayed running. Returning to firmware Standard restored the original services and removed the temporary Cardwire setup. These are historical project results; they were not rerun during documentation preparation.

## Attribution and license

The original layout, colors, controls, chart colors, German strings, and icons derive from seerge/G-Helper. See the [upstream project](https://github.com/seerge/g-helper).

Icons8 assets included upstream retain their attribution. See `ghelper/icons/LICENSE-ICONS.txt` and [Icons8](https://icons8.com).

Copyright (C) 2026 Breitmann177. Based on G-Helper, copyright seerge and contributors. Licensed under GPL-3.0; see [LICENSE](LICENSE). The Linux application is a Python/GTK4 reimplementation.
