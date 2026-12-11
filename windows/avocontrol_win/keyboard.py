"""Tastaturbeleuchtung und Slash Lighting über USB-HID (ASUS 0B05).

Gleiche Nachrichten wie die Linux-Ausgabe (helper/avocontrol-helper: Aura, Slash) bzw.
G-Helper (USB/Aura.cs, AsusHid.cs, AnimeMatrix/SlashDevice.cs):
- Helligkeit: Feature-Report 0x5A  ``5A BA C5 C4 <0..3>``
- Farbe/Modus: Report 0x5D  ``B3`` (AuraMessage) → ``B5`` (SET) → ``B4`` (APPLY)
- Energiezustände: Report 0x5D ``BD 01 <keyb> <bar> <lid> <rear> FF``
- Slash: Feature-Report 0x5D mit 128 Byte auf dem Slash-Gerät (GU606 = 35 LEDs)

Unter Windows meldet jede HID-Collection eigene Report-Längen; das passende Gerät wird
über HidP_GetCaps gefunden (Slash/Aura: 128-Byte-Reports, Tastatur-Eingabe: 63 Byte).
"""
import sys
import threading

ASUS_VID = 0x0B05
SLASH_PID = 0x19B6
INPUT_ID = 0x5A
AURA_ID = 0x5D
INIT = b"ASUS Tech.Inc."

AURA_MODES = {"Statisch": 0, "Atmend": 1, "Farbzyklus": 2, "Stroboskop": 10}
LEVELS = {"off": 0, "low": 1, "med": 2, "high": 3}
SPEED_NORMAL = 0xEB

SLASH_LEN = 128
SLASH_BRIGHTNESS = {"Aus": 0, "Dunkel": 85, "Mittel": 170, "Hell": 255}
SLASH_MODES = ["Bounce", "Slash", "Loading", "Bit Stream", "Transmission", "Flow", "Flux", "Phantom",
               "Spectrum", "Hazard", "Interfacing", "Ramp", "Game Over", "Start", "Buzzer", "Static",
               "Ladezustand", "Audio Visualisierung", "Dark"]
SLASH_CODES = {"Static": 0x06, "Bounce": 0x10, "Slash": 0x12, "Loading": 0x13, "Bit Stream": 0x1D,
               "Transmission": 0x1A, "Flow": 0x19, "Flux": 0x25, "Phantom": 0x24, "Spectrum": 0x26,
               "Hazard": 0x32, "Interfacing": 0x33, "Ramp": 0x34, "Game Over": 0x42, "Start": 0x43,
               "Buzzer": 0x44}

try:
    import hid    # Paket "hidapi"
except ImportError:      # pragma: no cover – auf Entwicklungsrechnern optional
    hid = None


# --------------------------------------------------------------------------- Nachrichten
def aura_message(mode, color):
    r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    msg = bytearray(17)
    msg[0], msg[1], msg[2], msg[3] = AURA_ID, 0xB3, 0x00, AURA_MODES.get(mode, 0)
    msg[4:7] = bytes((r, g, b))
    msg[7] = SPEED_NORMAL
    msg[9] = 0x01 if AURA_MODES.get(mode) == 1 else 0x00
    msg[10:13] = bytes((r, g, b))
    return bytes(msg)


MESSAGE_SET = bytes((AURA_ID, 0xB5, 0, 0, 0))
MESSAGE_APPLY = bytes((AURA_ID, 0xB4))


def brightness_message(level):
    return bytes((INPUT_ID, 0xBA, 0xC5, 0xC4, LEVELS.get(level, 3)))


def power_message(power):
    """Aura.cs AuraPowerMessage: Bit 0 Start, 1 Aktiv, 2 Standby, 3 Herunterfahren (Tastatur)."""
    keyb = 0
    for bit, key in enumerate(("boot", "awake", "sleep", "shutdown")):
        if power.get(key):
            keyb |= 1 << bit
    bar = keyb                       # Lichtleiste folgt der Tastatur (wie G-Helper ohne eigene Einstellung)
    return bytes((AURA_ID, 0xBD, 0x01, keyb, bar, 0, 0, 0xFF))


def _pad(data, length):
    data = bytes(data)
    return data + bytes(max(0, length - len(data))) if length else data


