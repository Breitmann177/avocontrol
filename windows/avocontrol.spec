# PyInstaller spec for the Avocontrol Windows Edition. Run from the windows/ folder:
#   python tools/make_icon.py ../data/io.github.breitmann177.Avocontrol.svg build/avocontrol.ico
#   pyinstaller --noconfirm avocontrol.spec
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
datas = [
    (str(ROOT / "avocontrol" / "icons" / "*.png"), "avocontrol_win/icons"),
    (str(ROOT / "avocontrol" / "icons" / "LICENSE-ICONS.txt"), "avocontrol_win/icons"),
    (str(ROOT / "data" / "io.github.breitmann177.Avocontrol.svg"), "avocontrol_win"),
]

a = Analysis(
    ["run_avocontrol.py"],
    pathex=[SPECPATH],
    datas=datas,
    hiddenimports=["hid"],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore", "PySide6.QtPdf",
              "PySide6.QtMultimedia", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Avocontrol",
    icon=str(Path(SPECPATH) / "build" / "avocontrol.ico"),
    console=False,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Avocontrol")
