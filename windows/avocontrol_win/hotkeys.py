"""ASUS-Sondertasten unter Windows.

Die Tasten (ROG/M4, Fn+F5, Fn+Esc …) meldet der ATKACPI-Treiber als WMI-Ereignis
``AsusAtkWmiEvent`` (root\\wmi) mit einem Code – wie G-Helper (InputDispatcher.cs).
Die Copilot-Taste sendet Win+Shift+F23 und wird nur dann abgefangen, wenn ihr in Avocontrol
eine Aktion zugewiesen ist. Die Namen der Tasten sind dieselben wie in der Linux-Ausgabe,
damit Belegungen und das Extra-Fenster gleich bleiben.
"""
import logging
import threading

log = logging.getLogger("avocontrol")

# ATK-Code → Tastenname (Linux evdev-Namen)
ATK_KEYS = {
    56: "KEY_PROG3",      # ROG-/M4-Taste
    174: "KEY_FN_F5",     # Fn+F5 (Lüfter/Leistung)
    124: "KEY_PROG1",     # M3 / Mikrofon (ältere Modelle)
    179: "KEY_PROG4",     # Fn+F4 (Aura)
}
ATK_FN_LOCK = 78          # Fn+Esc
VK_F23 = 0x86
MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x0004, 0x0008, 0x4000


def key_for_code(code):
    return ATK_KEYS.get(code, f"ATK_{code}")


class Hotkeys:
    """Ruft ``on_key(name)`` im Qt-Thread auf (über ``post``)."""

    def __init__(self, keybinds, on_key, post, on_fn_lock=None):
        self.keybinds = keybinds          # Funktion → aktuelle Belegungen
        self.on_key = on_key
        self.post = post
        self.on_fn_lock = on_fn_lock
        self.available = False
        self.error = None
        self._learn = None
        self._copilot_thread = None
        self._copilot_tid = None
        try:
            import pythoncom  # noqa: F401
            import win32com.client  # noqa: F401
            self.available = True
        except ImportError:
            self.error = "pywin32 missing"
            return
        threading.Thread(target=self._wmi_loop, name="avocontrol-keys", daemon=True).start()
        self.sync_copilot()

    # ------------------------------------------------------------------ WMI
    def _wmi_loop(self):
        import time

        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        while True:                        # nie aufgeben: nach Standby/Treiberneustart neu verbinden
            try:
                wmi = win32com.client.GetObject(r"winmgmts:root\wmi")
                watcher = wmi.ExecNotificationQuery("SELECT * FROM AsusAtkWmiEvent")
                log.info("hotkeys: listening for AsusAtkWmiEvent")
                while True:
                    try:
                        ev = watcher.NextEvent(5000)
                    except pythoncom.com_error as e:
                        if e.args and e.args[0] == -2147209215:      # WBEM_S_TIMEDOUT
                            continue
                        if "0x80043001" in str(e) or "Zeit" in str(e) or "timed out" in str(e).lower():
                            continue
                        raise
                    code = int(ev.Properties_("EventID").Value)
                    self.post(lambda c=code: self._dispatch(c))
            except Exception as e:      # noqa: BLE001 – Treiber fehlt oder WMI neu gestartet
                self.error = str(e)
                log.info("hotkeys: %s – retry in 10 s", e)
                time.sleep(10)

    def _dispatch(self, code):
        name = key_for_code(code)
        if self._learn is not None:
            cb, self._learn = self._learn, None
            cb(name)
            return
        if code == ATK_FN_LOCK and self.on_fn_lock:
            self.on_fn_lock()
            return
        if name in self.keybinds():
            self.on_key(name)

    def learn(self, cb):
        """Nächste Sondertaste nicht ausführen, sondern ihren Namen an cb geben."""
        self._learn = cb

    # ------------------------------------------------------------------ Copilot (Win+Shift+F23)
    def sync_copilot(self):
        want = self.keybinds().get("KEY_F23", {}).get("action", "none") != "none"
        running = self._copilot_thread is not None
        if want and not running:
            self._copilot_thread = threading.Thread(target=self._copilot_loop, name="avocontrol-copilot",
                                                    daemon=True)
            self._copilot_thread.start()
        elif not want and running:
            import ctypes
            if self._copilot_tid:
                ctypes.windll.user32.PostThreadMessageW(self._copilot_tid, 0x0012, 0, 0)   # WM_QUIT
            self._copilot_thread = None

    def _copilot_loop(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        self._copilot_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, 1, MOD_WIN | MOD_SHIFT | MOD_NOREPEAT, VK_F23):
            log.info("hotkeys: Copilot key already taken")
            self._copilot_thread = None
            return
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:          # WM_HOTKEY
                    self.post(lambda: self._dispatch_name("KEY_F23"))
        finally:
            user32.UnregisterHotKey(None, 1)

    def _dispatch_name(self, name):
        if self._learn is not None:
            cb, self._learn = self._learn, None
            cb(name)
        else:
            self.on_key(name)
