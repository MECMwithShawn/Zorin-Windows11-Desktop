import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const IDLE = 3000; // ms the pointer may stay away before an open drawer folds again
const GAP = 8; // px between the taskbar and the flyout, and to the screen edge

// Keeps the tray icons of each taskbar's right box (everything left of the
// network/volume/battery button) in a flyout behind one arrow, like Windows'
// hidden-icons chevron. The flyout opens beside the taskbar, so the tray keeps
// its width and Start and the pinned apps never shift. The icons are the real
// ones: each opens its own menu and stays free to show or hide itself.
export class TrayDrawer {
    constructor(settings) {
        this._settings = settings;
        this._boxes = new Map();
        this._open = false;
        this._active = null; // the taskbar whose flyout is open
        this._changed = settings.connect('changed::tray-drawer', () => this._sync());
        this._monitors = Main.layoutManager.connect('monitors-changed', () => this.toggle(false));
        this._focus = global.display.connect('notify::focus-window', () => {
            if (this._open && !this._near() && !this._menuOpen())
                this.toggle(false);
        });
        this._timer = GLib.timeout_add(GLib.PRIORITY_LOW, 2000, () => {
            this._sync();
            return GLib.SOURCE_CONTINUE;
        });
        this._sync();
    }

    get enabled() {
        return this._settings.get_boolean('tray-drawer');
    }

    _panelBoxes() {
        const panels = global.zorinTaskbar?.panels?.map(p => p.panel) ?? [Main.panel];
        return panels.filter(p => p?._rightBox);
    }

    // Attaches to new taskbars and lets go of rebuilt ones.
    _sync() {
        const panels = this.enabled ? this._panelBoxes() : [];
        const boxes = new Set(panels.map(p => p._rightBox));
        for (const box of [...this._boxes.keys()])
            if (!boxes.has(box))
                this._release(box);
        for (const panel of panels)
            if (!this._boxes.has(panel._rightBox))
                this._attach(panel._rightBox, panel);
    }

    _attach(box, panel) {
        const arrow = new St.Button({
            style_class: 'panel-button zorin11-tray-drawer',
            can_focus: true, track_hover: true, reactive: true,
            accessible_name: 'Show hidden icons',
            child: new St.Icon({icon_name: 'pan-up-symbolic', style_class: 'system-status-icon'}),
        });
        // Without Zorin Taskbar the system button and clock share GNOME's box.
        const keep = new Set(['quickSettings', 'dateMenu'].map(k => panel.statusArea?.[k]?.container));
        // Named like the panel so the theme styles the icons the same way.
        const flyout = new St.BoxLayout({name: 'panel', style_class: 'zorin11-tray-flyout', reactive: true, visible: false});
        Main.layoutManager.addTopChrome(flyout);
        const state = {box, arrow, panel, keep, flyout, items: new Map(), ids: [], gone: false};
        arrow.connect('clicked', () => this.toggle(this._active !== state, state));
        this._boxes.set(box, state);
        box.add_child(arrow);
        for (const child of box.get_children())
            this._track(state, child);
        // Shell extensions add new tray icons on the left.
        state.ids.push(box.connect('child-added', (_, child) => {
            if (child === arrow)
                return;
            this._track(state, child, 0);
            box.set_child_above_sibling(arrow, null);
        }));
        state.ids.push(box.connect('destroy', () => {
            state.gone = true;
            this._boxes.delete(box);
            if (this._active === state)
                this._stop();
            flyout.destroy();
        }));
        this._syncArrow(state);
    }

    _track(state, child, index = -1) {
        if (child === state.arrow || state.keep.has(child) || state.items.has(child))
            return;
        // Changing parent can flip visibility, so keep the icon's own choice.
        const visible = child.visible;
        child.get_parent()?.remove_child(child);
        state.flyout.insert_child_at_index(child, index);
        child.visible = visible;
        state.items.set(child, [
            child.connect('notify::visible', () => this._syncArrow(state)),
            child.connect('parent-set', () => {
                if (child.get_parent() !== state.flyout)
                    this._untrack(state, child);
            }),
            child.connect('destroy', () => this._untrack(state, child)),
        ]);
        this._syncArrow(state);
    }

    _untrack(state, child) {
        const ids = state.items.get(child);
        if (!ids)
            return;
        state.items.delete(child);
        for (const id of ids)
            child.disconnect(id);
        this._syncArrow(state);
    }

