"""OLED-Pflege nach dem Vorbild von ASUS OLED Care (MyASUS) und der Pixelreinigung der ASUS-OLED-Monitore.

- OLED-Schutz: GNOME-Einstellungen, die statische, helle Bildinhalte vermeiden (frühes Abschalten,
  dunkles Design, ausgeblendetes Dock, keine Sekundenanzeige). Vorherige Werte werden gesichert
  und beim Ausschalten wiederhergestellt.
- Pixel Shift (obere Leiste): GNOME-Erweiterung verschiebt NUR die Inhalte der oberen Leiste
  (Symbole, Uhr) alle 3 Minuten um höchstens 2 physische Pixel innerhalb der Leiste. Der Rest des
  Bildes bleibt, wo er ist – es entstehen keine Lücken am Bildschirmrand.
- Schonbildschirm: dunkles, sich langsam bewegendes Muster (höchstens ~12 % Helligkeit, kein
  Blinken), danach wird das Panel abgeschaltet. Das ist ein Software-Bildschirmschoner, keine
  Hardware-Kompensation: Er repariert kein Einbrennen. Ob und wann die Panel-Firmware im
  ausgeschalteten Zustand selbst ausgleicht, lässt sich unter Linux weder auslösen noch prüfen.

Native OLED-Funktionen (geprüft am 2026-12-05, GU606AP): Die ASUS-Firmware-Attribute
(asus-armoury/asus-nb-wmi) und asusctl bieten keine Panel-, Pixel-Shift- oder OLED-Care-Schnittstelle.
Ob das Panel intern selbst verschiebt, ist von außen nicht feststellbar.
"""
import glob
import math
import os
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

from .i18n import _  # noqa: E402

# Frühere Pixel-Shift-Erweiterung (entfernt: das Verschieben der ganzen GNOME-Oberfläche um
# Bruchteile eines Pixels erzeugte bei gebrochener Skalierung helle Linien am rechten/unteren Rand)
LEGACY_EXTENSION_UUID = "avocontrol-pixelshift@breitmann177.github.io"
# Produktnamen von OLED-Laptop-Panels im EDID (Samsung Display: ATNA…/ATNB…)
OLED_PANEL_PREFIXES = ("ATNA", "ATNB", "ATNC")

PANELSHIFT_UUID = "avocontrol-panelshift@breitmann177.github.io"

REFRESH_SECONDS = 120           # Schonbildschirm: kurz, danach geht das Panel aus
REFRESH_MAX_LEVEL = 0.12        # höchste Helligkeit des Musters (0…1)
REFRESH_FPS = 10                # langsames Muster → 10 Bilder/s statt Bildschirmtakt

# (Schema, Schlüssel, Wert im OLED-Schutz) – Schemas, die fehlen, werden übersprungen
PROTECT_SETTINGS = (
    ("org.gnome.desktop.session", "idle-delay", GLib.Variant("u", 180)),
    ("org.gnome.desktop.interface", "color-scheme", GLib.Variant("s", "prefer-dark")),
    ("org.gnome.desktop.interface", "clock-show-seconds", GLib.Variant("b", False)),
    ("org.gnome.shell.extensions.dash-to-dock", "dock-fixed", GLib.Variant("b", False)),
    ("org.gnome.shell.extensions.dash-to-dock", "autohide", GLib.Variant("b", True)),
)


# --------------------------------------------------------------------------- Erkennung
def panel_names():
    """Produktnamen der internen Bildschirme aus dem EDID (Deskriptor 0xFC)."""
    names = []
    for path in glob.glob("/sys/class/drm/card*-eDP-*/edid"):
        try:
            with open(path, "rb") as f:
                edid = f.read(128)
        except OSError:
            continue
        for off in (54, 72, 90, 108):
            d = edid[off:off + 18]
            if len(d) == 18 and d[:3] == b"\0\0\0" and d[3] == 0xFC:
                names.append(d[5:].split(b"\n", 1)[0].decode("ascii", "replace").strip())
    return names


def is_oled():
    return any(n.upper().startswith(OLED_PANEL_PREFIXES) for n in panel_names())


def is_gnome():
    return "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def _settings(schema_id):
    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup(schema_id, True) if source else None
    return Gio.Settings.new(schema_id) if schema else None


# --------------------------------------------------------------------------- Pixel Shift (obere Leiste)
def _shell_call(method, *args, sig="(s)"):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    return bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions",
                         "org.gnome.Shell.Extensions", method, GLib.Variant(sig, args) if args else None,
                         None, Gio.DBusCallFlags.NONE, 2000, None).unpack()


