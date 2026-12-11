"""Installieren und Entfernen ohne Administratorrechte (für Avocontrol-Setup.exe und „Avocontrol.exe --uninstall“).

Standardziel: %LOCALAPPDATA%\\Programs\\Avocontrol (im Setup änderbar). Startmenü-Eintrag, Autostart und Eintrag
unter „Installierte Apps“ – keine Desktop-Verknüpfung, Avocontrol lebt im Infobereich der Taskleiste.
Die Einstellungen in %APPDATA%\\Avocontrol bleiben beim Aktualisieren und Entfernen erhalten.
"""
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from . import APP_NAME, REPO, VERSION

UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Avocontrol"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NO_WINDOW = 0x08000000
APP_ARGS = "-m avocontrol_win"          # Avocontrol.exe ist die signierte pythonw.exe (siehe tools/build_dist.py)


class InstallError(OSError):
    """Fehler mit einer Meldung für das Setup-Fenster."""


def default_dir():
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Programs" / APP_NAME


def _registered(name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return None


def install_dir():
    """Ordner der vorhandenen Installation, sonst der Standardordner."""
    loc = _registered("InstallLocation") if os.name == "nt" else None
    return Path(loc) if loc else default_dir()


def installed_version():
    return _registered("DisplayVersion") if os.name == "nt" else None


def target_folder(chosen):
    """Gewählter Ordner → Installationsordner (wie üblich mit Unterordner „Avocontrol“)."""
    p = Path(chosen).expanduser()
    return p if p.name.lower() == APP_NAME.lower() else p / APP_NAME


def is_avocontrol_folder(folder):
    folder = Path(folder)
    return (folder / "Avocontrol.exe").exists() and (folder / "app" / "avocontrol_win").is_dir()


def exe_path(folder=None):
    return Path(folder or install_dir()) / "Avocontrol.exe"


def start_menu_link():
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Avocontrol.lnk"


def desktop_link():
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf)     # CSIDL_DESKTOPDIRECTORY
        if buf.value:
            return Path(buf.value) / "Avocontrol.lnk"
    except (AttributeError, OSError):
        pass
    return Path.home() / "Desktop" / "Avocontrol.lnk"


def stop_running():
    """Laufendes Avocontrol beenden, damit seine Dateien ersetzt werden können."""
    # nicht sich selbst beenden: beim Start aus dem ZIP heißt dieser Prozess ebenfalls Avocontrol.exe
    subprocess.run(["taskkill", "/F", "/IM", "Avocontrol.exe", "/FI", f"PID ne {os.getpid()}"],
                   capture_output=True, creationflags=NO_WINDOW)
    time.sleep(0.6)


def command(exe, *extra):
    return " ".join([f'"{exe}"', APP_ARGS, *extra])


def _shortcut(link, target, folder):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    link.parent.mkdir(parents=True, exist_ok=True)
    sc = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(link))
    sc.TargetPath = str(target)
    sc.Arguments = APP_ARGS
    sc.WorkingDirectory = str(folder)
    ico = Path(folder) / "avocontrol.ico"
    sc.IconLocation = f"{ico if ico.exists() else target},0"
    sc.Description = "Avocontrol"
    sc.Save()


def _autostart_wanted():
    """„Beim Start ausführen“ aus der vorhandenen Konfiguration übernehmen (Standard: an)."""
    import json
    try:
        with open(Path(os.environ.get("APPDATA", "")) / "Avocontrol" / "config.json", encoding="utf-8") as f:
            return json.load(f).get("autostart", True) is not False
    except (OSError, ValueError):
        return True


def _entries(source):
    """Erzeugt (relativer Pfad, öffnen, Anzahl) aus einem Zip („Avocontrol/…“) oder einem entpackten Ordner."""
    source = Path(source)
    if source.is_dir():
        files = [f for f in source.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
        for f in files:
            yield f.relative_to(source), (lambda f=f: open(f, "rb")), len(files)
        return
    with zipfile.ZipFile(source) as z:
        members = [m for m in z.infolist() if not m.is_dir()]
        for m in members:
            parts = Path(m.filename.replace("\\", "/")).parts
            rel = Path(*parts[1:]) if len(parts) > 1 and parts[0].lower() == "avocontrol" else Path(*parts)
            yield rel, (lambda m=m: z.open(m)), len(members)


def _remove_tree(folder):
    for attempt in range(10):                    # Dateien sind nach dem Beenden evtl. kurz noch gesperrt
        try:
            shutil.rmtree(folder)
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(0.5)
            if attempt == 9:
                raise


def check_target(folder):
    """→ None oder eine Fehlermeldung (deutsch, für das Setup-Fenster übersetzt)."""
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()) and not is_avocontrol_folder(folder):
        return "folder_not_empty"
    return None


