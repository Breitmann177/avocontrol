"""User interface language: German and English (copied from the Linux edition, avocontrol/i18n.py).

Windows-only texts are in ``EN_WINDOWS`` at the end.

Source strings in the code are German. ``_()`` returns them unchanged for German and
looks up the English text in ``EN`` otherwise. Placeholders use ``str.format`` names
(``{value}``) and must be identical in both languages (checked by tests/test_i18n.py).

Language selection (config key ``language``):
  "auto" – effective system locale (LC_ALL > LC_MESSAGES > LANG, LANGUAGE list);
           de/de_DE/de_AT/de_CH/... -> German, everything else -> English.
  "de" / "en" – explicit choice; survives restarts.
No network access, no location lookup, no translation service.
"""
import os
import sys

SUPPORTED = ("de", "en")
CHOICES = ("auto", "de", "en")
FALLBACK = "en"

_lang = FALLBACK


def _code(value):
    """'de_AT.UTF-8' -> 'de'; 'C'/'POSIX'/'' -> ''."""
    if not value:
        return ""
    base = value.split(".", 1)[0].split("@", 1)[0]
    if base in ("C", "POSIX"):
        return ""
    return base.replace("-", "_").split("_", 1)[0].lower()


def detect_system_language(env=None):
    """Windows: Anzeigesprache des Benutzers (GetUserDefaultUILanguage); sonst wie unter Linux
    LC_ALL > LC_MESSAGES > LANG. Deutsch → "de", alles andere → Englisch."""
    if env is None and sys.platform == "win32":
        try:
            import ctypes
            langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "de" if (langid & 0x3FF) == 0x07 else FALLBACK
        except (AttributeError, OSError):
            return FALLBACK
    env = os.environ if env is None else env
    locale_value = ""
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if env.get(var):
            locale_value = env[var]
            break
    if _code(locale_value):
        for item in (env.get("LANGUAGE") or "").split(":"):
            code = _code(item)
            if code in SUPPORTED:
                return code
    code = _code(locale_value)
    return code if code in SUPPORTED else FALLBACK


def resolve(preference, env=None):
    """'auto' | 'de' | 'en' (anything else counts as 'auto') -> 'de' | 'en'."""
    if preference in SUPPORTED:
        return preference
    return detect_system_language(env)


def set_language(preference, env=None):
    global _lang
    _lang = resolve(preference, env)
    return _lang


def current():
    return _lang


def _(text):
    if _lang == "de":
        return text
    return EN.get(text, text)


def N_(text):
    """Marks a German source string for the catalog; translated later where it is shown."""
    return text


def number(value, digits=1):
    """Locale-style decimal number: 12,5 (German) / 12.5 (English)."""
    s = f"{value:.{digits}f}"
    return s.replace(".", ",") if _lang == "de" else s


# Display names of the language choice: the language names stay in their own language
# so that a user can always find their language again.
def choice_labels():
    return {"auto": _("Automatisch (Systemsprache)"), "de": "Deutsch", "en": "English"}