def panel_shift_installed():
    dirs = [os.path.expanduser("~/.local/share/gnome-shell/extensions")] + [
        os.path.join(d, "gnome-shell", "extensions") for d in GLib.get_system_data_dirs()]
    return any(os.path.isdir(os.path.join(d, PANELSHIFT_UUID)) for d in dirs)


def panel_shift_state():
    """'active', 'inactive', 'unknown' (GNOME kennt die Erweiterung erst nach dem nächsten
    Anmelden) oder None (kein GNOME / Shell nicht erreichbar)."""
    if not is_gnome():
        return None
    try:
        info = _shell_call("GetExtensionInfo", PANELSHIFT_UUID)[0]
    except GLib.Error:
        return None
    if not info:
        return "unknown"
    return "active" if info.get("state") == 1 else "inactive"


def set_panel_shift(enabled):
    """Pixel Shift der oberen Leiste ein-/ausschalten. → (ok, Hinweis oder None)."""
    if not is_gnome():
        return False, _("Pixel Shift gibt es nur unter GNOME")
    if not panel_shift_installed():
        return False, _("Pixel-Shift-Erweiterung fehlt – bitte install.sh erneut ausführen")
    s = _settings("org.gnome.shell")
    if s is None:
        return False, _("GNOME-Einstellungen nicht gefunden")
    on = [u for u in s.get_strv("enabled-extensions") if u != PANELSHIFT_UUID]
    off = [u for u in s.get_strv("disabled-extensions") if u != PANELSHIFT_UUID]
    (on if enabled else off).append(PANELSHIFT_UUID)
    s.set_strv("enabled-extensions", on)
    s.set_strv("disabled-extensions", off)
    if enabled and s.get_boolean("disable-user-extensions"):
        s.set_boolean("disable-user-extensions", False)
    Gio.Settings.sync()
    return True, None


def protection_status(cfg_oled):
    """Kurzer, ehrlicher Text, welche Schutzmethoden tatsächlich aktiv sind."""
    parts = []
    state = panel_shift_state()
    if state == "active":
        parts.append(_("Pixel Shift der oberen Leiste aktiv"))
    elif state == "unknown" and cfg_oled.get("panel_shift"):
        parts.append(_("Pixel Shift nach dem nächsten Anmelden aktiv"))
    if cfg_oled.get("protect"):
        parts.append(_("OLED-Schutz-Einstellungen aktiv"))
    if not parts:
        parts.append(_("Keine Software-Schutzfunktion aktiv"))
    parts.append(_("Native Panel-Funktionen: unter Linux nicht verfügbar"))
    return " · ".join(parts)


# --------------------------------------------------------------------------- Altlast Pixel Shift
def remove_legacy_pixel_shift():
    """Die frühere Pixel-Shift-Erweiterung aus GNOME austragen (falls noch eingeschaltet).
    → True, wenn etwas geändert wurde."""
    s = _settings("org.gnome.shell") if is_gnome() else None
    if s is None:
        return False
    on = s.get_strv("enabled-extensions")
    if LEGACY_EXTENSION_UUID not in on:
        return False
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions",
                      "org.gnome.Shell.Extensions", "DisableExtension",
                      GLib.Variant("(s)", (LEGACY_EXTENSION_UUID,)), None,
                      Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error:
        pass
    s.set_strv("enabled-extensions", [u for u in on if u != LEGACY_EXTENSION_UUID])
    return True


# --------------------------------------------------------------------------- OLED-Schutz
def set_protection(enabled, saved):
    """OLED-Schutz an/aus. saved: dict mit den gesicherten Originalwerten (wird verändert)."""
    for schema_id, key, value in PROTECT_SETTINGS:
        s = _settings(schema_id)
        if s is None or not s.props.settings_schema.has_key(key):
            continue
        name = f"{schema_id}/{key}"
        if enabled:
            if name not in saved:
                saved[name] = s.get_value(key).print_(True)
            s.set_value(key, value)
        elif name in saved:
            try:
                s.set_value(key, GLib.Variant.parse(None, saved.pop(name), None, None))
            except GLib.Error:
                s.reset(key)
    Gio.Settings.sync()
    return saved


