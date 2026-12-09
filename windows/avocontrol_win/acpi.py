"""ASUS firmware access on Windows through the ATKACPI driver.

The driver ("ASUS System Control Interface", installed with MyASUS or Windows Update)
exposes the same WMI methods that the Linux asus-wmi driver uses: DSTS reads a device
value, DEVS writes one. Device IDs and the call format follow G-Helper's AsusACPI.cs
(seerge/g-helper, GPL-3.0).
"""
import struct
import sys
import threading

FILE_NAME = r"\\.\ATKACPI"
CONTROL_CODE = 0x0022240C
DSTS = 0x53545344
DEVS = 0x53564544

CPU_FAN = 0x00110013
GPU_FAN = 0x00110014
MID_FAN = 0x00110031
BATTERY_DISCHARGE = 0x0012005A
PERFORMANCE_MODE = 0x00120075
VIVOBOOK_MODE = 0x00110019
GPU_ECO_ROG = 0x00090020
GPU_MUX_ROG = 0x00090016
BATTERY_LIMIT = 0x00120057
SCREEN_OVERDRIVE = 0x00050019
SCREEN_OVERDRIVE_SUPPORT = 0x00050020
CPU_FAN_CURVE = 0x00110024
GPU_FAN_CURVE = 0x00110025
MID_FAN_CURVE = 0x00110032
TEMP_CPU = 0x00120094
TEMP_GPU = 0x00120097
PPT_APUA0 = 0x001200A0      # sPPT / PL2
PPT_APUA3 = 0x001200A3      # SPL / PL1
PPT_TOTAL9A = 0x0012009A    # cross loading, older NVIDIA models
PPT_TEMP9E = 0x0012009E     # CPU temperature limit
PPT_CROSS9F = 0x0012009F    # CPU power while the GPU is loaded
PPT_GPUC0 = 0x001200C0      # NVIDIA Dynamic Boost
TUF_KB_BRIGHTNESS = 0x00050021
FN_LOCK = 0x00100023
BOOT_SOUND = 0x00130022

# Firmware performance modes
MODE_BALANCED, MODE_TURBO, MODE_SILENT = 0, 1, 2
BASE_TO_FIRMWARE = {"quiet": MODE_SILENT, "balanced": MODE_BALANCED, "performance": MODE_TURBO}

FAN_IDS = {"cpu": CPU_FAN, "gpu": GPU_FAN, "mid": MID_FAN}
CURVE_IDS = {"cpu": CPU_FAN_CURVE, "gpu": GPU_FAN_CURVE, "mid": MID_FAN_CURVE}

# Fan safety (same rule as the Linux helper): from 85 °C at least 20 %.
SAFETY_TEMP = 85
SAFETY_PERCENT = 20


