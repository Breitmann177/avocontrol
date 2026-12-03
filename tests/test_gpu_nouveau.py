"""nouveau handling of the GPU switch (no hardware access: sysfs and modprobe are mocked)."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_i18n import load_helper  # noqa: E402


def done(rc=0, err=""):
    return subprocess.CompletedProcess([], rc, "", err)


class DropNouveau(unittest.TestCase):
    def setUp(self):
        self.h = load_helper()
        self.loaded = {"/sys/module/nouveau": True}
        mock.patch.object(self.h.os.path, "exists", lambda p: self.loaded.get(p, False)).start()
        self.addCleanup(mock.patch.stopall)

    def test_not_loaded_does_nothing(self):
        self.loaded.clear()
        with mock.patch.object(self.h, "_run_quiet") as run:
            self.h._drop_nouveau()
        run.assert_not_called()

    def test_unloads_when_only_nvidia_bound(self):
        def unload(cmd, timeout=20):
            self.loaded.clear()
            return done()
        with mock.patch.object(self.h.glob, "glob", return_value=["/sys/bus/pci/drivers/nouveau/0000:01:00.0"]), \
                mock.patch.object(self.h, "_read", return_value="0x10de"), \
                mock.patch.object(self.h, "_run_quiet", side_effect=unload) as run:
            self.h._drop_nouveau()
        run.assert_called_once_with(["modprobe", "-r", "nouveau"], timeout=30)

    def test_refuses_foreign_device(self):
        with mock.patch.object(self.h.glob, "glob", return_value=["/sys/bus/pci/drivers/nouveau/0000:05:00.0"]), \
                mock.patch.object(self.h, "_read", return_value="0x8086"), \
                mock.patch.object(self.h, "_run_quiet") as run:
            with self.assertRaises(self.h.OpError):
                self.h._drop_nouveau()
        run.assert_not_called()

    def test_reports_failed_unload(self):
        with mock.patch.object(self.h.glob, "glob", return_value=[]), \
                mock.patch.object(self.h, "_run_quiet", return_value=done(1, "Module nouveau is in use")):
            with self.assertRaisesRegex(self.h.OpError, "in use"):
                self.h._drop_nouveau()


class StandardWithNouveau(unittest.TestCase):
    def test_busy_nouveau_blocks_before_power_on(self):
        h = load_helper()
        exists = {"/sys/module/nouveau": True}
        with mock.patch.object(h.os.path, "exists", lambda p: exists.get(p, False)), \
                mock.patch.object(h, "_blacklisted_nvidia", return_value=False), \
                mock.patch.object(h, "_gpu_users", return_value=[(42, 1000, "firefox")]), \
                mock.patch.object(h, "_write") as write:
            with self.assertRaisesRegex(h.OpError, "BUSY"):
                h._gpu_standard({})
        write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