# --------------------------------------------------------------------------- Panel aus
def display_off():
    """Interne Bildschirme abschalten (Mutter DPMS). Mausbewegung oder Taste schaltet wieder ein."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
                      "org.freedesktop.DBus.Properties", "Set",
                      GLib.Variant("(ssv)", ("org.gnome.Mutter.DisplayConfig", "PowerSaveMode",
                                             GLib.Variant("i", 3))),
                      None, Gio.DBusCallFlags.NONE, 2000, None)
        return True
    except GLib.Error:
        return False


# --------------------------------------------------------------------------- Schonbildschirm
REFRESH_BANDS = 48


def refresh_frame(t, w, h):
    """Muster zum Zeitpunkt t (Sekunden seit Start) → Liste von (r, g, b, x, y, breite, höhe).
    Schwarzer Grund mit einer sehr dunklen, weichen Welle, die langsam über das Bild wandert
    (eine Runde in 40 s). Höchstens REFRESH_MAX_LEVEL Helligkeit, keine Farben, kein Blinken;
    über eine Runde bekommt jede Spalte dieselbe (geringe) Belastung."""
    rects = [(0, 0, 0, 0, 0, w, h)]
    band = max(1, math.ceil(w / REFRESH_BANDS))
    for i in range(REFRESH_BANDS):
        x = i * band
        if x >= w:
            break
        phase = (x + band / 2) / w - t / 40.0
        level = REFRESH_MAX_LEVEL * (1 + math.sin(2 * math.pi * phase)) / 2
        if level > 0.004:
            rects.append((level, level, level, x, 0, min(band, w - x), h))
    return rects


class RefreshArea(Gtk.Widget):
    """Zeichnet das Muster über die Grafikkarte (Render-Knoten statt Cairo). Neu gezeichnet wird
    nur REFRESH_FPS-mal pro Sekunde – das Muster ist langsam, mehr wäre nur GPU-Last und Wärme."""

    def __init__(self, start):
        super().__init__(hexpand=True, vexpand=True)
        self.start = start

    def do_snapshot(self, snapshot):
        w, h = self.get_width(), self.get_height()
        rgba, rect = Gdk.RGBA(), Graphene.Rect()
        for r, g, b, x, y, rw, rh in refresh_frame(time.monotonic() - self.start, w, h):
            rgba.red, rgba.green, rgba.blue, rgba.alpha = r, g, b, 1.0
            snapshot.append_color(rgba, rect.init(x, y, rw, rh))


class PixelRefreshWindow(Gtk.Window):
    """Vollbild-Schonbildschirm. Taste, Klick oder Mausbewegung bricht sofort ab; am Ende geht das
    Panel aus. Die normale Bildschirm-Abschaltung wird NICHT gesperrt: schaltet GNOME den
    Bildschirm wegen Inaktivität früher ab, ist das ausdrücklich erwünscht."""

    def __init__(self, app, on_done=None, seconds=REFRESH_SECONDS):
        super().__init__(application=app, title=_("Schonbildschirm"), decorated=False)
        self.on_done, self.seconds = on_done, seconds
        self.start = time.monotonic()
        self.finished = False
        self.area = RefreshArea(self.start)
        self.hint = Gtk.Label(label=_("Schonbildschirm läuft (2 Minuten), danach geht der Bildschirm aus. "
                                      "Taste, Klick oder Mausbewegung bricht ab."))
        self.hint.add_css_class("gh-osd")
        overlay = Gtk.Overlay()
        overlay.set_child(self.area)
        self.hint.set_valign(Gtk.Align.END)
        self.hint.set_margin_bottom(40)
        overlay.add_overlay(self.hint)
        self.set_child(overlay)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda *_a: (self.stop(False), True)[1])
        self.add_controller(keys)
        click = Gtk.GestureClick()
        click.connect("pressed", lambda *_a: self.stop(False))
        self.add_controller(click)
        # Mausbewegung bricht ab – mit kleiner Schwelle, weil das Einblenden selbst ein
        # Bewegungsereignis an der aktuellen Zeigerposition erzeugt
        self._pointer_origin = None
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        self.add_controller(motion)
        self.set_cursor(Gdk.Cursor.new_from_name("none", None))
        self.tick = GLib.timeout_add(1000 // REFRESH_FPS, self._tick)
        GLib.timeout_add_seconds(5, lambda: (self.hint.set_visible(False), False)[1])
        self.fullscreen()

    def _on_motion(self, _ctl, x, y):
        if self._pointer_origin is None:
            self._pointer_origin = (x, y)
        elif abs(x - self._pointer_origin[0]) + abs(y - self._pointer_origin[1]) > 12:
            self.stop(False)

    def _tick(self):
        if time.monotonic() - self.start >= self.seconds:
            self.tick = 0
            self.stop(True)
            return GLib.SOURCE_REMOVE
        self.area.queue_draw()
        return GLib.SOURCE_CONTINUE

    def stop(self, completed):
        if self.finished:
            return
        self.finished = True
        if self.tick:
            GLib.source_remove(self.tick)
            self.tick = 0
        self.close()
        if completed:
            # Panel aus: OLED-Pixel ruhen; viele Panels gleichen im ausgeschalteten Zustand selbst aus
            GLib.timeout_add(500, lambda: (display_off(), False)[1])
        if self.on_done:
            self.on_done(completed)
