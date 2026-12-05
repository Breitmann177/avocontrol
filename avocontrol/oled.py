"""OLED-Pflege nach dem Vorbild von ASUS OLED Care (MyASUS) und der Pixelreinigung der ASUS-OLED-Monitore.

- Pixel Shift: GNOME-Erweiterung verschiebt den ganzen Bildinhalt alle 3 Minuten um höchstens 2 Pixel.
- OLED-Schutz: GNOME-Einstellungen, die statische, helle Bildinhalte vermeiden (frühes Abschalten,
  dunkles Design, ausgeblendetes Dock, keine Sekundenanzeige). Vorherige Werte werden gesichert
  und beim Ausschalten wiederhergestellt.
- Pixel-Refresh: Vollbild-Muster, das alle Pixel gleichmäßig hell und dunkel schaltet (wie der
  Bildschirmschoner von ASUS OLED Care), danach wird das Panel abgeschaltet. Im ausgeschalteten
  Zustand führt die Panel-Firmware ihren eigenen Ausgleich durch; eine echte Pixelreinigung wie bei
  den ASUS-Monitoren lässt sich bei Laptop-Panels von außen nicht auslösen.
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

EXTENSION_UUID = "avocontrol-pixelshift@breitmann177.github.io"
# Produktnamen von OLED-Laptop-Panels im EDID (Samsung Display: ATNA…/ATNB…)
OLED_PANEL_PREFIXES = ("ATNA", "ATNB", "ATNC")

REFRESH_SECONDS = 360           # wie die Pixelreinigung der ASUS-OLED-Monitore (~6 Minuten)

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


# --------------------------------------------------------------------------- Pixel Shift
def extension_installed():
    dirs = [os.path.expanduser("~/.local/share/gnome-shell/extensions")] + [
        os.path.join(d, "gnome-shell", "extensions") for d in GLib.get_system_data_dirs()]
    return any(os.path.isdir(os.path.join(d, EXTENSION_UUID)) for d in dirs)


def pixel_shift_enabled():
    s = _settings("org.gnome.shell")
    return bool(s) and EXTENSION_UUID in s.get_strv("enabled-extensions")


def set_pixel_shift(enabled):
    """Erweiterung in GNOME ein-/ausschalten. → (ok, Hinweis oder None)."""
    if not is_gnome():
        return False, _("Pixel Shift gibt es nur unter GNOME")
    if not extension_installed():
        return False, _("Pixel-Shift-Erweiterung fehlt – bitte install.sh erneut ausführen")
    s = _settings("org.gnome.shell")
    if s is None:
        return False, _("GNOME-Einstellungen nicht gefunden")
    on = [u for u in s.get_strv("enabled-extensions") if u != EXTENSION_UUID]
    off = [u for u in s.get_strv("disabled-extensions") if u != EXTENSION_UUID]
    (on if enabled else off).append(EXTENSION_UUID)
    s.set_strv("enabled-extensions", on)
    s.set_strv("disabled-extensions", off)
    if enabled and s.get_boolean("disable-user-extensions"):
        s.set_boolean("disable-user-extensions", False)
    return True, None


def _shell_extensions(method):
    """Erweiterung direkt in der laufenden GNOME Shell ein-/ausschalten (wirkt sofort)."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions",
                            "org.gnome.Shell.Extensions", method, GLib.Variant("(s)", (EXTENSION_UUID,)),
                            None, Gio.DBusCallFlags.NONE, 2000, None)
        return bool(res.unpack()[0])
    except GLib.Error:
        return False


def pause_pixel_shift():
    """Für den Pixel-Refresh anhalten. → True, wenn danach wieder einzuschalten ist."""
    if not is_gnome() or extension_state() != "active":
        return False
    return _shell_extensions("DisableExtension") or set_pixel_shift(False)[0]


def resume_pixel_shift():
    if not _shell_extensions("EnableExtension"):
        set_pixel_shift(True)


