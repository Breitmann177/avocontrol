"""Entry point for PyInstaller (Avocontrol.exe)."""
import sys

from avocontrol_win.app import main

if __name__ == "__main__":
    sys.exit(main())
