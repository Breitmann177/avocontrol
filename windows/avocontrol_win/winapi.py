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


def internal_panel():
    """→ {"name": GDI-Name des Panels (DISPLAYn), "luid": (low, high), "source": id}, oder None."""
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
        name = req.raw[20:84].decode("utf-16-le").split(chr(0), 1)[0]
        if name:
            return {"name": name, "luid": (int.from_bytes(p[0:4], "little"), int.from_bytes(p[4:8], "little", signed=True)),
                    "source": int.from_bytes(p[8:12], "little")}
    return None


def internal_display():
    """GDI-Name des Laptop-Panels, oder None, wenn es aus ist oder nicht gefunden wird."""
    panel = internal_panel()
    return panel["name"] if panel else None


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
        # CreateKeyEx legt „…\Run“ an, falls es (z. B. bei einem neuen Benutzerkonto) noch fehlt
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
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



def open_url(url):
    if WINDOWS:
        os.startfile(url)      # noqa: S606 – opens the default browser
    else:
        subprocess.Popen(["xdg-open", url])


# --------------------------------------------------------------------------- Modell / CPU
def model_title():
    """Wie die Linux-Ausgabe: Produktfamilie + Board, z. B. „ROG Zephyrus G16 GU606AP“."""
    v = _bios_values()
    fam = v.get("SystemFamily") or "ASUS"
    board = v.get("BaseBoardProduct", "")
    return f"{fam} {board}".strip()


def cpu_name():
    if WINDOWS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return " ".join(str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).split())
        except OSError:
            pass
    return "CPU"


def boot_id():
    """Kennung des laufenden Systemstarts (Startzeit auf 10 s gerundet)."""
    import time
    if not WINDOWS:
        return "linux-test"
    ticks = ctypes.windll.kernel32.GetTickCount64
    ticks.restype = ctypes.c_uint64
    return str(round((time.time() - ticks() / 1000) / 10))


# --------------------------------------------------------------------------- Gamma / Farbprofil
def _dc(name):
    from ctypes import wintypes
    g = ctypes.windll.gdi32
    g.CreateDCW.restype = wintypes.HDC
    g.CreateDCW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
    g.DeleteDC.argtypes = [wintypes.HDC]
    g.GetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]
    g.SetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]
    return g, g.CreateDCW("DISPLAY", name, None, None)


Ramp = (ctypes.c_ushort * 256) * 3


def set_gamma(name, ramps):
    if not WINDOWS:
        return True
    g, dc = _dc(name)
    if not dc:
        return False
    try:
        r = Ramp()
        for c in range(3):
            for i in range(256):
                r[c][i] = max(0, min(65535, int(ramps[c][i])))
        return bool(g.SetDeviceGammaRamp(dc, ctypes.byref(r)))
    finally:
        g.DeleteDC(dc)


def get_gamma(name):
    if not WINDOWS:
        return None
    g, dc = _dc(name)
    if not dc:
        return None
    try:
        r = Ramp()
        if not g.GetDeviceGammaRamp(dc, ctypes.byref(r)):
            return None
        return [list(r[c]) for c in range(3)]
    finally:
        g.DeleteDC(dc)


GAMMA_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ICM"


def gamma_unlocked():
    """Windows erlaubt starkes Dimmen per Gamma nur mit GdiIcmGammaRange = 256."""
    if not WINDOWS:
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, GAMMA_KEY) as key:
            return int(winreg.QueryValueEx(key, "GdiIcmGammaRange")[0]) >= 256
    except (OSError, ValueError):
        return False


def unlock_gamma():
    """GdiIcmGammaRange = 256 setzen (fragt per Benutzerkontensteuerung nach Administratorrechten)."""
    return run_elevated("reg.exe", f'add "HKLM\\{GAMMA_KEY}" /v GdiIcmGammaRange /t REG_DWORD /d 256 /f')


