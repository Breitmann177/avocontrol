"""Windows system functions: model, power, refresh rate, autostart.

Everything here is a no-op or returns a neutral value on other systems, so the rest of the
app (and the unit tests) can import it anywhere.
"""
import ctypes
import os
import subprocess
import sys
import uuid

WINDOWS = sys.platform == "win32"
NO_WINDOW = 0x08000000      # CREATE_NO_WINDOW

# --------------------------------------------------------------------------- model / BIOS

_bios_cache = None


def _bios_values():
    global _bios_cache
    if _bios_cache is None:
        _bios_cache = {}
        if WINDOWS:
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as key:
                    for name in ("BaseBoardProduct", "SystemProductName", "SystemFamily", "BIOSVersion",
                                 "SystemManufacturer"):
                        try:
                            _bios_cache[name] = str(winreg.QueryValueEx(key, name)[0]).strip()
                        except OSError:
                            pass
            except OSError:
                pass
    return _bios_cache


def board_name():
    return _bios_values().get("BaseBoardProduct", "")


def model_name():
    v = _bios_values()
    return v.get("SystemProductName") or v.get("SystemFamily") or ""


def bios_version():
    return _bios_values().get("BIOSVersion", "")


def is_asus():
    return "ASUS" in _bios_values().get("SystemManufacturer", "").upper()


# --------------------------------------------------------------------------- power status

class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_uint8), ("BatteryFlag", ctypes.c_uint8),
                ("BatteryLifePercent", ctypes.c_uint8), ("SystemStatusFlag", ctypes.c_uint8),
                ("BatteryLifeTime", ctypes.c_uint32), ("BatteryFullLifeTime", ctypes.c_uint32)]


def power_status():
    """→ (on_ac: bool | None, battery_percent: int | None)."""
    if not WINDOWS:
        return True, 80
    st = _SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
        return None, None
    ac = {0: False, 1: True}.get(st.ACLineStatus)
    pct = st.BatteryLifePercent if st.BatteryLifePercent <= 100 else None
    return ac, pct


# --------------------------------------------------------------------------- power plans

class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_uint8 * 8)]

    @classmethod
    def from_string(cls, text):
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)

    def __str__(self):
        return str(uuid.UUID(bytes_le=bytes(self)))


# Windows 10/11 power mode slider (power overlay schemes), as in G-Helper's PowerNative.cs
OVERLAYS = {
    "Power Saver": "961cc777-2547-4f9d-8174-7d86181b8a7a",
    "Balanced": "00000000-0000-0000-0000-000000000000",
    "Performance": "ded574b5-45a0-4f42-8737-46345c09c238",
}
GUID_PROCESSOR = "54533251-82be-4824-96c1-47b60b740d00"
GUID_BOOST_MODE = "be337238-0d82-4146-a960-4f3749d470c7"
BOOST_VALUES = {"Disabled": 0, "Enabled": 1, "Aggressive": 2, "Efficient Enabled": 3,
                "Efficient Aggressive": 4}


def set_power_mode(name):
    if not WINDOWS or name not in OVERLAYS:
        return False
    fn = ctypes.windll.powrprof.PowerSetActiveOverlayScheme
    fn.argtypes = [GUID]
    fn.restype = ctypes.c_uint32
    return fn(GUID.from_string(OVERLAYS[name])) == 0


def _active_scheme():
    ptr = ctypes.c_void_p()
    if ctypes.windll.powrprof.PowerGetActiveScheme(None, ctypes.byref(ptr)) != 0 or not ptr.value:
        return None
    scheme = GUID.from_buffer_copy(ctypes.string_at(ptr.value, ctypes.sizeof(GUID)))
    ctypes.windll.kernel32.LocalFree(ptr)
    return scheme


def set_cpu_boost(name):
    """Processor performance boost mode of the active power plan (AC and battery)."""
    if not WINDOWS or name not in BOOST_VALUES:
        return False
    scheme = _active_scheme()
    if scheme is None:
        return False
    pp = ctypes.windll.powrprof
    sub, setting = GUID.from_string(GUID_PROCESSOR), GUID.from_string(GUID_BOOST_MODE)
    value = ctypes.c_uint32(BOOST_VALUES[name])
    ok = pp.PowerWriteACValueIndex(None, ctypes.byref(scheme), ctypes.byref(sub), ctypes.byref(setting), value) == 0
    ok &= pp.PowerWriteDCValueIndex(None, ctypes.byref(scheme), ctypes.byref(sub), ctypes.byref(setting), value) == 0
    pp.PowerSetActiveScheme(None, ctypes.byref(scheme))
    return ok


# --------------------------------------------------------------------------- display

