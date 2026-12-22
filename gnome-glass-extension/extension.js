// App glass: the Claude and Codex windows show a little of the blurred desktop.
// A background-blur actor sits under the window's surfaces, and the surfaces (not
// the window actor, which the window manager animates) get a lower opacity.
// Other apps are never touched, so this does nothing until one is installed.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {OPACITY, BLUR, isGlassApp, enabledIn, wantsGlass} from './model.js';

const BLUR_NAME = 'zorin11-glass-blur';

export default class AppGlass extends Extension {
    enable() {
        this._tracked = new Map();
        this._waiting = new Map();
        this._contrast = new Gio.Settings({schema_id: 'org.gnome.desktop.a11y.interface'});
        this._contrastId = this._contrast.connect('changed::high-contrast', () => this._refreshAll());
        this._file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), 'zorin11-hub', 'desktop-glass.json']));
        this._read();
        try {
            this._monitor = this._file.monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
            this._monitorId = this._monitor.connect('changed', () => {
                this._read();
                this._refreshAll();
            });
        } catch (e) {
            logError(e, 'App glass: cannot watch its setting');
        }
        this._createdId = global.display.connect('window-created', (_d, win) => this._consider(win));
        for (const actor of global.get_window_actors())
            this._consider(actor.meta_window);
    }

    disable() {
        global.display.disconnect(this._createdId);
        this._contrast.disconnect(this._contrastId);
        this._contrast = null;
        if (this._monitor) {
            this._monitor.disconnect(this._monitorId);
            this._monitor.cancel();
            this._monitor = null;
        }
        for (const [win, ids] of this._waiting)
            ids.forEach(id => win.disconnect(id));
        this._waiting = null;
        for (const win of [...this._tracked.keys()])
            this._untrack(win);
        this._tracked = null;
        this._file = null;
    }

    _read() {
        let text = '';
        try {
            text = new TextDecoder().decode(this._file.load_contents(null)[1]);
        } catch {
            // Never changed in Settings.
        }
        this._enabled = enabledIn(text);
    }

    _stopWaiting(win) {
        this._waiting?.get(win)?.forEach(id => win.disconnect(id));
        this._waiting?.delete(win);
    }

    _consider(win) {
        if (!win || this._tracked.has(win) || this._waiting.has(win))
            return;
        const actor = win.get_compositor_private();
        if (!actor || !win.get_wm_class()) {
            // The class and the first frame can arrive after window-created.
            const retry = () => {
                this._stopWaiting(win);
                this._consider(win);
            };
            this._waiting.set(win, [win.connect('shown', retry), win.connect('notify::wm-class', retry),
                win.connect('unmanaged', () => this._stopWaiting(win))]);
            return;
        }
        if (!isGlassApp([win.get_wm_class(), win.get_wm_class_instance(), win.get_gtk_application_id()]))
            return;
        const effect = new Shell.BlurEffect({mode: Shell.BlurMode.BACKGROUND, radius: BLUR, brightness: 1.0});
        const blur = new Clutter.Actor({name: BLUR_NAME, reactive: false});
        blur.add_effect_with_name('blur', effect);
        actor.insert_child_below(blur, null);
        const entry = {win, actor, blur, ids: []};
        const on = (obj, signal, fn) => entry.ids.push([obj, obj.connect(signal, fn)]);
        on(actor, 'notify::mapped', () => this._syncRedraw());
        on(win, 'size-changed', () => this._layout(entry));
        on(win, 'position-changed', () => this._layout(entry));
        for (const property of ['fullscreen', 'skip-taskbar', 'window-type'])
            on(win, `notify::${property}`, () => this._apply(entry));
        // Wayland clients can replace their surface actors; restyle new ones.
        on(actor, 'child-added', () => this._apply(entry));
        on(actor, 'destroy', () => this._untrack(win));
        this._tracked.set(win, entry);
        this._layout(entry);
        this._apply(entry);
    }

    _layout(entry) {
        const frame = entry.win.get_frame_rect();
        const buffer = entry.win.get_buffer_rect();
        entry.blur.set_position(frame.x - buffer.x, frame.y - buffer.y);
        entry.blur.set_size(frame.width, frame.height);
    }

    // The app's own surfaces, without our blur or Shell decorations.
    _surfaces(entry) {
        return entry.actor.get_children().filter(child => child !== entry.blur && !(child instanceof St.Widget));
    }

    _apply(entry) {
        const {win, blur} = entry;
        blur.visible = wantsGlass({
            enabled: this._enabled, contrast: this._contrast.get_boolean('high-contrast'),
            type: win.get_window_type(), skipTaskbar: win.is_skip_taskbar(), fullscreen: win.is_fullscreen(),
        });
        const opacity = blur.visible ? OPACITY : 255;
        for (const child of this._surfaces(entry)) {
            if (child.opacity !== opacity)
                child.opacity = opacity;
        }
        this._syncRedraw();
    }

    // Partial redraws leave patches of a different shade in the blur, so ask for
    // whole frames, but only while a glass window is on screen.
    _syncRedraw() {
        const needed = [...this._tracked.values()].some(e => e.actor.mapped && e.blur.visible);
        const flag = Clutter.DrawDebugFlag.DISABLE_CLIPPED_REDRAWS;
        if (needed && !(Meta.get_clutter_debug_flags()[1] & flag)) {
            Meta.add_clutter_debug_flags(0, flag, 0);
            this._ownsRedrawFlag = true;
        } else if (!needed && this._ownsRedrawFlag) {
            Meta.remove_clutter_debug_flags(0, flag, 0);
            this._ownsRedrawFlag = false;
        }
    }

    _refreshAll() {
        for (const entry of this._tracked.values())
            this._apply(entry);
    }

    _untrack(win) {
        const entry = this._tracked?.get(win);
        if (!entry)
            return;
        this._tracked.delete(win);
        for (const [obj, id] of entry.ids) {
            try {
                obj.disconnect(id);
            } catch {
                // Already gone with its window.
            }
        }
        for (const child of this._surfaces(entry))
            child.opacity = 255;
        entry.blur.destroy();
        this._syncRedraw();
    }
}