COLOR_DIR = r"C:\Windows\System32\spool\drivers\color"
GAMUT_PROFILES = {"DCIP3": "ASUS_DCIP3.icm", "sRGB": "ASUS_sRGB.icm", "Display P3": "ASUS_DisplayP3.icm"}


def _gamut_file(gamut):
    """Profilname relativ zum Farbverzeichnis (ASUS legt die Profile in AsusICM ab)."""
    import glob
    root = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32\spool\drivers\color"
    if gamut == "Native":
        found = sorted(glob.glob(os.path.join(root, "*_CMDEF.icm"))) or \
            sorted(glob.glob(os.path.join(root, "AsusICM", "*8086*_CMDEF.icm")))
    else:
        name = GAMUT_PROFILES.get(gamut, "")
        found = [p for p in (os.path.join(root, name), os.path.join(root, "AsusICM", name)) if os.path.exists(p)]
    return os.path.relpath(found[0], root) if found else None


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]


def set_gamut_profile(gamut):
    """→ (ok, msg). Setzt das ASUS-Profil als Standardprofil des Panels für diesen Benutzer."""
    if not WINDOWS:
        return True, gamut
    profile = _gamut_file(gamut)
    if not profile:
        return False, "ASUS ICC profile not found"
    panel = internal_panel()
    if not panel:
        return False, "internal display not found"
    try:
        mscms = ctypes.windll.mscms
        fn = mscms.ColorProfileAddDisplayAssociation
    except (OSError, AttributeError):
        return False, "ColorProfileAddDisplayAssociation"
    fn.argtypes = [ctypes.c_int, ctypes.c_wchar_p, _LUID, ctypes.c_uint32, ctypes.c_int, ctypes.c_int]
    fn.restype = ctypes.c_long
    luid = _LUID(*panel["luid"])
    # Bereich 1 = aktueller Benutzer; als Standard setzen, nicht als Advanced-Color-Profil
    hr = fn(1, profile, luid, panel["source"], 1, 0)
    return hr == 0, profile if hr == 0 else f"HRESULT {hr & 0xFFFFFFFF:#x}"


def display_off():
    """Bildschirm ausschalten (Maus oder Taste schaltet ihn wieder ein)."""
    if WINDOWS:
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)   # HWND_BROADCAST, SC_MONITORPOWER


# --------------------------------------------------------------------------- GPU
def display_adapters():
    """Namen der Grafikadapter, die Windows gerade kennt (EnumDisplayDevices)."""
    if not WINDOWS:
        return []

    class DISPLAY_DEVICEW(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("DeviceName", ctypes.c_wchar * 32),
                    ("DeviceString", ctypes.c_wchar * 128), ("StateFlags", ctypes.c_uint32),
                    ("DeviceID", ctypes.c_wchar * 128), ("DeviceKey", ctypes.c_wchar * 128)]
    names, i = set(), 0
    while True:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(dd)
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        names.add(dd.DeviceString)
        i += 1
    return sorted(names)


def nvidia_present():
    return any("NVIDIA" in n.upper() for n in display_adapters())


SYSTEM_GPU_PROCESSES = {"dwm.exe", "explorer.exe", "csrss.exe", "searchhost.exe", "shellexperiencehost.exe",
                        "startmenuexperiencehost.exe", "textinputhost.exe", "nvcontainer.exe",
                        "nvidia overlay.exe", "nvdisplay.container.exe", "widgets.exe", "lockapp.exe",
                        "applicationframehost.exe", "systemsettings.exe", "avocontrol.exe", "python.exe",
                        "pythonw.exe"}


def _nvidia_smi():
    for path in (r"C:\Windows\System32\nvidia-smi.exe",
                 os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                              r"NVIDIA Corporation\NVSMI\nvidia-smi.exe")):
        if os.path.exists(path):
            return path
    return None


