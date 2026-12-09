"""Baut dist/Avocontrol aus der offiziellen, signierten Python-Laufzeit (Embeddable Package von python.org).

Warum nicht PyInstaller für die App: dessen Start-.exe ist bei jedem Build eine neue, unsignierte Datei.
Windows 11 „Intelligente App-Steuerung“ (Smart App Control) blockiert solche Dateien je nach Cloud-Bewertung.
Hier ist Avocontrol.exe die unveränderte pythonw.exe der Python Software Foundation (signiert; das Umbenennen
lässt die Signatur gültig). Alle übrigen Binärdateien stammen unverändert aus python.org bzw. den PyPI-Wheels
(Qt-Dateien sind von The Qt Company signiert).

Aufruf aus windows/:  python tools/build_dist.py
"""
import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # windows/
ROOT = HERE.parent
DIST = HERE / "dist" / "Avocontrol"
CACHE = HERE / "build" / "cache"
PY_VERSION = "3.12.10"
EMBED_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
EMBED_SHA256 = None      # optional festlegen; python.org signiert die enthaltenen Dateien ohnehin

# Von PySide6 nur das, was Avocontrol benutzt
QT_KEEP = {"QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtSvg"}
QT_PLUGINS_KEEP = {"platforms", "imageformats", "styles", "iconengines"}


def download(url, target):
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        print("download", url)
        req = urllib.request.Request(url, headers={"User-Agent": "Avocontrol-build"})
        with urllib.request.urlopen(req, timeout=120) as r, open(target.with_suffix(".part"), "wb") as f:
            shutil.copyfileobj(r, f)
        target.with_suffix(".part").replace(target)
    if EMBED_SHA256:
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != EMBED_SHA256:
            raise SystemExit(f"checksum mismatch for {target.name}: {digest}")
    return target


def prune_pyside(site):
    pyside = site / "PySide6"
    if not pyside.exists():
        return
    for f in list(pyside.iterdir()):
        name = f.name
        stem = name.split(".")[0]
        if f.is_file() and name.startswith("Qt6") and name.endswith(".dll"):
            if stem[3:] and "Qt" + stem[3:] not in QT_KEEP:
                f.unlink()
        elif f.is_file() and stem.startswith("Qt") and name.endswith((".pyd", ".pyi")):
            if stem not in QT_KEEP:
                f.unlink()
        elif f.is_file() and name.endswith(".exe"):
            f.unlink()                       # designer.exe, lupdate.exe, …
        elif f.is_file() and name in ("opengl32sw.dll",):
            f.unlink()
        elif f.is_dir() and name in ("translations", "examples", "include", "typesystems", "glue", "scripts",
                                     "qml", "resources", "metatypes", "Qt"):
            shutil.rmtree(f)
    plugins = pyside / "plugins"
    if plugins.exists():
        for d in plugins.iterdir():
            if d.is_dir() and d.name not in QT_PLUGINS_KEEP:
                shutil.rmtree(d)


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    embed = download(EMBED_URL, CACHE / f"python-{PY_VERSION}-embed-amd64.zip")
    with zipfile.ZipFile(embed) as z:
        z.extractall(DIST)
    (DIST / "pythonw.exe").replace(DIST / "Avocontrol.exe")
    (DIST / "python.exe").unlink()
    tag = PY_VERSION.replace(".", "")[:3]                       # "312"
    (DIST / f"python{tag}._pth").write_text(
        f"python{tag}.zip\n.\nLib\\site-packages\napp\nimport site\n", encoding="ascii")

    site = DIST / "Lib" / "site-packages"
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-compile", "--disable-pip-version-check",
                    "--only-binary=:all:", "--platform", "win_amd64", "--python-version", PY_VERSION,
                    "--implementation", "cp", "--target", str(site), "-r", str(HERE / "requirements.txt")],
                   check=True)
    prune_pyside(site)
    for junk in site.glob("*.dist-info"):
        for f in junk.iterdir():
            if f.name not in ("METADATA", "LICENSE", "LICENSE.txt", "licenses"):
                if f.is_file():
                    f.unlink()
    for d in site.rglob("__pycache__"):
        shutil.rmtree(d, ignore_errors=True)

    app = DIST / "app" / "avocontrol_win"
    shutil.copytree(HERE / "avocontrol_win", app, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(HERE / "avocontrol_win" / "sitecustomize_launch.py", app.parent / "sitecustomize.py")
    icons = app / "icons"
    icons.mkdir(exist_ok=True)
    for f in (ROOT / "avocontrol" / "icons").glob("*.png"):
        shutil.copy2(f, icons / f.name)
    shutil.copy2(ROOT / "avocontrol" / "icons" / "LICENSE-ICONS.txt", icons / "LICENSE-ICONS.txt")
    shutil.copy2(ROOT / "data" / "io.github.breitmann177.Avocontrol.svg", app / "logo.svg")
    ico = HERE / "build" / "avocontrol.ico"
    if ico.exists():
        shutil.copy2(ico, DIST / "avocontrol.ico")
    shutil.copy2(ROOT / "LICENSE", DIST / "LICENSE.txt")
    shutil.copy2(HERE / "LIESMICH.txt", DIST / "LIESMICH.txt")
    # Bytecode vorab erzeugen (schnellerer erster Start; der Ordner ist für den Nutzer ohnehin beschreibbar)
    subprocess.run([sys.executable, "-m", "compileall", "-q", "-j", "0", str(DIST / "app"), str(site)], check=False)
    size = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file()) / 1e6
    print(f"dist/Avocontrol ready ({size:.0f} MB)")
    # Avocontrol-Windows.zip (Ordner „Avocontrol/…“) – Download für Leute ohne Setup und Inhalt des Setups
    archive = HERE / "Avocontrol-Windows.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(DIST.rglob("*")):
            if f.is_file():
                z.write(f, "Avocontrol/" + f.relative_to(DIST).as_posix())
    print(f"{archive.name} ready ({archive.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