class AcpiBase:
    """Higher-level calls shared by the real driver and the test double."""

    def __init__(self):
        self._support = {}

    # transport, implemented by subclasses -------------------------------------
    connected = False

    def call(self, method, args):
        raise NotImplementedError

    # raw DSTS/DEVS -------------------------------------------------------------
    def get(self, device):
        out = self.call(DSTS, struct.pack("<II", device, 0))
        return struct.unpack_from("<i", out)[0] - 65536

    def get_buffer(self, device, status=0):
        return self.call(DSTS, struct.pack("<II", device, status & 0xFFFFFFFF))

    def set(self, device, value):
        out = self.call(DEVS, struct.pack("<II", device, value & 0xFFFFFFFF))
        return struct.unpack_from("<i", out)[0]

    def set_bytes(self, device, params):
        out = self.call(DEVS, struct.pack("<I", device) + bytes(params))
        return struct.unpack_from("<i", out)[0]

    def supported(self, device):
        if device not in self._support:
            self._support[device] = self.connected and self.get(device) >= 0
        return self._support[device]

    # performance mode ---------------------------------------------------------
    def set_performance_mode(self, base):
        mode = BASE_TO_FIRMWARE.get(base, MODE_BALANCED)
        if self.supported(PERFORMANCE_MODE):
            return self.set(PERFORMANCE_MODE, mode)
        if self.supported(VIVOBOOK_MODE):
            return self.set(VIVOBOOK_MODE, {1: 2, 2: 1}.get(mode, mode))
        return -1

    # GPU ----------------------------------------------------------------------
    def gpu_mode(self):
        """'eco' | 'standard' | 'ultimate' | None (no switchable dGPU)."""
        if not self.connected:
            return None
        eco = self.get(GPU_ECO_ROG)
        mux = self.get(GPU_MUX_ROG)
        if mux == 0:
            return "ultimate"
        if eco < 0:
            return None
        return "eco" if eco == 1 else "standard"

    def has_mux(self):
        return self.supported(GPU_MUX_ROG)

    def set_gpu_eco(self, eco):
        flag = self.get(GPU_ECO_ROG)
        if flag < 0:
            return -1
        if flag == (1 if eco else 0):
            return 1
        return self.set(GPU_ECO_ROG, 1 if eco else 0)

    def set_mux(self, hybrid):
        return self.set(GPU_MUX_ROG, 1 if hybrid else 0)

    # sensors ------------------------------------------------------------------
    def fan_rpm(self, fan):
        raw = self.get(FAN_IDS[fan])
        value = raw & 0xFFFF
        if value > 120 or (value == 0 and raw < 0):
            return None
        return value * 100

    def temperature(self, which):
        value = self.get(TEMP_CPU if which == "cpu" else TEMP_GPU)
        return value if 0 < value < 150 else None

    def battery_discharge(self):
        buf = self.get_buffer(BATTERY_DISCHARGE)
        if buf[2] > 0:
            return struct.unpack_from("<h", buf)[0] / 100
        return None

    # fans ---------------------------------------------------------------------
    def fan_curve(self, fan, base):
        """Factory curve of one fan for a firmware mode: 8 temps + 8 percents, or None."""
        mode = BASE_TO_FIRMWARE.get(base, MODE_BALANCED)
        fan_mode = {MODE_TURBO: 2, MODE_SILENT: 1}.get(mode, 0)   # swapped in the firmware
        buf = bytes(self.get_buffer(CURVE_IDS[fan], fan_mode))[:16]
        return None if len(buf) != 16 or not any(buf) else buf

    def set_fan_curve(self, fan, curve):
        if len(curve) != 16 or not any(curve):
            return -1
        return self.set_bytes(CURVE_IDS[fan], curve)

    # misc ---------------------------------------------------------------------
    def set_charge_limit(self, percent):
        return self.set(BATTERY_LIMIT, max(40, min(100, int(percent))))

    def overdrive_supported(self):
        return self.connected and self.get(SCREEN_OVERDRIVE_SUPPORT) == 1

    def overdrive(self):
        return self.get(SCREEN_OVERDRIVE) == 1

    def set_overdrive(self, on):
        return self.set(SCREEN_OVERDRIVE, 1 if on else 0)

    def set_kbd_brightness(self, level):
        return self.set(TUF_KB_BRIGHTNESS, 0x80 | (level & 0x7F))

    def set_fn_lock(self, on):
        return self.set(FN_LOCK, 1 if on else 0)

    def boot_sound(self):
        return self.get(BOOT_SOUND) if self.supported(BOOT_SOUND) else None

    def set_boot_sound(self, on):
        return self.set(BOOT_SOUND, 1 if on else 0)


def build_curve(points, fan_max_rpm):
    """[[temp, rpm] x8] -> 16 firmware bytes (temps, then percents), cleaned up.

    Temperatures rise strictly, percents never fall and from SAFETY_TEMP the fan runs
    at least SAFETY_PERCENT.
    """
    pts = sorted((int(t), int(r)) for t, r in points)[:8]
    if len(pts) != 8:
        raise ValueError("a fan curve needs 8 points")
    temps, percents = [], []
    last_t, last_p = 0, 0
    for t, rpm in pts:
        t = max(20, min(110, t))
        if t <= last_t:
            t = min(110, last_t + 1)
        p = max(0, min(100, round(min(rpm, fan_max_rpm) / fan_max_rpm * 100)))
        p = max(p, last_p)
        if t >= SAFETY_TEMP:
            p = max(p, SAFETY_PERCENT)
        temps.append(t)
        percents.append(p)
        last_t, last_p = t, p
    return bytes(temps + percents)