def nvidia_smi(args, timeout=8):
    exe = _nvidia_smi()
    if not WINDOWS or not exe:
        return None
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def gpu_apps():
    """Programme, die die NVIDIA-GPU gerade benutzen (ohne Windows-eigene Prozesse) → [Name]."""
    out = nvidia_smi([])
    if not out or "Processes:" not in out:
        return []
    names = []
    for line in out.split("Processes:", 1)[1].splitlines():
        parts = line.strip("| ").split()
        if len(parts) < 6 or not parts[3].isdigit():
            continue
        # Spalten: GPU GI CI PID Type Name… Speicher
        path = " ".join(parts[5:-1]) if parts[-1].endswith(("MiB", "N/A")) else " ".join(parts[5:])
        exe = path.replace("/", "\\").split("\\")[-1].strip()
        if exe and exe.lower() not in SYSTEM_GPU_PROCESSES and exe not in names:
            names.append(exe)
    return names


def gpu_temperature():
    out = nvidia_smi(["--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], timeout=5)
    try:
        return float(out.strip().splitlines()[0]) if out else None
    except (ValueError, IndexError):
        return None


# --------------------------------------------------------------------------- Akku
def battery_rate():
    """→ (Watt, "Charging" | "Discharging" | "Full") über WMI root\\wmi BatteryStatus, oder (None, None)."""
    if not WINDOWS:
        return 12.3, "Discharging"
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        return None, None
    try:
        pythoncom.CoInitialize()
        wmi = win32com.client.GetObject(r"winmgmts:root\wmi")
        for b in wmi.ExecQuery("SELECT ChargeRate, DischargeRate, Charging, Discharging FROM BatteryStatus"):
            if b.Charging and b.ChargeRate:
                return b.ChargeRate / 1000, "Charging"
            if b.Discharging and b.DischargeRate:
                return b.DischargeRate / 1000, "Discharging"
            return None, "Full"
    except Exception:          # noqa: BLE001 – WMI liefert COM-Fehler verschiedenster Art
        return None, None
    return None, None


# --------------------------------------------------------------------------- Administratorrechte
def run_elevated(exe, params):
    """Programm mit Administratorrechten starten (Windows fragt per Benutzerkontensteuerung) und warten.
    → True bei Exitcode 0."""
    if not WINDOWS:
        return False
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x40                     # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb, info.lpFile, info.lpParameters, info.nShow = "runas", exe, params, 0
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
        return False
    k32 = ctypes.windll.kernel32
    k32.WaitForSingleObject(info.hProcess, 60000)
    code = wintypes.DWORD()
    k32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
    k32.CloseHandle(info.hProcess)
    return code.value == 0


# --------------------------------------------------------------------------- ASUS-Dienste
# Wie G-Helper (AsusService.cs): diese Dienste/Prozesse stören die Steuerung über ATKACPI
ASUS_SERVICES = ("ArmouryCrateControlInterface", "ArmouryCrateService", "AsusAppService", "ASUSLinkNear",
                 "ASUSLinkRemote", "ASUSSoftwareManager", "ASUSSwitch", "ASUSSystemAnalysis",
                 "ASUSSystemDiagnosis", "AsusCertService", "ASUSOptimization", "AsusPTPService",
                 "ROG Live Service", "LightingService")


def service_state(name):
    """→ "running" | "stopped" | None (nicht installiert)."""
    if not WINDOWS:
        return None
    from ctypes import wintypes
    adv = ctypes.windll.advapi32
    adv.OpenSCManagerW.restype = wintypes.HANDLE
    adv.OpenServiceW.restype = wintypes.HANDLE
    adv.OpenServiceW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD]
    adv.QueryServiceStatus.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    adv.CloseServiceHandle.argtypes = [wintypes.HANDLE]
    scm = adv.OpenSCManagerW(None, None, 0x0001)
    if not scm:
        return None
    try:
        svc = adv.OpenServiceW(scm, name, 0x0004)          # SERVICE_QUERY_STATUS
        if not svc:
            return None
        try:
            status = (ctypes.c_uint32 * 7)()
            if not adv.QueryServiceStatus(svc, status):
                return None
            return "running" if status[1] in (2, 4) else "stopped"   # START_PENDING/RUNNING
        finally:
            adv.CloseServiceHandle(svc)
    finally:
        adv.CloseServiceHandle(scm)


def asus_services_running():
    return [s for s in ASUS_SERVICES if service_state(s) == "running"]


def set_asus_services(start):
    """Alle installierten ASUS-Dienste starten bzw. beenden und deaktivieren (Administratorrechte)."""
    installed = [s for s in ASUS_SERVICES if service_state(s) is not None]
    if not installed:
        return True
    names = ",".join("'" + s.replace("'", "''") + "'" for s in installed)
    if start:
        cmd = f"foreach($s in @({names})){{Set-Service -Name $s -StartupType Automatic; Start-Service -Name $s}}"
    else:
        cmd = f"foreach($s in @({names})){{Stop-Service -Name $s -Force; Set-Service -Name $s -StartupType Manual}}"
    return run_elevated("powershell.exe", f'-NoProfile -WindowStyle Hidden -Command "{cmd}"')


# --------------------------------------------------------------------------- OLED-Schutz
GUID_VIDEO_SUB = "7516b95f-f776-4464-8c53-06167f40cc99"
GUID_VIDEO_OFF = "3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e"
PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _power_value(sub, setting, ac, value=None):
    scheme = _active_scheme()
    if scheme is None:
        return None
    pp = ctypes.windll.powrprof
    s, k = GUID.from_string(sub), GUID.from_string(setting)
    if value is None:
        out = ctypes.c_uint32()
        read = pp.PowerReadACValueIndex if ac else pp.PowerReadDCValueIndex
        if read(None, ctypes.byref(scheme), ctypes.byref(s), ctypes.byref(k), ctypes.byref(out)) != 0:
            return None
        return out.value
    write = pp.PowerWriteACValueIndex if ac else pp.PowerWriteDCValueIndex
    ok = write(None, ctypes.byref(scheme), ctypes.byref(s), ctypes.byref(k), ctypes.c_uint32(int(value))) == 0
    pp.PowerSetActiveScheme(None, ctypes.byref(scheme))
    return ok


def _reg_get(path, name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def _reg_set(path, name, value):
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))
        return True
    except OSError:
        return False