def install(payload, folder=None, progress=None):
    """payload: Avocontrol-Windows.zip (Ordner „Avocontrol/…“) oder der entpackte Ordner. → Pfad zu Avocontrol.exe."""
    progress = progress or (lambda _p, _t="": None)
    folder = Path(folder) if folder else install_dir()
    old = install_dir() if installed_version() else None
    if Path(payload).resolve() == folder.resolve():
        raise InstallError("source is the install folder")
    if check_target(folder):
        raise InstallError("folder_not_empty")
    import winreg
    progress(5, "stop")
    stop_running()
    progress(10, "remove")
    if is_avocontrol_folder(folder):             # alte Version vollständig ersetzen – nie einen fremden Ordner
        _remove_tree(folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".avocontrol-write-test"
        probe.write_bytes(b"")
        probe.unlink()
    except PermissionError:
        raise InstallError("no_access") from None
    for i, (rel, opener, total) in enumerate(_entries(payload)):
        if not rel.parts or ".." in rel.parts or rel.is_absolute():
            continue
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with opener() as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
        if i % 20 == 0:
            progress(15 + int(75 * i / max(1, total)), "copy")
    exe = exe_path(folder)
    if not exe.exists():
        raise InstallError("Avocontrol.exe missing in the package")
    progress(92, "links")
    _shortcut(start_menu_link(), exe, folder)
    try:
        desktop_link().unlink()                  # Desktop-Verknüpfung älterer Versionen entfernen
    except OSError:
        pass
    # CreateKeyEx: „…\Run“ fehlt auf frischen Benutzerkonten (CI-Runner) – OpenKey schlug dann fehl
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if _autostart_wanted():
            winreg.SetValueEx(key, "Avocontrol", 0, winreg.REG_SZ, command(exe, "--hidden"))
    size_kb = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) // 1024
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        for name, value in (("DisplayName", "Avocontrol"), ("DisplayVersion", VERSION),
                            ("Publisher", "Breitmann177"), ("DisplayIcon", str(folder / "avocontrol.ico")),
                            ("InstallLocation", str(folder)), ("UninstallString", command(exe, "--uninstall")),
                            ("URLInfoAbout", f"https://github.com/{REPO}"),
                            ("HelpLink", f"https://github.com/{REPO}/issues")):
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    # In einen anderen Ordner umgezogen: die alte Installation aufräumen
    if old is not None and old.resolve() != folder.resolve() and is_avocontrol_folder(old):
        try:
            _remove_tree(old)
        except OSError:
            pass
    progress(100, "done")
    return exe


DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def clean_environment(env=None):
    """Umgebung ohne Spuren des laufenden PyInstaller-Programms (Avocontrol-Setup.exe).

    PyInstaller entpackt das Setup nach %TEMP%\\_MEI… und setzt Variablen, die dorthin zeigen
    (z. B. QT_PLUGIN_PATH, PATH-Einträge, _MEIPASS2, _PYI_…). Ein davon gestartetes Avocontrol würde
    sie erben, Qt-Bibliotheken aus dem fremden _MEI-Ordner laden und ihn damit sperren.
    → (neue Umgebung, Liste entfernter bzw. bereinigter Variablen)"""
    env = dict(os.environ if env is None else env)
    mei = getattr(sys, "_MEIPASS", None)
    changed = []
    for key in list(env):
        value = env[key]
        if key.upper().startswith(("_MEIPASS", "_PYI_", "PYINSTALLER_")):
            del env[key]
            changed.append(key)
        elif mei and key.upper() == "PATH":
            parts = [x for x in value.split(os.pathsep) if x and not x.lower().startswith(mei.lower())]
            if os.pathsep.join(parts) != value:
                env[key] = os.pathsep.join(parts)
                changed.append(key)
        elif mei and mei.lower() in value.lower():
            del env[key]
            changed.append(key)
    return env, changed


def launch(exe, hidden=False):
    """Avocontrol unabhängig vom Setup starten. → kurze Beschreibung für das Setup-Log.

    Ohne bereinigte Umgebung blieb der äußere Setup-Prozess (PyInstaller onefile) so lange offen wie das
    gestartete Avocontrol (CI: Abbruch nach 6 h). Zusätzlich wird versucht, den Prozess aus einem
    Job-Objekt zu lösen; erlaubt der Job das nicht, wird normal gestartet."""
    args = [str(exe), "-m", "avocontrol_win"] + (["--hidden"] if hidden else [])
    env, changed = clean_environment()
    base = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    common = dict(cwd=str(Path(exe).parent), close_fds=True, env=env)
    info = f"env cleaned: {','.join(changed) or '-'}"
    try:
        subprocess.Popen(args, creationflags=base | CREATE_BREAKAWAY_FROM_JOB, **common)
        return f"launched ({info}; breakaway)"
    except OSError as e:             # Job ohne JOB_OBJECT_LIMIT_BREAKAWAY_OK → Zugriff verweigert
        subprocess.Popen(args, creationflags=base, **common)
        return f"launched ({info}; breakaway refused: {getattr(e, 'winerror', e)})"


def uninstall(folder=None):
    """Verknüpfungen, Autostart und App-Eintrag entfernen; der Ordner wird nach dem Beenden gelöscht."""
    import winreg
    folder = Path(folder) if folder else install_dir()
    for link in (start_menu_link(), desktop_link()):
        try:
            link.unlink()
        except OSError:
            pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, "Avocontrol")
    except OSError:
        pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    if is_avocontrol_folder(folder):             # nur den eigenen Programmordner löschen
        # Erst nach dem Ende dieses Prozesses löschen (die laufende .exe ist gesperrt)
        subprocess.Popen(f'cmd /c ping -n 3 127.0.0.1 >nul & rmdir /s /q "{folder}"', shell=False,
                         creationflags=NO_WINDOW | 0x00000008, close_fds=True, cwd=os.environ.get("TEMP", "C:\\"))
