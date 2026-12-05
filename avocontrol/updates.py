"""Aktualisierungen wie beim Original-G-Helper: eigene Version, Systempakete und Firmware.

- Avocontrol: neueste GitHub-Version (öffentliche API; bei privatem Repo über die GitHub-CLI `gh`,
  falls angemeldet). Aktualisiert wird mit dem Release-Archiv und install.sh in einem Terminal,
  weil install.sh nach dem sudo-Passwort fragt.
- Systempakete (Kernel, asusctl, supergfxctl): über die Paketverwaltung, siehe hardware.check_updates().
- Firmware (BIOS, Geräte): fwupd/LVFS, soweit der Hersteller sie dort anbietet.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import tarfile
import random
import urllib.parse
import urllib.request
from pathlib import Path

from .config import VERSION

REPO = "Breitmann177/avocontrol"
RELEASES_URL = f"https://github.com/{REPO}/releases"
ASSET = "Avocontrol.tar.gz"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "avocontrol" / "update"

# (Programm, Argumente vor dem Befehl) – erstes vorhandenes Terminal wird benutzt
TERMINALS = (
    ("ptyxis", ["--"]), ("kgx", ["--"]), ("gnome-terminal", ["--"]), ("konsole", ["-e"]),
    ("xfce4-terminal", ["-x"]), ("mate-terminal", ["-x"]), ("tilix", ["-e"]), ("kitty", []),
    ("alacritty", ["-e"]), ("foot", []), ("x-terminal-emulator", ["-e"]), ("xterm", ["-e"]),
)


def version_tuple(text):
    return tuple(int(n) for n in re.findall(r"\d+", str(text))[:3]) or (0,)


def is_newer(tag, current=VERSION):
    return version_tuple(tag) > version_tuple(current)


def _parse_release(data):
    if not isinstance(data, dict) or not data.get("tag_name"):
        return None
    url = next((a.get("browser_download_url") for a in data.get("assets", []) if a.get("name") == ASSET), None)
    return {"tag": data["tag_name"], "url": data.get("html_url") or RELEASES_URL, "asset": url}


def latest_release(timeout=8):
    """→ {"tag", "url", "asset", "via"} oder None, wenn nichts erreichbar ist."""
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "Avocontrol"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            rel = _parse_release(json.load(r))
            if rel:
                return dict(rel, via="web")
    except (OSError, ValueError):
        pass
    if shutil.which("gh"):                      # privates Repo: angemeldete GitHub-CLI
        try:
            r = subprocess.run(["gh", "api", f"repos/{REPO}/releases/latest"],
                               capture_output=True, text=True, timeout=timeout + 7)
            rel = _parse_release(json.loads(r.stdout)) if r.returncode == 0 else None
            if rel:
                return dict(rel, via="gh")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return None


def download_release(rel):
    """Release-Archiv laden und entpacken → Ordner mit install.sh."""
    if CACHE.exists():                          # ältere heruntergeladene Versionen wegräumen
        shutil.rmtree(CACHE)
    target = CACHE / re.sub(r"[^\w.-]", "_", rel["tag"])
    target.mkdir(parents=True)
    archive = target / ASSET
    if rel.get("via") == "gh":
        subprocess.run(["gh", "release", "download", rel["tag"], "-R", REPO, "-p", ASSET, "-D", str(target)],
                       check=True, capture_output=True, timeout=180)
    else:
        if not rel.get("asset"):
            raise OSError("release has no " + ASSET)
        req = urllib.request.Request(rel["asset"], headers={"User-Agent": "Avocontrol"})
        with urllib.request.urlopen(req, timeout=60) as r, open(archive, "wb") as f:
            shutil.copyfileobj(r, f)
    with tarfile.open(archive) as tar:
        tar.extractall(target, filter="data")   # keine Pfade außerhalb, keine Geräte/Links nach außen
    found = sorted(target.glob("*/install.sh"))
    if not found:
        raise OSError("install.sh not found in " + ASSET)
    return found[0].parent


def firmware_updates(timeout=60):
    """→ Liste "Gerät: alte → neue Version" aus fwupd (leer, wenn fwupd fehlt oder nichts ansteht)."""
    if not shutil.which("fwupdmgr"):
        return []
    try:
        r = subprocess.run(["fwupdmgr", "get-updates", "--json", "--no-unreported-check"],
                           capture_output=True, text=True, timeout=timeout)
        devices = json.loads(r.stdout or "{}").get("Devices", [])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []
    for d in devices:
        rel = (d.get("Releases") or [{}])[0]
        out.append(f'{d.get("Name", "?")}: {d.get("Version", "?")} → {rel.get("Version", "?")}')
    return out


def terminal_command(command, pause_text):
    """Befehlszeile (str) in einem Terminal ausführen; das Fenster bleibt am Ende offen."""
    script = f'{command}; echo; read -rp {shlex.quote(pause_text)} _'
    for prog, args in TERMINALS:
        if shutil.which(prog):
            return [prog, *args, "bash", "-c", script]
    return None


def run_in_terminal(command, pause_text):
    argv = terminal_command(command, pause_text)
    if not argv:
        return False
    subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def install_command(folder):
    return f"cd {shlex.quote(str(folder))} && ./install.sh"


# --------------------------------------------------------------------------- ASUS BIOS/Firmware
ASUS_API = "https://rog.asus.com/support/webapi/product/{endpoint}?website=global&model={model}&cpu={model}{rog}"


def _dmi(name):
    try:
        with open(f"/sys/class/dmi/id/{name}") as f:
            return f.read().strip()
    except OSError:
        return ""


def bios_and_model():
    """Wie G-Helper: 'GU606AP.304' → ('304', 'GU606AP')."""
    raw = _dmi("bios_version")
    parts = raw.split(".")
    return (parts[1], parts[0]) if len(parts) > 1 else ("", raw)


def _asus_query(endpoint, model, rog, timeout):
    url = ASUS_API.format(endpoint=endpoint, model=urllib.parse.quote(model), rog="&systemCode=rog" if rog else "")
    for attempt in (url, url + f"&tag={random.randint(10, 99)}"):    # ASUS-API liefert manchmal leer
        req = urllib.request.Request(attempt, headers={"User-Agent": "Avocontrol"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            groups = (json.load(r).get("Result") or {}).get("Obj") or []
        if groups:
            return groups
    return []


def asus_updates(timeout=15):
    """BIOS (EZ-Flash-Datei) und Firmware-Werkzeuge von ASUS für dieses Modell.
    → {"model", "installed", "bios": {...} | None, "firmware": [...]} oder None (kein ASUS / offline)."""
    if "ASUS" not in _dmi("sys_vendor").upper():
        return None
    installed, model = bios_and_model()
    if not model:
        return None
    try:
        groups = _asus_query("GetPDBIOS", model, "ROG" in _dmi("product_name").upper(), timeout)
    except (OSError, ValueError):
        return None
    files = [(g.get("Name", ""), f) for g in groups for f in g.get("Files", [])]

    def num(v):
        v = str(v).upper().lstrip("V")
        return int(v) if v.isdigit() else None
    ez = [f for name, f in files if "EZ Flash" in f.get("Title", "") and num(f.get("Version")) is not None]
    bios = None
    if ez:
        best = max(ez, key=lambda f: num(f["Version"]))
        latest = num(best["Version"])
        bios = {"latest": str(latest), "date": best.get("ReleaseDate", ""),
                "url": (best.get("DownloadUrl") or {}).get("Global", ""),
                "new": installed.isdigit() and latest > int(installed)}
    firmware, seen = [], set()
    for name, f in files:
        title = f.get("Title", "")
        if name == "Firmware" and title not in seen:
            seen.add(title)
            firmware.append({"title": title, "version": str(f.get("Version", "")).lstrip("V"),
                             "url": (f.get("DownloadUrl") or {}).get("Global", "")})
    return {"model": model, "installed": installed, "bios": bios, "firmware": firmware}


def download_bios(bios, folder=None):
    """BIOS-Zip für EZ Flash nach ~/Downloads/ASUS-BIOS-<Version> laden und entpacken → Ordner."""
    folder = Path(folder or Path.home() / "Downloads") / f"ASUS-BIOS-{bios['latest']}"
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "bios.zip"
    req = urllib.request.Request(bios["url"], headers={"User-Agent": "Avocontrol"})
    with urllib.request.urlopen(req, timeout=120) as r, open(archive, "wb") as f:
        shutil.copyfileobj(r, f)
    import zipfile
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            name = Path(member.filename).name          # flach entpacken, keine Pfade aus dem Archiv
            if name and not member.is_dir():
                (folder / name).write_bytes(z.read(member))
    archive.unlink()
    return folder
