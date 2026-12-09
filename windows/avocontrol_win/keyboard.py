"""Keyboard lighting: ASUS Aura over USB HID (ROG/Zephyrus) and ACPI brightness (TUF).

Report format as in G-Helper (USB/Aura.cs, USB/AsusHid.cs) and the Linux hid-asus driver:
0x5A = keyboard input device (brightness), 0x5D = Aura lighting (mode/colour).
"""
import threading

ASUS_VID = 0x0B05
VENDOR_USAGE_PAGE = 0xFF31
INPUT_ID = 0x5A
AURA_ID = 0x5D
INIT = b"ASUS Tech.Inc."

AURA_MODES = {"Statisch": 0, "Atmend": 1, "Farbzyklus": 2, "Stroboskop": 10}
LEVELS = {"off": 0, "low": 1, "medium": 2, "high": 3}
SPEED_NORMAL = 0xEB

try:
    import hid    # package "hidapi"
except ImportError:      # pragma: no cover – optional on development machines
    hid = None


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


class Keyboard:
    def __init__(self, acpi):
        self.acpi = acpi
        self._lock = threading.Lock()
        self._initialised = False

    def devices(self):
        if hid is None:
            return []
        try:
            found = hid.enumerate(ASUS_VID, 0)
        except (OSError, ValueError):
            return []
        return [d for d in found if d.get("usage_page") == VENDOR_USAGE_PAGE]

    def available(self):
        return bool(self.devices())

    def _send(self, reports):
        sent = False
        for info in self.devices():
            dev = hid.device()
            try:
                dev.open_path(info["path"])
                for report in reports:
                    # hidapi pads short reports to the device's report length on Windows
                    data = bytes(report)
                    if dev.send_feature_report(data) < 0:
                        dev.write(data)
                sent = True
            except (OSError, ValueError):
                continue
            finally:
                try:
                    dev.close()
                except (OSError, ValueError):
                    pass
        return sent

    def _init(self):
        if not self._initialised:
            self._send([bytes((INPUT_ID,)) + INIT, bytes((AURA_ID,)) + INIT])
            self._initialised = True

    def apply(self, mode, color, brightness):
        with self._lock:
            level = LEVELS.get(brightness, 3)
            if self.acpi.connected:
                self.acpi.set_kbd_brightness(level)
            if hid is None:
                return False
            self._init()
            ok = self._send([brightness_message(brightness)])
            if level > 0:
                ok |= self._send([aura_message(mode, color), MESSAGE_SET, MESSAGE_APPLY])
            return ok