EN = {
    # --- app.py --------------------------------------------------------------
    "Nur im System-Tray starten": "Start in the system tray only",
    "Testmodus: nichts an die Hardware schreiben": "Test mode: do not write anything to the hardware",
    "Mit geöffnetem Fenster „Lüfter und Leistung“ starten": "Start with the “Fans and Power” window open",
    "Mit geöffnetem Extra-Fenster starten": "Start with the Extra window open",
    "Fenster als PNG speichern und beenden (Debug)": "Save the windows as PNG and quit (debug)",
    "DATEI": "FILE",
    "Avocontrol benötigt eine erreichbare grafische Sitzung.": "Avocontrol needs a reachable graphical session.",
    "Lüfter und Leistung - {cpu}": "Fans and Power - {cpu}",
    "Neustart erforderlich": "Restart required",
    "Später": "Later",
    "Jetzt neu starten": "Restart now",
    "Eco Modus": "Eco mode",
    "Diese Programme verwenden die RTX: {names}.\n\nSpeichere deine Arbeit und schließe die Programme, "
    "oder merke Eco für den nächsten Neustart vor.":
        "These programs are using the RTX: {names}.\n\nSave your work and close the programs, "
        "or schedule Eco for the next restart.",
    "Abbrechen": "Cancel",
    "Erneut versuchen": "Try again",
    "Nach Neustart": "After restart",
    "Abmelden erforderlich": "Log out required",
    "Jetzt abmelden": "Log out now",
    "Avocontrol öffnen": "Open Avocontrol",
    "Eco": "Eco",
    "Standard": "Standard",
    "Optimiert": "Optimized",
    "Beenden": "Quit",
    " · CPU {temp}°C": " · CPU {temp}°C",
    " · Akku {percent}%": " · Battery {percent}%",
    "Mikrofon stummschalten": "Mute microphone",
    "Befehl konnte nicht gestartet werden: {error}": "Command could not be started: {error}",
    "Sprache geändert": "Language changed",
    "Avocontrol muss neu gestartet werden, damit die neue Sprache überall angezeigt wird.":
        "Avocontrol needs to restart to show the new language everywhere.",
    "Jetzt neu starten (Avocontrol)": "Restart Avocontrol now",

    # --- controller.py -------------------------------------------------------
    "Nur iGPU": "iGPU only",
    "iGPU + dGPU": "iGPU + dGPU",
    "Nur dGPU": "dGPU only",
    "Leise": "Silent",
    "Ausbalanciert": "Balanced",
    "Turbo": "Turbo",
    "Benutzerdefiniert {n}": "Custom {n}",
    "Helfer nicht installiert – bitte install.sh ausführen (Modus wird nicht automatisch gesetzt)":
        "Helper is not installed – please run install.sh (the mode is not applied automatically)",
    "Leistungsmodus": "Performance mode",
    "Leistungsgrenzen": "Power limits",
    "Lüfterkurve": "Fan curve",
    "unbekannt": "unknown",
    "RTX-Zugriff gesperrt · {state}": "RTX access blocked · {state}",
    "Für Ultimativ zuerst zum Firmware-Backend wechseln.": "Switch to the firmware backend before using Ultimate.",
    "Dieses Modell hat keinen MUX-Schalter.": "This model has no MUX switch.",
    "Ultimativ ist deaktiviert – wird auf diesem System nicht genutzt.":
        "Ultimate is disabled – it is not used on this system.",
    "NVIDIA-Treiber ist per Kernel-Parameter (module_blacklist) gesperrt – nur Eco ist möglich.":
        "The NVIDIA driver is blocked by a kernel parameter (module_blacklist) – only Eco is possible.",
    "NVIDIA-Treiber ist nicht geladen.": "The NVIDIA driver is not loaded.",
    "Eco konnte nicht für den Neustart vorgemerkt werden.": "Eco could not be scheduled for the restart.",
    "Eco ist vorgemerkt. Avocontrol versucht den Wechsel beim ersten Start nach dem Neustart erneut.":
        "Eco is scheduled. Avocontrol will retry the switch the first time it starts after the restart.",
    "GPU-Umschaltung läuft bereits …": "A GPU switch is already in progress …",
    "[dry-run] GPU → {target}": "[dry-run] GPU → {target}",
    "GPU-Umschaltung auf „{target}“ hat nach {seconds} s nicht reagiert und wurde abgebrochen.":
        "Switching the GPU to “{target}” did not respond within {seconds} s and was cancelled.",
    "Ohne NVIDIA-Treiber ist nur Eco möglich (MUX muss auf Hybrid stehen).":
        "Without the NVIDIA driver only Eco is possible (the MUX must be set to Hybrid).",
    "GPU": "GPU",
    "GPU: dgpu_disable wurde nicht übernommen – dGPU ist noch aktiv.":
        "GPU: dgpu_disable was not applied – the dGPU is still active.",
    "GPU-Umschaltung fehlgeschlagen: {error}": "GPU switch failed: {error}",
    "GPU: {message}": "GPU: {message}",
    "GPU Modus „{mode}“ ist vorgemerkt. Er wird beim Abmelden aktiv, weil der Desktop die NVIDIA-Karte "
    "gerade benutzt.":
        "GPU mode “{mode}” is scheduled. It becomes active when you log out, because the desktop is "
        "currently using the NVIDIA card.",
    "Für den GPU-Modus „{mode}“ ist ein Neustart erforderlich.": "The GPU mode “{mode}” requires a restart.",
    "GPU Modus": "GPU mode",
    "GPU-Wechsel durch Hardwarestatus noch nicht bestätigt.": "The GPU switch is not yet confirmed by the hardware state.",
    "Bildschirm: {message}": "Display: {message}",
    "Darstellung: {message}": "Color mode: {message}",
    "Farbraum: {message}": "Color gamut: {message}",
    "Slash Lighting": "Slash Lighting",
    "Tastatur": "Keyboard",
    "Dieser Kernel bietet keine FN-Lock-Schnittstelle – bitte Fn+Esc drücken":
        "This kernel offers no FN-Lock interface – please press Fn+Esc",
    "FN-Lock": "FN-Lock",
    "an": "on",
    "aus": "off",
    "Ladebegrenzung": "Charge limit",
    "Einmalig auf 100% aufladen": "Charge to 100% once",
    "Akku: {message}": "Battery: {message}",
    "Stromquelle": "Power source",
    "Netzteil": "AC adapter",
    "Akku": "Battery",
    "Dienst {name}": "Service {name}",
    "Boot-Sound": "Boot sound",
    "Laptopbeleuchtung: {message}": "Laptop lighting: {message}",

    # --- hardware.py / display.py --------------------------------------------
    "{command} nicht gefunden": "{command} not found",
    "{command}: Zeitüberschreitung": "{command}: timed out",
    "{command}: {error}": "{command}: {error}",
    "Helfer nicht installiert (install.sh)": "Helper is not installed (install.sh)",
    "Autorisierung abgelehnt": "Authorization denied",
    "Helfer nicht ausführbar": "Helper is not executable",
    "unbekannter Fehler": "unknown error",
    "internes Display (eDP) in kscreen-doctor nicht gefunden": "internal display (eDP) not found in kscreen-doctor",
    "Kein unterstützter Wayland-Compositor (GNOME/KDE) erkannt": "No supported Wayland compositor (GNOME/KDE) detected",
    "keine passenden Modi gefunden": "no matching modes found",
    "{hz} Hz wird vom Panel nicht angeboten": "{hz} Hz is not offered by the panel",
    "internes Display nicht gefunden": "internal display not found",
    "Software-Dimmen benötigt GNOME (Mutter)": "Software dimming requires GNOME (Mutter)",
    "CRTC des internen Displays nicht gefunden": "CRTC of the internal display not found",
    "colormgr nicht installiert": "colormgr is not installed",
    "colord kennt das interne Display nicht": "colord does not know the internal display",
    "{gamut}: nativer Panel-Farbraum": "{gamut}: native panel color gamut",
    "Profil konnte nicht in colord importiert werden": "The profile could not be imported into colord",
    "python3-evdev nicht installiert": "python3-evdev is not installed",
    "Hotkey-Gerät nicht lesbar (Gruppe 'input' oder udev-Regel fehlt)":
        "Hotkey device is not readable (group 'input' or udev rule missing)",

    # --- ui_main.py ----------------------------------------------------------
    "dGPU zum Stromsparen abschalten": "Turn off the dGPU to save power",
    "dGPU aktivieren": "Enable the dGPU",
    "Ultimativ": "Ultimate",
    "Verbindet den Bildschirm mit der dGPU für maximale Leistung.":
        "Connects the display to the dGPU for maximum performance.",
    "Eco-Modus im Batteriebetrieb. Standard, wenn eingesteckt.": "Eco on battery. Standard when plugged in.",
    "Statisch": "Static",
    "Atmend": "Breathe",
    "Farbzyklus": "Color cycle",
    "Stroboskop": "Strobe",
    "Lüfter + Leistung": "Fans + Power",
    "Leistungsmodus: {mode}": "Performance mode: {mode}",
    "\n\nGesperrt: {reason}": "\n\nBlocked: {reason}",
    "Wechseln …": "Switching …",
    " → {mode} (nach Abmelden)": " → {mode} (after logout)",
    " → Eco (nach Neustart)": " → Eco (after restart)",
    "GPU Modus: {state}": "GPU mode: {state}",
    "Bildschirm": "Display",
    "Auto": "Auto",
    "Bildschirm: {hz}Hz": "Display: {hz}Hz",
    "Flackerfreies Dimmen / Darstellungsmodus": "Flicker-free dimming / Color mode",
    "Lebendig": "Vivid",
    "Augenschonend": "Eye care",
    "Original": "Original",
    "Natürlich": "Natural",
    "OLED Premium": "OLED Premium",
    "Kino": "Cinema",
    "Gaming": "Gaming",
    "Competitive": "Competitive",
    "Original: unverändert. OLED Premium: Allround-Modus mit mehr Tiefe und Kontrast, Schatten bleiben erhalten. Natürlich: neutrale Tonkurve und Weißpunkt. Lebendig: kräftiger Kontrast. Kino: tiefere Mitten. Gaming: leichter Kontrast. Competitive: dunkle Bereiche aufgehellt. Wirkt auch in Spielen, kostet keine Leistung.":
        "Original: unchanged. OLED Premium: all-round mode with more depth and contrast, shadow detail kept. Natural: neutral tone curve and white point. Vivid: strong contrast. Cinema: deeper midtones. Gaming: mild contrast. Competitive: dark areas brightened. Works in games too, costs no performance.",
    "Farbraum per ICC-Profil. Unter GNOME 51 im normalen (SDR-)Betrieb ohne sichtbare Wirkung, weil GNOME das Profil dort nicht anwendet (getestet). Das Panel zeigt dann seinen vollen Farbraum.":
        "Colour space via ICC profile. On GNOME 51 in normal (SDR) mode it has no visible effect because GNOME does not apply the profile there (tested). The panel then shows its full colour gamut.",
    "Kalt": "Cold",
    "Neutral": "Neutral",
    "Warm": "Warm",
    "Gamut: {gamut}": "Gamut: {gamut}",
    "Aus": "Off",
    "Dunkel": "Dim",
    "Mittel": "Medium",
    "Hell": "Bright",
    "Ladezustand": "Battery level",
    "Audio-Visualisierung": "Audio visualizer",
    "Dunkel (aus)": "Dark (off)",
    "Slash": "Slash",
    "Slash-Gerät (0B05:19B6) nicht gefunden": "Slash device (0B05:19B6) not found",
    "Start- und Herunterfahranimation": "Boot and shutdown animation",
    "Standby-Animation": "Sleep animation",
    "Warnung bei niedrigem Akkustand": "Low battery warning",
    "Im Batteriebetrieb abschalten": "Turn off on battery",
    "Deckel": "Lid",
    "Intervall": "Interval",
    "Laptoptastatur": "Laptop keyboard",
    "Overlay": "Overlay",
    "Fn+F Funktionen ohne Fn Taste nutzen": "Use Fn+F functions without the Fn key",
    "Farbe": "Color",
    "Diese Tastatur hat keine RGB-Beleuchtung": "This keyboard has no RGB lighting",
    "Extra": "Extra",
    "Ladebegrenzung: {percent}%": "Charge limit: {percent}%",
    "Beim Start ausführen": "Run at startup",
    "Version: {version}": "Version: {version}",
    "Aktualisierungen": "Updates",
    "Schließen": "Close",
    "  Lüfter: {rpm}RPM": "  Fan: {rpm}RPM",
    "Mid Lüfter: {rpm}RPM": "Mid fan: {rpm}RPM",
    "Lädt": "Charging",
    "Entlädt": "Discharging",
    "{state}: {watts}W": "{state}: {watts}W",
    "Akkustand: {percent}%": "Battery: {percent}%",

    # --- ui_fans.py ----------------------------------------------------------
    "CPU Lüfterprofil, RPM/°C": "CPU fan profile, RPM/°C",
    "GPU Lüfterprofil, RPM/°C": "GPU fan profile, RPM/°C",
    "Mittleres Lüfterprofil, RPM/°C": "Mid fan profile, RPM/°C",
    "Windows Power Mode": "Windows Power Mode",
    "Linux: Energy Performance Preference (EPP) aller Kerne": "Linux: Energy Performance Preference (EPP) of all cores",
    "CPU-Boost": "CPU boost",
    "Disabled: Turbo aus (intel_pstate/no_turbo=1) – kühl und leise":
        "Disabled: turbo off (intel_pstate/no_turbo=1) – cool and quiet",
    "Leistungsbegrenzung": "Power limits",
    "Vom aktuellen Kernel nicht bereitgestellt – Wert wird nur gespeichert":
        "Not provided by the current kernel – the value is only saved",
    "Leistungsgrenzen anwenden": "Apply power limits",
    "Grafik": "Graphics",
    "Flüssige 240 Hz (iGPU ≥ {mhz} MHz)": "Smooth 240 Hz (iGPU ≥ {mhz} MHz)",
    "Bei 240 Hz (Eco und Standard) hält die Intel-Grafik mindestens {mhz} MHz – "
    "sonst fallen Bilder aus. Kein Mehrverbrauch im Leerlauf. "
    "Bei 60 Hz oder ausgeschaltet gilt der ursprüngliche Wert.":
        "At 240 Hz (Eco and Standard) the Intel graphics keeps at least {mhz} MHz – "
        "otherwise frames are dropped. No extra idle power. "
        "At 60 Hz or when switched off the original value applies.",
    "iGPU-Mindesttakt": "iGPU minimum frequency",
    "BIOS Lüfterkurven": "BIOS fan curves",
    "Eigenes Profil auf Basis des aktuellen anlegen": "Create a custom profile based on the current one",
    "Einrasten": "Snap",
    "Kernel stellt keine asus_custom_fan_curve bereit – Kurven werden nur gespeichert":
        "The kernel provides no asus_custom_fan_curve – curves are only saved",
    "Hysterese hoch": "Hysteresis up",
    "Hysterese runter": "Hysteresis down",
    "Die Lüftersteuerung des EC unterstützt unter Linux keine Hysterese – der Wert wird gespeichert, "
    "aber nicht an die Firmware übergeben.":
        "The EC fan control does not support hysteresis on Linux – the value is saved but not passed "
        "to the firmware.",
    "Niedrig": "Low",
    "Hoch": "High",
    "Werkseinstellungen": "Factory defaults",
    "Lüfterkurve anwenden": "Apply fan curve",

    # --- ui_extra.py ---------------------------------------------------------
    "Lautstärke verringern": "Volume down",
    "Lautstärke erhöhen": "Volume up",
    "Stummschalten": "Mute",
    "Druck": "Print screen",
    "Wiedergabe / Pause": "Play / Pause",
    "Aura umschalten": "Switch Aura",
    "Bildschirm umschalten": "Switch display",
    "Bildschirm sperren": "Lock screen",
    "FN Sperre umschalten": "Toggle FN lock",
    "Avocontrol Fenster öffnen": "Open Avocontrol window",
    "Benutzerdefiniert": "Custom",
    "Extra-Einstellungen": "Extra settings",
    "Tastenbelegung": "Key bindings",
    "Taste erkennen": "Detect key",
    "Zurücksetzen": "Reset",
    "Aktion": "Action",
    "python3-evdev fehlt": "python3-evdev is missing",
    "Jetzt die Taste drücken …": "Press the key now …",
    "Erkannt: {key}": "Detected: {key}",
    "Laptopbeleuchtung": "Laptop lighting",
    "Aktiv": "Awake",
    "Start": "Boot",
    "Standby": "Sleep",
    "Herunterfahren": "Shutdown",
    "Helligkeit": "Brightness",
    "Sonstiges": "Other",
    "dGPU beim Akkubetrieb abschalten (Auto-Eco)": "Turn off the dGPU on battery (Auto-Eco)",
    "Slash Lighting: Im Batteriebetrieb abschalten": "Slash Lighting: turn off on battery",
    "Nicht ändern": "Do not change",
    "Leistungsmodus am Netzteil": "Performance mode on AC",
    "Leistungsmodus im Akkubetrieb": "Performance mode on battery",
    "Sprache": "Language",
    "Automatisch (Systemsprache)": "Automatic (system language)",
    "ASUS Dienste laufen: {count}": "ASUS services running: {count}",
    "Starten": "Start",
    "Stoppen": "Stop",
    "Standardbelegung": "Default",
    "Beende Dienste": "Stopping services",
    "Starte Dienste": "Starting services",
    "Schonbildschirm": "Screen saver",
    "Schonbildschirm läuft (2 Minuten), danach geht der Bildschirm aus. Taste, Klick oder Mausbewegung bricht ab.":
        "Screen saver running (2 minutes), then the screen turns off. Any key, click or mouse movement stops it.",
    "OLED-Pflege": "OLED care",
    "Pixel Shift (obere Leiste)": "Pixel Shift (top bar)",
    "Verschiebt nur die Symbole und die Uhr der oberen Leiste alle 3 Minuten um 1–2 Pixel. Fenster und der übrige Bildschirm werden nicht verschoben.":
        "Moves only the icons and the clock of the top bar by 1–2 pixels every 3 minutes. Windows and the rest of the screen are not moved.",
    "Pixel Shift gibt es nur unter GNOME": "Pixel Shift is only available on GNOME",
    "Pixel-Shift-Erweiterung fehlt – bitte install.sh erneut ausführen":
        "The Pixel Shift extension is missing – please run install.sh again",
    "GNOME-Einstellungen nicht gefunden": "GNOME settings not found",
    "Pixel Shift ist nach dem nächsten Ab- und Anmelden aktiv": "Pixel Shift becomes active after you log out and back in",
    "2 Minuten ein sehr dunkles, langsames Muster, danach geht der Bildschirm aus. Software-Schutz – repariert kein Einbrennen.":
        "Two minutes of a very dark, slow pattern, then the screen turns off. Software protection – it does not repair burn-in.",
    "Pixel Shift der oberen Leiste aktiv": "Top bar Pixel Shift active",
    "Pixel Shift nach dem nächsten Anmelden aktiv": "Pixel Shift active after the next login",
    "OLED-Schutz-Einstellungen aktiv": "OLED protection settings active",
    "Keine Software-Schutzfunktion aktiv": "No software protection active",
    "Native Panel-Funktionen: unter Linux nicht verfügbar": "Native panel features: not available on Linux",
    "Schonbildschirm abgebrochen": "Screen saver stopped",
    "Erneut prüfen": "Check again",
    "Kernel und ASUS-Dienste": "Kernel and ASUS services",
    "Aktualisieren": "Update",
    "Name": "Name",
    "Installiert": "Installed",
    "Neueste": "Latest",
    "Status": "Status",
    "BIOS und Firmware (ASUS)": "BIOS and firmware (ASUS)",
    "Linux-System": "Linux system",
    "Geräte-Firmware (fwupd)": "Device firmware (fwupd)",
    "Lädt die neue Version direkt herunter und installiert sie. Deine Einstellungen bleiben erhalten.":
        "Downloads and installs the new version directly. Your settings are kept.",
    "Wird geprüft …": "Checking …",
    "Aktuell": "Up to date",
    "Neu": "New",
    "Nur Windows": "Windows only",
    "Nicht erreichbar": "Not reachable",
    "Laden": "Download",
    "Jetzt herunterladen und installieren?": "Download and install it now?",
    "Installieren": "Install",
    "Diese Version überspringen": "Skip this version",
    "Jetzt herunterladen und installieren? Im Terminal wird einmal nach deinem Passwort gefragt.":
        "Download and install it now? A terminal will ask for your password once.",
    "Avocontrol {version} ist verfügbar": "Avocontrol {version} is available",
    "BIOS {version} für {model} ist verfügbar": "BIOS {version} for {model} is available",
    "Installiert ist {version}. Unter Updates steht der Download von ASUS.": "Installed: {version}. Updates has the download from ASUS.",
    "Ordner öffnen": "Open folder",
    "BIOS {version} wird geladen …": "Downloading BIOS {version} …",
    "BIOS {version} heruntergeladen": "BIOS {version} downloaded",
    "Gespeichert in {folder}.\n\nSo wird es installiert (ASUS EZ Flash, ohne Windows):\n1. Die Datei aus dem Ordner auf einen FAT32-USB-Stick kopieren.\n2. Netzteil anschließen und neu starten, beim ASUS-Logo F2 drücken.\n3. Advanced → ASUS EZ Flash Utility → Datei auf dem Stick auswählen.\nWährend des Updates nicht ausschalten.":
        "Saved in {folder}.\n\nHow to install it (ASUS EZ Flash, no Windows needed):\n1. Copy the file from the folder to a FAT32 USB stick.\n2. Connect the charger and restart; press F2 at the ASUS logo.\n3. Advanced → ASUS EZ Flash Utility → select the file on the stick.\nDo not turn the laptop off during the update.",
    "Automatisch nach Avocontrol-Updates suchen": "Check for Avocontrol updates automatically",
    "OLED-Schutz": "OLED protection",
    "Bildschirm nach 3 Minuten aus, dunkles Design, Dock ausblenden.": "Screen off after 3 minutes, dark style, hidden dock.",
    "Info": "About",
    "Vorbild": "Based on",
    "Steuerung für ASUS-Laptops unter Linux.": "Control app for ASUS laptops on Linux.",
    "Fertig – Enter schließt das Fenster ": "Done – press Enter to close this window ",
    "Firmware": "Firmware",
    "Avocontrol {version} wird geladen …": "Downloading Avocontrol {version} …",
    "Kein Terminal gefunden. Bitte selbst ausführen: {command}": "No terminal found. Please run: {command}",
    "Download fehlgeschlagen: {error}": "Download failed: {error}",
}

# Windows-only texts (the catalog above is the Linux one, unchanged)
from .i18n_windows import EN_WINDOWS  # noqa: E402

EN.update(EN_WINDOWS)