def parse_curve(buf, fan_max_rpm):
    """16 firmware bytes -> [[temp, rpm] x8]."""
    return [[buf[i], round(buf[i + 8] / 100 * fan_max_rpm / 50) * 50] for i in range(8)]


class WindowsAcpi(AcpiBase):
    def __init__(self):
        super().__init__()
        import ctypes
        from ctypes import wintypes
        self._ct = ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k32.DeviceIoControl.restype = wintypes.BOOL
        k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                        wintypes.LPVOID]
        self._k32 = k32
        self._lock = threading.Lock()
        handle = k32.CreateFileW(FILE_NAME, 0x80000000 | 0x40000000, 1 | 2, None, 3, 0x80, None)
        invalid = ctypes.c_void_p(-1).value
        self._handle = handle if handle not in (None, 0, invalid) else None
        self.connected = self._handle is not None

    def call(self, method, args):
        out = self._ct.create_string_buffer(16)
        if not self.connected:
            return bytes(16)
        buf = struct.pack("<II", method, len(args)) + args
        inp = self._ct.create_string_buffer(buf, len(buf))
        returned = self._ct.c_ulong(0)
        with self._lock:
            self._k32.DeviceIoControl(self._handle, CONTROL_CODE, inp, len(buf), out, 16,
                                      self._ct.byref(returned), None)
        return out.raw


class FakeAcpi(AcpiBase):
    """In-memory firmware for tests and --demo (a GU606-like laptop)."""

    def __init__(self, values=None):
        super().__init__()
        self.connected = True
        self.values = {
            PERFORMANCE_MODE: MODE_BALANCED, GPU_ECO_ROG: 0, GPU_MUX_ROG: 1, BATTERY_LIMIT: 80,
            CPU_FAN: 26, GPU_FAN: 24, MID_FAN: 31, TEMP_CPU: 52, TEMP_GPU: 47,
            SCREEN_OVERDRIVE_SUPPORT: 0, TUF_KB_BRIGHTNESS: 0x83, FN_LOCK: 0, BOOT_SOUND: 0,
            PPT_APUA0: 65, PPT_APUA3: 55, PPT_CROSS9F: 45, PPT_GPUC0: 15, PPT_TEMP9E: 95,
        }
        self.values.update(values or {})
        self.curves = {cid: bytes([30, 50, 60, 65, 70, 80, 90, 100, 0, 10, 20, 30, 40, 55, 70, 85])
                       for cid in CURVE_IDS.values()}
        self.writes = []

    def call(self, method, args):
        device = struct.unpack_from("<I", args)[0]
        if not self.connected:
            return bytes(16)
        if method == DSTS:
            if device in self.curves:
                return self.curves[device]
            if device == BATTERY_DISCHARGE:
                return struct.pack("<hBB", 1234, 1, 0) + bytes(12)
            if device not in self.values:
                return struct.pack("<I", 0xFFFFFFFE) + bytes(12)
            return struct.pack("<I", (self.values[device] + 65536) & 0xFFFFFFFF) + bytes(12)
        if method == DEVS:
            self.writes.append((device, bytes(args[4:])))
            if device in self.curves:
                self.curves[device] = bytes(args[4:20])
            elif len(args) == 8:
                self.values[device] = struct.unpack_from("<I", args, 4)[0]
            return struct.pack("<i", 1) + bytes(12)
        return bytes(16)


def open_acpi(demo=False):
    if demo or sys.platform != "win32":
        return FakeAcpi()
    try:
        return WindowsAcpi()
    except OSError:
        acpi = FakeAcpi()
        acpi.connected = False
        return acpi
