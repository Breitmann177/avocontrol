# PyInstaller spec for Avocontrol-Setup.exe (one file). Build Avocontrol first and zip dist/Avocontrol
# to Avocontrol-Windows.zip, then from the windows/ folder:
#   pyinstaller --noconfirm setup.spec
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
datas = [
    (str(Path(SPECPATH) / "Avocontrol-Windows.zip"), "."),
    (str(ROOT / "data" / "io.github.breitmann177.Avocontrol.svg"), "avocontrol_win"),
]

a = Analysis(
    ["run_setup.py"],
    pathex=[SPECPATH],
    datas=datas,
    hiddenimports=["win32com", "win32com.client", "pythoncom", "pywintypes"],
    excludes=["tkinter", "hid", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
              "PySide6.QtWebEngineCore", "PySide6.QtMultimedia", "PySide6.Qt3DCore"],
    noarchive=False,
)
# Nicht benötigte große Qt-Teile weglassen (Software-OpenGL, Übersetzungen)
a.binaries = [b for b in a.binaries if "opengl32sw" not in b[0].lower()]
a.datas = [d for d in a.datas if "translations" not in d[0].replace("\\", "/").split("/")]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="Avocontrol-Setup",
    icon=str(Path(SPECPATH) / "build" / "avocontrol.ico"),
    console=False,
    upx=False,
    version=None,
)
