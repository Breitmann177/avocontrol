"""Aktualisierungen wie avocontrol/updates.py (Linux), für Windows umgesetzt.

- Avocontrol: neueste GitHub-Version. Installiert wird mit Avocontrol-Setup.exe (still, ohne Admin);
  das Setup beendet die laufende App und startet die neue Version danach selbst.
- BIOS und Firmware: ASUS-Support-API wie G-Helper (Modell aus der BIOS-Version „GU606AP.304“).
- ASUS-Treiber: gleiche API (GetPDDrivers, Windows 11), Download über den Browser.
"""
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from . import REPO, VERSION, WINDOWS_ASSET, winapi

RELEASES_URL = f"https://github.com/{REPO}/releases"
ASSET = WINDOWS_ASSET
CACHE = Path(tempfile.gettempdir()) / "Avocontrol-Update"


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
            r = subprocess.run(["gh", "api", f"repos/{REPO}/releases/latest"], capture_output=True, text=True,
                               timeout=timeout + 7, creationflags=winapi.NO_WINDOW)
            rel = _parse_release(json.loads(r.stdout)) if r.returncode == 0 else None
            if rel:
                return dict(rel, via="gh")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return None


def download_release(rel):
    """Avocontrol-Setup.exe laden → Pfad."""
    if CACHE.exists():
        shutil.rmtree(CACHE, ignore_errors=True)
    target = CACHE / re.sub(r"[^\w.-]", "_", rel["tag"])
    target.mkdir(parents=True, exist_ok=True)
    setup = target / ASSET
    if rel.get("via") == "gh":
        subprocess.run(["gh", "release", "download", rel["tag"], "-R", REPO, "-p", ASSET, "-D", str(target)],
                       check=True, capture_output=True, timeout=180, creationflags=winapi.NO_WINDOW)
    else:
        if not rel.get("asset"):
            raise OSError("release has no " + ASSET)
        req = urllib.request.Request(rel["asset"], headers={"User-Agent": "Avocontrol"})
        with urllib.request.urlopen(req, timeout=120) as r, open(setup, "wb") as f:
            shutil.copyfileobj(r, f)
    if not setup.exists() or setup.stat().st_size < 1_000_000:
        raise OSError(ASSET + " incomplete")
    return setup


def run_setup(setup):
    """Setup still ausführen; es schließt Avocontrol und startet die neue Version (Task „Avocontrol starten“)."""
    subprocess.Popen([str(setup), "/SILENT"], close_fds=True, creationflags=0x00000008)    # DETACHED_PROCESS


# --------------------------------------------------------------------------- ASUS BIOS/Firmware/Treiber
ASUS_API = "https://rog.asus.com/support/webapi/product/{endpoint}?website=global&model={model}&cpu={model}{rog}{extra}"


def bios_and_model():
    """Wie G-Helper: 'GU606AP.304' → ('304', 'GU606AP')."""
    raw = winapi.bios_version()
    parts = raw.split(".")
    return (parts[1], parts[0]) if len(parts) > 1 else ("", raw)


def _is_rog():
    return "ROG" in (winapi.model_title() or "").upper()


def _asus_query(endpoint, model, rog, timeout, extra=""):
    url = ASUS_API.format(endpoint=endpoint, model=urllib.parse.quote(model),
                          rog="&systemCode=rog" if rog else "", extra=extra)
    for attempt in (url, url + f"&tag={random.randint(10, 99)}"):    # ASUS-API liefert manchmal leer
        req = urllib.request.Request(attempt, headers={"User-Agent": "Avocontrol"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            groups = (json.load(r).get("Result") or {}).get("Obj") or []
        if groups:
            return groups
    return []


def asus_updates(timeout=15):
    """BIOS (Windows-Installer bzw. EZ-Flash-Datei) und Firmware-Werkzeuge von ASUS für dieses Modell.
    → {"model", "installed", "bios": {...} | None, "firmware": [...]} oder None (kein ASUS / offline)."""
    if not winapi.is_asus():
        return None
    installed, model = bios_and_model()
    if not model:
        return None
    try:
        groups = _asus_query("GetPDBIOS", model, _is_rog(), timeout)
    except (OSError, ValueError):
        return None
    files = [(g.get("Name", ""), f) for g in groups for f in g.get("Files", [])]

    def num(v):
        v = str(v).upper().lstrip("V")
        return int(v) if v.isdigit() else None
    bios_files = [f for name, f in files if name.upper().startswith("BIOS") and num(f.get("Version")) is not None]
    bios = None
    if bios_files:
        latest = max(num(f["Version"]) for f in bios_files)
        best = [f for f in bios_files if num(f["Version"]) == latest]
        # Unter Windows bevorzugt das „BIOS Installer for Windows“-Paket, sonst die EZ-Flash-Datei
        win = next((f for f in best if "WINDOWS" in f.get("Title", "").upper()), None)
        pick = win or best[0]
        bios = {"latest": str(latest), "date": pick.get("ReleaseDate", ""),
                "url": (pick.get("DownloadUrl") or {}).get("Global", ""),
                "windows": win is not None,
                "new": installed.isdigit() and latest > int(installed)}
    firmware, seen = [], set()
    for name, f in files:
        title = f.get("Title", "")
        if name == "Firmware" and title not in seen:
            seen.add(title)
            firmware.append({"title": title, "version": str(f.get("Version", "")).lstrip("V"),
                             "url": (f.get("DownloadUrl") or {}).get("Global", "")})
    return {"model": model, "installed": installed, "bios": bios, "firmware": firmware}


def asus_drivers(timeout=15):
    """Treiber-Gruppen für Windows 11 (osid 52) → [{"group", "title", "version", "date", "url"}] oder None."""
    if not winapi.is_asus():
        return None
    _installed, model = bios_and_model()
    if not model:
        return None
    try:
        groups = _asus_query("GetPDDrivers", model, _is_rog(), timeout, "&osid=52")
    except (OSError, ValueError):
        return None
    out = []
    for g in groups:
        files = g.get("Files") or []
        if not files:
            continue
        f = files[0]                                   # neueste Datei steht bei ASUS oben
        out.append({"group": g.get("Name", ""), "title": f.get("Title", ""),
                    "version": str(f.get("Version", "")).lstrip("V"), "date": f.get("ReleaseDate", ""),
                    "url": (f.get("DownloadUrl") or {}).get("Global", "")})
    return out


def downloads_dir():
    return Path(os.environ.get("USERPROFILE", Path.home())) / "Downloads"


def download_bios(bios, folder=None):
    """BIOS-Paket nach Downloads\\ASUS-BIOS-<Version> laden und entpacken → Ordner."""
    folder = Path(folder or downloads_dir()) / f"ASUS-BIOS-{bios['latest']}"
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "bios.zip"
    req = urllib.request.Request(bios["url"], headers={"User-Agent": "Avocontrol"})
    with urllib.request.urlopen(req, timeout=120) as r, open(archive, "wb") as f:
        shutil.copyfileobj(r, f)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                name = Path(member.filename).name          # flach entpacken, keine Pfade aus dem Archiv
                if name and not member.is_dir():
                    (folder / name).write_bytes(z.read(member))
        archive.unlink()
    return folder