class DEVMODEW(ctypes.Structure):
    # Portable field types (c_wchar is 4 bytes on Linux); the layout is the 220-byte DEVMODEW.
    _fields_ = [
        ("dmDeviceName", ctypes.c_uint16 * 32), ("dmSpecVersion", ctypes.c_uint16),
        ("dmDriverVersion", ctypes.c_uint16), ("dmSize", ctypes.c_uint16), ("dmDriverExtra", ctypes.c_uint16),
        ("dmFields", ctypes.c_uint32), ("dmPositionX", ctypes.c_int32), ("dmPositionY", ctypes.c_int32),
        ("dmDisplayOrientation", ctypes.c_uint32), ("dmDisplayFixedOutput", ctypes.c_uint32),
        ("dmColor", ctypes.c_int16), ("dmDuplex", ctypes.c_int16), ("dmYResolution", ctypes.c_int16),
        ("dmTTOption", ctypes.c_int16), ("dmCollate", ctypes.c_int16), ("dmFormName", ctypes.c_uint16 * 32),
        ("dmLogPixels", ctypes.c_uint16), ("dmBitsPerPel", ctypes.c_uint32), ("dmPelsWidth", ctypes.c_uint32),
        ("dmPelsHeight", ctypes.c_uint32), ("dmDisplayFlags", ctypes.c_uint32),
        ("dmDisplayFrequency", ctypes.c_uint32), ("dmICMMethod", ctypes.c_uint32),
        ("dmICMIntent", ctypes.c_uint32), ("dmMediaType", ctypes.c_uint32), ("dmDitherType", ctypes.c_uint32),
        ("dmReserved1", ctypes.c_uint32), ("dmReserved2", ctypes.c_uint32), ("dmPanningWidth", ctypes.c_uint32),
        ("dmPanningHeight", ctypes.c_uint32),
    ]


ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
DM_DISPLAYFREQUENCY = 0x00400000
CDS_UPDATEREGISTRY = 0x01
QDC_ONLY_ACTIVE_PATHS = 0x02
PATH_SIZE, MODE_SIZE = 72, 64
INTERNAL_TECH = {0x80000000, 6, 11, 13}     # internal, LVDS, DisplayPort embedded, UDI embedded


def _user32():
    u = ctypes.windll.user32
    u.EnumDisplaySettingsW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(DEVMODEW)]
    u.ChangeDisplaySettingsExW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(DEVMODEW), ctypes.c_void_p,
                                           ctypes.c_uint32, ctypes.c_void_p]
    u.ChangeDisplaySettingsExW.restype = ctypes.c_int32
    return u


def internal_display():
    """GDI name (\\\\.\\DISPLAYn) of the laptop panel, or None if it is off or not found."""
    if not WINDOWS:
        return None
    u = ctypes.windll.user32
    n_paths, n_modes = ctypes.c_uint32(), ctypes.c_uint32()
    if u.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), ctypes.byref(n_modes)) != 0:
        return None
    paths = ctypes.create_string_buffer(PATH_SIZE * max(1, n_paths.value))
    modes = ctypes.create_string_buffer(MODE_SIZE * max(1, n_modes.value))
    if u.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), paths, ctypes.byref(n_modes),
                            modes, None) != 0:
        return None
    raw = paths.raw
    for i in range(n_paths.value):
        p = raw[i * PATH_SIZE:(i + 1) * PATH_SIZE]
        tech = int.from_bytes(p[36:40], "little")
        if tech not in INTERNAL_TECH:
            continue
        req = ctypes.create_string_buffer(84)
        req[0:4] = (1).to_bytes(4, "little")             # DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME
        req[4:8] = (84).to_bytes(4, "little")
        req[8:16] = p[0:8]                               # source adapter LUID
        req[16:20] = p[8:12]                             # source id
        if u.DisplayConfigGetDeviceInfo(req) != 0:
            continue
        name = req.raw[20:84].decode("utf-16-le").split("\0", 1)[0]
        return name or None
    return None


def _devmode():
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    return dm


def refresh_rates(display):
    """→ (current, sorted list of rates at the current resolution)."""
    if not WINDOWS:
        return 240, [60, 240]
    u = _user32()
    cur = _devmode()
    if not u.EnumDisplaySettingsW(display, ENUM_CURRENT_SETTINGS, ctypes.byref(cur)):
        return None, []
    rates, i = set(), 0
    dm = _devmode()
    while u.EnumDisplaySettingsW(display, i, ctypes.byref(dm)):
        if dm.dmPelsWidth == cur.dmPelsWidth and dm.dmPelsHeight == cur.dmPelsHeight and dm.dmDisplayFrequency > 1:
            rates.add(dm.dmDisplayFrequency)
        i += 1
    return cur.dmDisplayFrequency, sorted(rates)


def set_refresh_rate(display, hz):
    if not WINDOWS:
        return True
    u = _user32()
    dm = _devmode()
    if not u.EnumDisplaySettingsW(display, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
        return False
    if dm.dmDisplayFrequency == hz:
        return True
    dm.dmDisplayFrequency = hz
    dm.dmFields = DM_DISPLAYFREQUENCY
    return u.ChangeDisplaySettingsExW(display, ctypes.byref(dm), None, CDS_UPDATEREGISTRY, None) == 0


# --------------------------------------------------------------------------- autostart

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Avocontrol"


def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --hidden'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return f'"{pyw if os.path.exists(pyw) else exe}" -m avocontrol_win --hidden'


def autostart_enabled():
    if not WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled):
    if not WINDOWS:
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, RUN_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


# --------------------------------------------------------------------------- misc

def running_processes():
    if not WINDOWS:
        return set()
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             timeout=10, creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {line.split('","', 1)[0].strip('"').lower() for line in out.splitlines() if line}


def armoury_crate_running():
    names = running_processes()
    return any(n in names for n in ("armourycrate.exe", "armourycrate.service.exe"))


def reboot():
    if WINDOWS:
        subprocess.Popen(["shutdown", "/r", "/t", "1"], creationflags=NO_WINDOW)


def open_url(url):
    if WINDOWS:
        os.startfile(url)      # noqa: S606 – opens the default browser
    else:
        subprocess.Popen(["xdg-open", url])
