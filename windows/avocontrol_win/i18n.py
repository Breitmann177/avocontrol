"""German and English interface text (same scheme as the Linux edition).

Source strings in the code are German. ``_()`` returns them unchanged for German and the
English text from ``EN`` otherwise. Placeholders use ``str.format`` names and must be the
same in both languages (checked by tests/test_i18n.py).
"""
import os
import sys

SUPPORTED = ("de", "en")
CHOICES = ("auto", "de", "en")
FALLBACK = "en"
_lang = FALLBACK


def detect_system_language():
    """German if the Windows display language is German, otherwise English."""
    if sys.platform == "win32":
        try:
            import ctypes
            langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "de" if (langid & 0x3FF) == 0x07 else "en"
        except (AttributeError, OSError):
            return FALLBACK
    value = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    return "de" if value.lower().startswith("de") else "en"


def resolve(choice):
    return choice if choice in SUPPORTED else detect_system_language()


def set_language(choice):
    global _lang
    _lang = resolve(choice)
    return _lang


def language():
    return _lang


def _(text):
    if _lang == "de":
        return text
    return EN.get(text, text)


def N_(text):
    """Mark a string for translation without translating it yet."""
    return text


EN = {
    # Modes and tiles
    "Leistungsmodus": "Performance mode",
    "Leistungsmodus: {mode}": "Performance mode: {mode}",
    "Leise": "Silent",
    "Ausbalanciert": "Balanced",
    "Turbo": "Turbo",
    "Lüfter + Leistung": "Fans + Power",
    "GPU Modus": "GPU mode",
    "GPU Modus: {state}": "GPU mode: {state}",
    "Eco": "Eco",
    "Standard": "Standard",
    "Ultimativ": "Ultimate",
    "Optimiert": "Optimized",
    "Unbekannt": "Unknown",
    "Keine dGPU": "No dGPU",
    "dGPU zum Stromsparen abschalten": "Turn off the dGPU to save power",
    "dGPU aktivieren": "Turn on the dGPU",
    "Verbindet den Bildschirm mit der dGPU für maximale Leistung.":
        "Connects the screen to the dGPU for maximum performance.",
    "Eco-Modus im Batteriebetrieb. Standard, wenn eingesteckt.":
        "Eco mode on battery. Standard when plugged in.",
    "Bildschirm": "Screen",
    "Bildschirm: {hz}Hz": "Screen: {hz}Hz",
    "Auto": "Auto",
    "Auto: im Batteriebetrieb die niedrigste, am Netzteil die höchste Bildrate.":
        "Auto: lowest refresh rate on battery, highest when plugged in.",
    "Panel Overdrive": "Panel overdrive",
    "Laptoptastatur": "Laptop keyboard",
    "Statisch": "Static",
    "Atmend": "Breathe",
    "Farbzyklus": "Color cycle",
    "Stroboskop": "Strobe",
    "Farbe": "Color",
    "Aus": "Off",
    "Niedrig": "Low",
    "Mittel": "Medium",
    "Hoch": "High",
    "Helligkeit": "Brightness",
    "Ladebegrenzung: {percent}%": "Battery charge limit: {percent}%",
    "Einmalig auf 100% aufladen": "Charge to 100% once",
    "Beim Start ausführen": "Run on startup",
    "Version: {version}": "Version: {version}",
    "Info": "About",
    "Aktualisierungen": "Updates",
    "Schließen": "Close",
    "Beenden": "Quit",
    "Anzeigen": "Show",
    "Sprache": "Language",
    "Systemsprache": "System language",
    "Deutsch": "German",
    "Englisch": "English",
    "Die Sprache wird nach einem Neustart von Avocontrol übernommen. Jetzt neu starten?":
        "The language changes after Avocontrol restarts. Restart now?",
    # Telemetry
    "CPU: {temp}°C": "CPU: {temp}°C",
    "GPU: {temp}°C": "GPU: {temp}°C",
    "  Lüfter: {rpm}RPM": "  Fan: {rpm}RPM",
    "Mid Lüfter: {rpm}RPM": "Mid fan: {rpm}RPM",
    "Akkustand: {percent}%": "Battery: {percent}%",
    "Entlädt: {watts}W": "Discharging: {watts}W",
    "Lädt": "Charging",
    "Netzteil": "Plugged in",
    # Driver / status
    "ASUS-Treiber nicht gefunden": "ASUS driver not found",
    "Avocontrol braucht den Treiber „ASUS System Control Interface“ (ATKACPI). Er kommt mit MyASUS oder über Windows Update. Bis dahin funktionieren nur Bildschirm und Energiemodus.":
        "Avocontrol needs the “ASUS System Control Interface” driver (ATKACPI). It comes with MyASUS or Windows Update. Until then only the screen and power mode work.",
    "Armoury Crate läuft und kann Einstellungen von Avocontrol überschreiben.":
        "Armoury Crate is running and may overwrite Avocontrol's settings.",
    "Gespeichert: {what}": "Applied: {what}",
    "Fehlgeschlagen: {what}": "Failed: {what}",
    # GPU dialogs
    "Ultimativ verbindet den Bildschirm direkt mit der dGPU. Dafür ist ein Neustart nötig. Jetzt neu starten?":
        "Ultimate connects the screen directly to the dGPU. A restart is required. Restart now?",
    "Ultimativ ausschalten? Dafür ist ein Neustart nötig. Jetzt neu starten?":
        "Turn off Ultimate? A restart is required. Restart now?",
    "Eco konnte nicht eingeschaltet werden. Schließe Programme, die die dGPU nutzen (Spiele, Browser mit Hardwarebeschleunigung, Videobearbeitung), und versuche es erneut.":
        "Eco could not be turned on. Close programs that use the dGPU (games, browsers with hardware acceleration, video editors) and try again.",
    "Wechseln …": "Switching …",
    "Neustart nötig": "Restart required",
    # Fans window
    "Lüfter und Leistung": "Fans and Power",
    "Modus": "Mode",
    "CPU-Lüfter": "CPU fan",
    "GPU-Lüfter": "GPU fan",
    "Mittlerer Lüfter": "Mid fan",
    "Eigene Lüfterkurven anwenden": "Apply custom fan curves",
    "Eigene Leistungsgrenzen anwenden": "Apply custom power limits",
    "Dauerleistung (PL1/SPL): {value}W": "Sustained power (PL1/SPL): {value}W",
    "Kurzzeitleistung (PL2/sPPT): {value}W": "Boost power (PL2/sPPT): {value}W",
    "CPU-Grenze bei GPU-Last: {value}W": "CPU limit under GPU load: {value}W",
    "Dynamic Boost: {value}W": "Dynamic Boost: {value}W",
    "Temperaturgrenze: {value}°C": "Temperature limit: {value}°C",
    "CPU-Boost": "CPU boost",
    "Windows-Energiemodus": "Windows power mode",
    "Werkskurven": "Factory curves",
    "Zurücksetzen": "Reset",
    "Anwenden": "Apply",
    "Ab 85 °C läuft jeder Lüfter mit mindestens 20 % (Schutz).":
        "From 85 °C every fan runs at least at 20 % (protection).",
    "Diese Funktion unterstützt dein Laptop nicht.": "Your laptop does not support this feature.",
    "Höchstleistung": "Best performance",
    "Energiesparen": "Best power efficiency",
    "Deaktiviert": "Disabled",
    "Aktiviert": "Enabled",
    "Aggressiv": "Aggressive",
    "Effizient aktiviert": "Efficient enabled",
    "Effizient aggressiv": "Efficient aggressive",
    # Updates / about
    "Avocontrol {version} ist verfügbar. Jetzt herunterladen?": "Avocontrol {version} is available. Download it now?",
    "Avocontrol ist aktuell ({version}).": "Avocontrol is up to date ({version}).",
    "GitHub ist nicht erreichbar.": "GitHub cannot be reached.",
    "Diese Version überspringen": "Skip this version",
    "Automatisch nach Updates suchen": "Check for updates automatically",
    "Inoffizielle Steuerung für ASUS-Laptops unter Windows. Vorbild: G-Helper von seerge (GPL-3.0).":
        "Unofficial control center for ASUS laptops on Windows. Modelled on G-Helper by seerge (GPL-3.0).",
    "Modell: {model}": "Model: {model}",
    "BIOS: {bios}": "BIOS: {bios}",
    "Avocontrol läuft weiter im Infobereich der Taskleiste.": "Avocontrol keeps running in the notification area.",
}
