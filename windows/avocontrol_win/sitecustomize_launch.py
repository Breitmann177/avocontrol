"""Wird von tools/build_dist.py als app/sitecustomize.py ausgeliefert.

Avocontrol.exe ist die signierte pythonw.exe. Ein Doppelklick startet sie ohne Argumente – dann wird hier
„Avocontrol.exe -m avocontrol_win“ gestartet und dieser Prozess beendet.
"""
import os
import sys

if len(getattr(sys, "orig_argv", ())) == 1 and sys.argv == [""]:
    import subprocess
    subprocess.Popen([sys.executable, "-m", "avocontrol_win"], cwd=os.path.dirname(sys.executable),
                     close_fds=True)
    os._exit(0)