    // With nothing to fold the arrow would open an empty flyout, so it hides.
    _syncArrow(state) {
        if (state.gone)
            return;
        const open = this._active === state;
        state.arrow.visible = [...state.items.keys()].some(c => c.visible);
        state.arrow.child.icon_name = open ? 'pan-down-symbolic' : 'pan-up-symbolic';
        state.arrow.accessible_name = open ? 'Hide icons' : 'Show hidden icons';
        if (open)
            this._place(state);
    }

    _show(state) {
        for (const name of ['zorin11-bar-large', 'zorin11-bar-xlarge'])
            state.panel.has_style_class_name(name)
                ? state.flyout.add_style_class_name(name) : state.flyout.remove_style_class_name(name);
        state.flyout.visible = true;
        this._place(state);
        state.flyout.opacity = 0;
        state.flyout.ease({opacity: 255, duration: 150, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    }

    // Centres the flyout on the arrow, on the screen side of the taskbar.
    _place(state) {
        if (state.gone)
            return;
        const [ax, ay] = state.arrow.get_transformed_position();
        const [aw, ah] = state.arrow.get_transformed_size();
        const monitor = Main.layoutManager.findMonitorForActor(state.arrow);
        if (!monitor || !Number.isFinite(ax))
            return;
        const [, width] = state.flyout.get_preferred_width(-1);
        const [, height] = state.flyout.get_preferred_height(width);
        const x = Math.min(Math.max(ax + aw / 2 - width / 2, monitor.x + GAP), monitor.x + monitor.width - width - GAP);
        const below = ay + ah / 2 < monitor.y + monitor.height / 2;
        const [, py] = state.panel.get_transformed_position(), [, ph] = state.panel.get_transformed_size();
        state.flyout.set_position(Math.round(x), Math.round(below ? py + ph + GAP : py - height - GAP));
    }

    toggle(open = !this._open, state = null) {
        const previous = this._active;
        this._stop();
        if (previous) {
            previous.flyout.remove_all_transitions();
            previous.flyout.visible = false;
            this._syncArrow(previous);
        }
        state ??= [...this._boxes.values()].find(s => s.arrow.visible);
        if (!open || !state)
            return;
        this._open = true;
        this._active = state;
        this._show(state);
        this._syncArrow(state);
        this._away = 0;
        this._idle = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => this._watch());
    }

    _stop() {
        this._open = false;
        this._active = null;
        if (this._idle)
            GLib.source_remove(this._idle);
        this._idle = 0;
    }

    _near() {
        const [x, y] = global.get_pointer();
        return [this._active?.flyout, this._active?.arrow].some(actor => {
            if (!actor)
                return false;
            const [bx, by] = actor.get_transformed_position(), [w, h] = actor.get_transformed_size();
            return x >= bx - GAP && x < bx + w + GAP && y >= by - GAP && y < by + h + GAP;
        });
    }

    _menuOpen() {
        // An open tray menu holds a grab; with none the stage is the grab actor.
        const grab = global.stage.get_grab_actor?.();
        return !!(grab && grab !== global.stage) || !!this._active?.panel.menuManager?.activeMenu;
    }

    // Folds the drawer once the pointer has left it for a while and no tray
    // menu is open.
    _watch() {
        this._away = this._near() || this._menuOpen() ? 0 : this._away + 250;
        if (this._away < IDLE)
            return GLib.SOURCE_CONTINUE;
        this._idle = 0;
        this.toggle(false);
        return GLib.SOURCE_REMOVE;
    }

    _release(box) {
        const state = this._boxes.get(box);
        if (this._active === state)
            this.toggle(false);
        this._boxes.delete(box);
        for (const id of state.ids)
            box.disconnect(id);
        for (const child of state.flyout.get_children()) {
            const visible = child.visible;
            this._untrack(state, child);
            state.flyout.remove_child(child);
            box.insert_child_below(child, state.arrow);
            child.visible = visible;
        }
        state.flyout.destroy();
        state.arrow.destroy();
    }

    destroy() {
        this._settings.disconnect(this._changed);
        Main.layoutManager.disconnect(this._monitors);
        global.display.disconnect(this._focus);
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
        for (const box of [...this._boxes.keys()])
            this._release(box);
        this._stop();
    }
}
