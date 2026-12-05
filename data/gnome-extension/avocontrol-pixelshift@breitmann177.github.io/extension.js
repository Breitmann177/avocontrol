// Avocontrol Pixel Shift: moves everything GNOME Shell draws (windows, top bar, dock)
// by at most 2 pixels along a small orbit, one step every few minutes, so static
// elements such as the top bar do not light exactly the same OLED pixels all day.
// The black border this leaves at the screen edge is invisible on an OLED panel.
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const STEP_SECONDS = 180;
const ORBIT = [
    [0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [1, 2], [0, 2], [-1, 2], [-2, 2], [-2, 1],
    [-2, 0], [-2, -1], [-2, -2], [-1, -2], [0, -2], [1, -2], [2, -2], [2, -1], [1, 1], [-1, -1],
];

export default class PixelShiftExtension extends Extension {
    enable() {
        this._index = 0;
        this._sourceId = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, STEP_SECONDS, () => {
            this._index = (this._index + 1) % ORBIT.length;
            this._apply(...ORBIT[this._index]);
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        if (this._sourceId) {
            GLib.source_remove(this._sourceId);
            this._sourceId = 0;
        }
        this._apply(0, 0);
    }

    _apply(x, y) {
        const group = Main.layoutManager.uiGroup;
        group.translation_x = x;
        group.translation_y = y;
    }
}
