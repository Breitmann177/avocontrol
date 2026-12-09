"""Update check against the GitHub releases of Breitmann177/avocontrol (no personal data)."""
import json
import re
import urllib.request

from . import REPO, VERSION, WINDOWS_ASSET

API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"


def version_tuple(text):
    nums = re.findall(r"\d+", str(text))
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


def is_newer(tag, current=VERSION):
    return version_tuple(tag) > version_tuple(current)


def parse_release(data):
    asset = next((a.get("browser_download_url") for a in data.get("assets", [])
                  if a.get("name") == WINDOWS_ASSET), None)
    return {"tag": data["tag_name"], "url": data.get("html_url") or RELEASES_URL, "asset": asset}


def latest_release(timeout=10):
    """→ {"tag", "url", "asset"} or None if GitHub cannot be reached."""
    req = urllib.request.Request(API_URL, headers={"User-Agent": "Avocontrol",
                                                   "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 – fixed https URL
            return parse_release(json.load(r))
    except (OSError, ValueError, KeyError):
        return None
