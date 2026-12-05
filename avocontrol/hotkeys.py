"""
Hotkey-Listener (evdev, nur lesend – kein exklusives Greifen der Tastatur).

Überwacht das Gerät "Asus WMI hotkeys" (ROG-/Armoury-Taste, M4, Fn+F5 …) und
für die Copilot-Taste (KEY_F23) die interne Tastatur. Ausgelöst wird nur bei
Codes, die in der Tastenbelegung konfiguriert sind (oder im Lernmodus).
"""
import select
import threading
import time

from . import hardware as hw
from .i18n import _

try:
    import evdev
    from evdev import ecodes
except ImportError:  # python3-evdev nicht installiert
    evdev = None

HOTKEY_DEVICES = ("Asus WMI hotkeys",)
KEYBOARD_DEVICES = ("AT Raw Set 2 keyboard", "AT Translated Set 2 keyboard")
RESCAN_S = 5


class Hotkeys:
    def __init__(self, get_bindings, on_key):
        self.get_bindings = get_bindings     # → dict KEY_NAME → binding
        self.on_key = on_key                 # (key_name) im GTK-Thread
        self.learn_cb = None
        self.devices = []
        self.available = evdev is not None
        self.error = None if self.available else _("python3-evdev nicht installiert")
        if self.available:
            threading.Thread(target=self._loop, daemon=True).start()

    def learn(self, cb):
        """Nächste Taste des Hotkey-Geräts an cb(key_name) liefern."""
        self.learn_cb = cb

    def _open(self, known=()):
        """Hotkey- und Tastaturgeräte öffnen, die noch nicht offen sind (Pfade in known)."""
        devs = []
        for path in evdev.list_devices():
            if path in known:
                continue
            try:
                d = evdev.InputDevice(path)
            except OSError:
                continue
            if d.name in HOTKEY_DEVICES:
                devs.append((d, False))
            elif d.name in KEYBOARD_DEVICES:
                devs.append((d, True))   # nur für Copilot/F23 & konfigurierte Codes
            else:
                d.close()
        return devs

    def _loop(self):
        """Läuft für immer. Fehlt ein Gerät (beim frühen Autostart noch nicht freigegeben,
        nach dem Standby neu angelegt), wird alle RESCAN_S Sekunden erneut gesucht –
        früher endete der Listener dann und die Tasten gingen bis zum App-Neustart nicht."""
        fds = {}
        while True:
            have_hotkey = any(not kb for _d, kb in fds.values())
            have_kbd = any(kb for _d, kb in fds.values())
            if not (have_hotkey and have_kbd):
                known = {d.path for d, _kb in fds.values()}
                for d, kb in self._open(known):
                    fds[d.fd] = (d, kb)
                have_hotkey = any(not kb for _d, kb in fds.values())
                self.error = None if have_hotkey else _(
                    "Hotkey-Gerät nicht lesbar (Gruppe 'input' oder udev-Regel fehlt)")
                self.devices = list(fds.values())
            if not fds:
                time.sleep(RESCAN_S)
                continue
            try:
                ready = select.select(list(fds), [], [], RESCAN_S)[0]
            except (OSError, ValueError):
                for d, _kb in fds.values():
                    d.close()
                fds = {}
                continue
            for fd in ready:
                dev, is_kbd = fds[fd]
                try:
                    events = list(dev.read())
                except OSError:          # Gerät verschwunden (Standby, USB neu verbunden)
                    fds.pop(fd, None)
                    dev.close()
                    continue
                for ev in events:
                    if ev.type != ecodes.EV_KEY or ev.value != 1:
                        continue
                    name = ecodes.KEY.get(ev.code)
                    if isinstance(name, list):
                        name = name[0]
                    if not name:
                        continue
                    if self.learn_cb and not is_kbd:
                        cb, self.learn_cb = self.learn_cb, None
                        hw.idle_once(cb, name)
                        continue
                    binding = self.get_bindings().get(name)
                    if not binding or binding.get("action", "none") == "none":
                        continue
                    if is_kbd and name != "KEY_F23":
                        continue
                    hw.idle_once(self.on_key, name)
