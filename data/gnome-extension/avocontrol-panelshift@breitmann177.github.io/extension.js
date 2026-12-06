// Avocontrol Pixel Shift (top bar): moves only the three content boxes of the top bar
// (left, centre, right) along a small orbit, one step every few minutes.
//
// Why only the top bar: the earlier version translated the whole GNOME Shell UI
// (Main.layoutManager.uiGroup). With fractional scaling that left an unpainted strip at the
// right and bottom screen edge (bright lines, 2026-12-05). Here the bar background stays where
// it is and only its contents move inside it, so nothing is ever uncovered.
// - Offsets are whole physical pixels (logical offset = pixels / monitor scale): no blur.
// - Absolute positions from a table, never added up: no drift over time.
// - disable() (also on lock screen, since session-modes is 'user') puts everything back to 0.
// - Pointer input follows the transformed actors (Clutter picking), so clicks stay exact.
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const STEP_SECONDS = 180;
// physical pixels: at most 2 sideways, 1 up/down
const ORBIT = [[0, 0], [1, 0], [2, 0], [2, 1], [1, 1], [0, 1], [-1, 1], [-2, 1], [-2, 0], [-1, 0],
    [-1, -1], [0, -1], [1, -1], [2, -1]];

export default class PanelShiftExtension extends Extension {
    enable() {
        this._index = 0;
        this._sourceId = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, STEP_SECONDS, () => {
            this._index = (this._index + 1) % ORBIT.length;
            this._apply();
            return GLib.SOURCE_CONTINUE;
        });
        Main.layoutManager.connectObject('monitors-changed', () => this._apply(), this);
    }

    disable() {
        if (this._sourceId) {
            GLib.source_remove(this._sourceId);
            this._sourceId = 0;
        }
        Main.layoutManager.disconnectObject(this);
        this._index = 0;
        this._apply();
    }

    _boxes() {
        const p = Main.panel;
        return [p?._leftBox, p?._centerBox, p?._rightBox].filter(Boolean);
    }

    _apply() {
        const scale = global.display.get_monitor_scale(Main.layoutManager.primaryIndex) || 1;
        const [x, y] = ORBIT[this._index];
        for (const box of this._boxes()) {
            box.translation_x = x / scale;
            box.translation_y = y / scale;
        }
    }
}