def _broadcast_theme():
    """Explorer und Apps über das geänderte Farbschema informieren."""
    res = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.c_wchar_p("ImmersiveColorSet"), 2, 2000,
                                             ctypes.byref(res))


class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("hWnd", ctypes.c_void_p), ("uCallbackMessage", ctypes.c_uint32),
                ("uEdge", ctypes.c_uint32), ("rc", ctypes.c_long * 4), ("lParam", ctypes.c_ssize_t)]


def taskbar_autohide(value=None):
    """Taskleiste automatisch ausblenden: lesen (value=None) oder setzen."""
    abd = APPBARDATA()
    abd.cbSize = ctypes.sizeof(abd)
    shell = ctypes.windll.shell32
    shell.SHAppBarMessage.restype = ctypes.c_size_t
    shell.SHAppBarMessage.argtypes = [ctypes.c_uint32, ctypes.POINTER(APPBARDATA)]
    if value is None:
        return bool(shell.SHAppBarMessage(4, ctypes.byref(abd)) & 1)     # ABM_GETSTATE, ABS_AUTOHIDE
    abd.lParam = 1 if value else 2                                        # ABS_AUTOHIDE | ABS_ALWAYSONTOP
    shell.SHAppBarMessage(10, ctypes.byref(abd))                          # ABM_SETSTATE
    return True