def extension_state():
    """Zustand laut GNOME Shell: 'active', 'inactive', 'unknown' (Shell kennt sie noch nicht →
    nach der Installation einmal ab- und anmelden) oder None (kein GNOME / nicht erreichbar)."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions",
                            "org.gnome.Shell.Extensions", "GetExtensionInfo",
                            GLib.Variant("(s)", (EXTENSION_UUID,)), None,
                            Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error:
        return None
    info = res.unpack()[0]
    if not info:
        return "unknown"
    return "active" if info.get("state") == 1 else "inactive"     # 1 = ENABLED/ACTIVE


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


# --------------------------------------------------------------------------- Pixel-Refresh
def refresh_frame(t, w, h):
    """Muster zum Zeitpunkt t (Sekunden seit Start) → Liste von (r, g, b, x, y, breite, höhe).
    Über die ganze Laufzeit ist jeder Pixel etwa gleich lange hell wie dunkel."""
    phase = int(t // 60) % 6
    rects = [(0, 0, 0, 0, 0, w, h)]
    if phase in (0, 1):                              # helle Balken wandern quer / längs
        band = w // 6 if phase == 0 else h // 6
        size = w if phase == 0 else h
        offset = (t % 6) / 6 * (size + band)
        for k in range(3):
            p = int(offset + k * (size + band) / 3) % (size + band) - band
            rects.append((1, 1, 1, p, 0, band, h) if phase == 0 else (1, 1, 1, 0, p, w, band))
    elif phase == 2:                                 # Schachbrett, das sich alle 2 s umkehrt
        cell = 48
        inv = int(t // 2) % 2
        for y in range(0, h, cell):
            for x in range(0, w, cell):
                if ((x // cell + y // cell) % 2) ^ inv:
                    rects.append((1, 1, 1, x, y, cell, cell))
    elif phase == 3:                                 # Grundfarben nacheinander, je 5 s
        colors = ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1), (0, 0, 0), (0.5, 0.5, 0.5))
        r, g, b = colors[int(t // 5) % len(colors)]
        rects = [(r, g, b, 0, 0, w, h)]
    else:                                            # weiche Helligkeitswelle über das Bild
        level = (math.sin(t * math.pi / 4) + 1) / 2
        rects = [(level, level, level, 0, 0, w, h)]
    return rects


class RefreshArea(Gtk.Widget):
    """Zeichnet das Muster über die Grafikkarte (Render-Knoten statt Cairo), Bild für Bild
    im Takt des Bildschirms – flüssig auch bei 240 Hz."""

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
    """Vollbild-Pixel-Refresh. Taste oder Klick bricht ab; am Ende geht das Panel aus.
    Währenddessen: Bildschirm-Abschaltung gesperrt und Pixel Shift pausiert (sonst wäre das
    Fenster um bis zu 2 Pixel verschoben und am Rand bliebe der Desktop sichtbar)."""

    def __init__(self, app, on_done=None, seconds=REFRESH_SECONDS):
        super().__init__(application=app, title=_("Pixel-Refresh"), decorated=False)
        self.on_done, self.seconds = on_done, seconds
        self.start = time.monotonic()
        self.finished = False
        self.area = RefreshArea(self.start)
        self.hint = Gtk.Label(label=_("Pixel-Refresh läuft (ca. 6 Minuten). Taste oder Klick bricht ab."))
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
        self.cookie = app.inhibit(self, Gtk.ApplicationInhibitFlags.IDLE, _("Pixel-Refresh läuft"))
        self.shift_paused = pause_pixel_shift()
        self.set_cursor(Gdk.Cursor.new_from_name("none", None))
        self.tick = self.area.add_tick_callback(self._tick)
        GLib.timeout_add_seconds(5, lambda: (self.hint.set_visible(False), False)[1])
        self.fullscreen()

    def _tick(self, area, _clock):
        if time.monotonic() - self.start >= self.seconds:
            self.stop(True)
            return GLib.SOURCE_REMOVE
        area.queue_draw()
        return GLib.SOURCE_CONTINUE

    def stop(self, completed):
        if self.finished:
            return
        self.finished = True
        if self.tick:
            self.area.remove_tick_callback(self.tick)
            self.tick = 0
        if self.cookie:
            self.get_application().uninhibit(self.cookie)
            self.cookie = 0
        if self.shift_paused:
            resume_pixel_shift()
        self.close()
        if completed:
            # Panel aus: die Firmware des OLED-Panels gleicht im ausgeschalteten Zustand selbst aus
            GLib.timeout_add(500, lambda: (display_off(), False)[1])
        if self.on_done:
            self.on_done(completed)
