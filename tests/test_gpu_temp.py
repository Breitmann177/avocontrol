"""dGPU-Temperatur: nvidia-smi höchstens alle GPU_TEMP_INTERVAL_S Sekunden starten."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from avocontrol import hardware as hw  # noqa: E402


class GpuTempThrottle(unittest.TestCase):
    def make(self):
        s = hw.Sensors.__new__(hw.Sensors)
        s.pkg_temp, s.fan_inputs, s.battery, s.ac, s.amd_dgpu_temp = None, {}, None, None, None
        s._gpu_temp, s._gpu_busy, s._gpu_polled = None, False, 0.0
        return s

    def test_polls_at_most_every_interval(self):
        s = self.make()
        clock = [1000.0]
        started = []

        class FakeThread:
            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                started.append(1)
                s._gpu_busy = False          # sofort fertig

        with mock.patch.object(hw.time, "monotonic", side_effect=lambda: clock[0]), \
                mock.patch.object(hw.threading, "Thread", FakeThread), \
                mock.patch.object(hw.shutil, "which", return_value="/usr/bin/nvidia-smi"), \
                mock.patch.object(s, "dgpu_active", return_value=True):
            for _ in range(10):              # 10 Sekunden-Ticks
                s.read()
                clock[0] += 1
        self.assertEqual(len(started), 2)
        self.assertEqual(hw.GPU_TEMP_INTERVAL_S, 5)


if __name__ == "__main__":
    unittest.main()