def oled_protection(enable, saved):
    """Wie der GNOME-OLED-Schutz der Linux-Ausgabe: Bildschirm nach 3 Minuten aus, dunkles Design,
    Taskleiste ausblenden. Vorherige Werte stehen in ``saved`` und werden beim Ausschalten
    wiederhergestellt. → neues ``saved``."""
    if not WINDOWS:
        return {} if not enable else {"test": 1}
    saved = dict(saved or {})
    if enable:
        for key, ac in (("screen_ac", True), ("screen_dc", False)):
            if key not in saved:
                saved[key] = _power_value(GUID_VIDEO_SUB, GUID_VIDEO_OFF, ac)
            cur = saved[key]
            _power_value(GUID_VIDEO_SUB, GUID_VIDEO_OFF, ac, 180 if not cur or cur > 180 else cur)
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            if name not in saved:
                saved[name] = _reg_get(PERSONALIZE, name)
            _reg_set(PERSONALIZE, name, 0)
        if "autohide" not in saved:
            saved["autohide"] = taskbar_autohide()
        taskbar_autohide(True)
        _broadcast_theme()
        return saved
    for key, ac in (("screen_ac", True), ("screen_dc", False)):
        if saved.get(key) is not None:
            _power_value(GUID_VIDEO_SUB, GUID_VIDEO_OFF, ac, saved[key])
    for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
        if saved.get(name) is not None:
            _reg_set(PERSONALIZE, name, saved[name])
    if "autohide" in saved:
        taskbar_autohide(bool(saved["autohide"]))
    _broadcast_theme()
    return {}


def is_oled_panel():
    """Samsung-OLED-Panels (ATNA…/ATNB…/ATNC…) am Namen im EDID erkennen (WMI WmiMonitorID)."""
    if not WINDOWS:
        return True
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        wmi = win32com.client.GetObject(r"winmgmts:root\wmi")
        for m in wmi.ExecQuery("SELECT UserFriendlyName FROM WmiMonitorID"):
            name = "".join(chr(c) for c in (m.UserFriendlyName or []) if c)
            if name.upper().startswith(("ATNA", "ATNB", "ATNC")):
                return True
    except Exception:          # noqa: BLE001
        return False
    return False


# --------------------------------------------------------------------------- Fenster
def dark_title_bar(hwnd):
    """Windows-Titelleiste wie die Linux-Kopfleiste: dunkel (#1C1C1C), Text #F0F0F0, Rand #2A2A2A."""
    if not WINDOWS:
        return
    dwm = ctypes.windll.dwmapi
    for attr, value in ((20, 1), (19, 1)):                 # DWMWA_USE_IMMERSIVE_DARK_MODE (neu/alt)
        v = ctypes.c_int(value)
        if dwm.DwmSetWindowAttribute(ctypes.c_void_p(int(hwnd)), attr, ctypes.byref(v), 4) == 0:
            break
    for attr, rgb in ((35, 0x1C1C1C), (36, 0xF0F0F0), (34, 0x2A2A2A)):   # CAPTION, TEXT, BORDER (Win 11)
        v = ctypes.c_uint32(rgb)                           # COLORREF = 0x00BBGGRR, hier Grautöne
        dwm.DwmSetWindowAttribute(ctypes.c_void_p(int(hwnd)), attr, ctypes.byref(v), 4)


def reboot():
    if WINDOWS:
        subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=NO_WINDOW)


def logoff():
    if WINDOWS:
        subprocess.Popen(["shutdown", "/l"], creationflags=NO_WINDOW)


def windows_version():
    """z. B. „Windows 11 25H2 (26300)“."""
    if not WINDOWS:
        return ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            def q(name):
                try:
                    return str(winreg.QueryValueEx(key, name)[0])
                except OSError:
                    return ""
            build = q("CurrentBuildNumber")
            name = "Windows 11" if build.isdigit() and int(build) >= 22000 else "Windows 10"
            return f"{name} {q('DisplayVersion')} ({build})".replace("  ", " ")
    except OSError:
        return ""
