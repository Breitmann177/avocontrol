import struct
import unittest

from avocontrol_win import acpi as A


class AcpiTest(unittest.TestCase):
    def test_get_and_set_encoding(self):
        a = A.FakeAcpi()
        self.assertEqual(a.get(A.BATTERY_LIMIT), 80)
        self.assertEqual(a.set(A.BATTERY_LIMIT, 60), 1)
        self.assertEqual(a.get(A.BATTERY_LIMIT), 60)
        self.assertEqual(a.writes[-1], (A.BATTERY_LIMIT, struct.pack("<I", 60)))
        self.assertLess(a.get(0x00123456), 0)          # unknown device = unsupported
        self.assertFalse(a.supported(0x00123456))

    def test_performance_mode_mapping(self):
        a = A.FakeAcpi()
        a.set_performance_mode("quiet")
        self.assertEqual(a.get(A.PERFORMANCE_MODE), A.MODE_SILENT)
        a.set_performance_mode("performance")
        self.assertEqual(a.get(A.PERFORMANCE_MODE), A.MODE_TURBO)

    def test_vivobook_swaps_silent_and_turbo(self):
        a = A.FakeAcpi()
        del a.values[A.PERFORMANCE_MODE]
        a.values[A.VIVOBOOK_MODE] = 0
        a.set_performance_mode("quiet")
        self.assertEqual(a.get(A.VIVOBOOK_MODE), 1)

    def test_gpu_mode(self):
        a = A.FakeAcpi()
        self.assertEqual(a.gpu_mode(), "standard")
        a.set_gpu_eco(True)
        self.assertEqual(a.gpu_mode(), "eco")
        a.values[A.GPU_MUX_ROG] = 0
        self.assertEqual(a.gpu_mode(), "ultimate")
        b = A.FakeAcpi()
        del b.values[A.GPU_ECO_ROG], b.values[A.GPU_MUX_ROG]
        self.assertIsNone(b.gpu_mode())

    def test_fan_rpm(self):
        a = A.FakeAcpi()
        self.assertEqual(a.fan_rpm("cpu"), 2600)
        a.values[A.CPU_FAN] = 200        # nonsense value
        self.assertIsNone(a.fan_rpm("cpu"))

    def test_battery_discharge(self):
        self.assertAlmostEqual(A.FakeAcpi().battery_discharge(), 12.34)

    def test_build_curve_safety_and_order(self):
        pts = [[30, 0], [50, 0], [60, 0], [65, 0], [70, 0], [80, 0], [90, 0], [100, 0]]
        c = A.build_curve(pts, 6400)
        self.assertEqual(list(c[:8]), [30, 50, 60, 65, 70, 80, 90, 100])
        self.assertEqual(list(c[8:]), [0, 0, 0, 0, 0, 0, A.SAFETY_PERCENT, A.SAFETY_PERCENT])
        c = A.build_curve([[30, 3000], [30, 100], [40, 0], [50, 0], [60, 0], [70, 0], [80, 0], [90, 6400]], 6400)
        temps = list(c[:8])
        self.assertEqual(temps, sorted(set(temps)))      # strictly rising
        self.assertEqual(list(c[8:]), sorted(c[8:]))    # never falling
        self.assertEqual(c[15], 100)

    def test_parse_curve_roundtrip(self):
        pts = [[30, 0], [50, 1300], [60, 1900], [65, 2400], [70, 2900], [80, 3600], [90, 4300], [100, 5000]]
        back = A.parse_curve(A.build_curve(pts, 6400), 6400)
        for (t1, r1), (t2, r2) in zip(pts, back):
            self.assertEqual(t1, t2)
            self.assertLessEqual(abs(r1 - r2), 64)

    def test_fan_curve_mode_swap(self):
        a = A.FakeAcpi()
        seen = []
        orig = a.call

        def spy(method, args):
            seen.append(args)
            return orig(method, args)
        a.call = spy
        a.fan_curve("cpu", "quiet")
        self.assertEqual(struct.unpack("<II", seen[-1]), (A.CPU_FAN_CURVE, 1))
        a.fan_curve("cpu", "performance")
        self.assertEqual(struct.unpack("<II", seen[-1]), (A.CPU_FAN_CURVE, 2))

    def test_disconnected_is_harmless(self):
        a = A.FakeAcpi()
        a.connected = False
        self.assertIsNone(a.gpu_mode())
        self.assertLess(a.get(A.BATTERY_LIMIT), 0)
        self.assertEqual(a.set(A.BATTERY_LIMIT, 60), 0)


if __name__ == "__main__":
    unittest.main()