# --------------------------------------------------------------------------- Report-Längen (Windows)
def report_lengths(path):
    """→ (input, output, feature) Bytes inklusive Report-ID, oder None."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class CAPS(ctypes.Structure):
        _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                    ("InputReportByteLength", ctypes.c_ushort), ("OutputReportByteLength", ctypes.c_ushort),
                    ("FeatureReportByteLength", ctypes.c_ushort), ("Reserved", ctypes.c_ushort * 17),
                    ("Rest", ctypes.c_ushort * 10)]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    hdll = ctypes.WinDLL("hid")
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    p = path.decode() if isinstance(path, bytes) else path
    h = k32.CreateFileW(p, 0, 3, None, 3, 0, None)
    if h in (None, 0, ctypes.c_void_p(-1).value):
        return None
    pp = ctypes.c_void_p()
    try:
        if not hdll.HidD_GetPreparsedData(wintypes.HANDLE(h), ctypes.byref(pp)):
            return None
        caps = CAPS()
        hdll.HidP_GetCaps(pp, ctypes.byref(caps))
        hdll.HidD_FreePreparsedData(pp)
        return caps.InputReportByteLength, caps.OutputReportByteLength, caps.FeatureReportByteLength
    finally:
        k32.CloseHandle(wintypes.HANDLE(h))


class HidDevices:
    """Findet die ASUS-Collections einmal und merkt sie sich."""

    def __init__(self):
        self._found = None

    def _scan(self):
        found = {"input": [], "aura": [], "slash": []}
        if hid is None:
            return found
        try:
            devices = hid.enumerate(ASUS_VID, 0)
        except (OSError, ValueError):
            return found
        for d in devices:
            if d.get("usage_page") != 0xFF31:
                continue
            lengths = report_lengths(d["path"])
            if lengths is None:           # andere Systeme: nach Usage einordnen
                lengths = (0, SLASH_LEN, SLASH_LEN) if d.get("usage") == 0x79 else (0, 0, 64)
            _inp, out, feat = lengths
            entry = (d["path"], out, feat, d.get("product_id"))
            if feat >= SLASH_LEN or out >= SLASH_LEN:
                found["aura"].append(entry)
                if d.get("product_id") == SLASH_PID and feat >= SLASH_LEN:
                    found["slash"].append(entry)
            elif feat:
                found["input"].append(entry)
        return found

    def get(self, kind):
        if self._found is None:
            self._found = self._scan()
        return self._found[kind]

    def rescan(self):
        self._found = None


def _send(entries, reports, feature=True):
    sent = False
    for path, out_len, feat_len, _pid in entries:
        dev = hid.device()
        try:
            dev.open_path(path)
            for report in reports:
                if feature and feat_len:
                    ok = dev.send_feature_report(_pad(report, feat_len)) >= 0
                else:
                    ok = False
                if not ok and out_len:
                    ok = dev.write(_pad(report, out_len)) >= 0
                sent |= ok
        except (OSError, ValueError):
            continue
        finally:
            try:
                dev.close()
            except (OSError, ValueError):
                pass
    return sent


class Keyboard:
    def __init__(self, acpi):
        self.acpi = acpi
        self.devices = HidDevices()
        self._lock = threading.Lock()
        self._initialised = False

    def available(self):
        return bool(self.devices.get("aura") or self.devices.get("input"))

    def rgb(self):
        return bool(self.devices.get("aura"))

    def _init(self):
        if not self._initialised:
            _send(self.devices.get("input"), [bytes((INPUT_ID,)) + INIT])
            _send(self.devices.get("aura"), [bytes((AURA_ID,)) + INIT])
            self._initialised = True

    def apply(self, mode, color, brightness=None):
        with self._lock:
            if brightness is not None:
                level = LEVELS.get(brightness, 3)
                if self.acpi.connected:
                    self.acpi.set_kbd_brightness(level)
            if hid is None:
                return False
            self._init()
            ok = True
            if brightness is not None:
                ok = _send(self.devices.get("input"), [brightness_message(brightness)])
            ok &= _send(self.devices.get("aura"), [aura_message(mode, color), MESSAGE_SET, MESSAGE_APPLY],
                        feature=False)
            return ok

    def set_power(self, power):
        with self._lock:
            if hid is None:
                return False
            self._init()
            return _send(self.devices.get("aura"), [power_message(power)], feature=False)


# --------------------------------------------------------------------------- Slash
class Slash:
    """Port von SlashDevice.cs (wie op_slash im Linux-Helfer)."""

    def __init__(self, devices, long=True):
        self.devices = devices
        self.length = 35 if long else 7
        self._lock = threading.Lock()
        self._dev = None

    def supported(self):
        return hid is not None and bool(self.devices.get("slash"))

    # --- Transport ---------------------------------------------------------
    def _open(self):
        path = self.devices.get("slash")[0][0]
        self._dev = hid.device()
        self._dev.open_path(path)

    def _close(self):
        try:
            self._dev.close()
        except (OSError, ValueError, AttributeError):
            pass
        self._dev = None

    def _packet(self, cmd):
        buf = bytearray(SLASH_LEN)
        buf[0] = AURA_ID
        buf[1:1 + len(cmd)] = bytes(cmd)
        return buf

    def set(self, cmd):
        self._dev.send_feature_report(bytes(self._packet(cmd)))

    def set_raw(self, buf):
        self._dev.send_feature_report(bytes(buf))

    def get(self, cmd):
        self.set(cmd)
        data = self._dev.get_feature_report(AURA_ID, SLASH_LEN)
        buf = bytearray(SLASH_LEN)
        buf[:len(data)] = bytes(data)[:SLASH_LEN]
        return buf

    # --- SlashDevice.cs ----------------------------------------------------
    def wake_up(self):
        self.set(INIT)
        self.set([0xC2])
        self.set([0xD1, 0x01, 0x00, 0x01])

    def init(self):
        self.set([0xD7, 0x00, 0x00, 0x01, 0xAC])
        self.set([0xD2, 0x02, 0x01, 0x08, 0xAB])

    def set_enabled(self, status):
        self.set([0xD8, 0x02, 0x00, 0x01, 0x00 if status else 0x80])

    def save(self):
        self.set([0xD4, 0x00, 0x00, 0x01, 0xAB])

    def set_mode(self, code):
        cmd = [0xD2, 0x03, 0x00, 0x0C]
        try:
            pool = self.get(cmd)
        except (OSError, ValueError):
            pool = None
        if pool is not None and pool[5] == 0x01:
            pool[1], pool[2], pool[6] = 0xD3, 0x04, code
            self.set_raw(pool)
        else:
            self.set([0xD3, 0x04, 0x00, 0x0C, 0x01, code, 0x02, 0x42, 0x03, 0x13, 0x04, 0x11,
                      0x05, 0x12, 0x06, 0x13])

    def set_options(self, status, brightness, interval):
        b = int(brightness * 85.333) & 0xFF
        self.set([0xD3, 0x03, 0x01, 0x08, 0xAB, 0xFF, 0x01, 0x01 if status else 0x00, 0x06, b, 0xFF, interval])

    def set_custom(self, data):
        self.set([0xD2, 0x02, 0x01, 0x08, 0xAC])
        self.set([0xD3, 0x03, 0x01, 0x08, 0xAC, 0xFF, 0xFF, 0x01, 0x05, 0xFF, 0xFF])
        self.set([0xD4, 0x00, 0x00, 0x01, 0xAC])
        self.set([0xD3, 0x00, 0x00, self.length] + list(data[:self.length]))

    def percentage_pattern(self, brightness, percentage):
        n = self.length
        step = 100.0 / n
        bracket = int(percentage // step)
        full = int(brightness * 85.333) & 0xFF
        if bracket >= n:
            return [full] * n
        pat = [0] * n
        for i in range(n - 1, n - 1 - bracket, -1):
            pat[i] = full
        pat[n - 1 - bracket] = int(((percentage % step) * brightness * 85.333) / step) & 0xFF
        return pat

    def get_record(self, region):
        rec = self.get([0xD2, 0x02, 0x01, 0x08, region])
        if not any(rec[6:12]):
            return None
        return rec

    def set_flag(self, region, status):
        rec = self.get_record(region)
        if rec is None:
            return
        rec[1], rec[2], rec[8] = 0xD3, 0x03, 0x01 if status else 0x00
        self.set_raw(rec)

    def set_lighting_on_battery(self, status):
        self.set([0xD8, 0x01, 0x00, 0x01, 0x00 if status else 0x80])

    def set_lighting_on_lid_close(self, status):
        self.set([0xD8, 0x00, 0x00, 0x02, 0xA5, 0x00 if status else 0x80])

    # --- wie op_slash ------------------------------------------------------
    def apply(self, mode, brightness_label, interval=0, wake=False, battery=None, options=None):
        if not self.supported():
            return False
        brightness = list(SLASH_BRIGHTNESS).index(brightness_label) if brightness_label in SLASH_BRIGHTNESS else 0
        interval = max(0, min(5, int(interval)))
        with self._lock:
            try:
                self._open()
                if wake:
                    self.wake_up()
                if brightness == 0:
                    self.set_enabled(False)
                else:
                    self.set_enabled(True)
                    if mode == "Dark":
                        self.init()
                        self.set_flag(0xAB, False)
                    elif mode == "Ladezustand":
                        pct = max(0.0, min(100.0, float(battery if battery is not None else 100)))
                        self.set_custom(self.percentage_pattern(brightness, pct))
                    else:
                        self.init()
                        self.set_mode(SLASH_CODES.get(mode, SLASH_CODES["Static"]))
                        self.set_options(True, brightness, interval)
                        self.save()
                if options:
                    self.set_lighting_on_battery(not options.get("off_on_battery"))
                    self.set_lighting_on_lid_close(not options.get("off_on_lid"))
                    self.set_flag(0xA0, bool(options.get("show_on_boot")))
                    self.set_flag(0xA4, bool(options.get("show_on_boot")))
                    self.set_flag(0xA1, bool(options.get("show_on_sleep")))
                    self.set_flag(0xA2, bool(options.get("battery_warning")))
                return True
            except (OSError, ValueError, IndexError):
                return False
            finally:
                self._close()
