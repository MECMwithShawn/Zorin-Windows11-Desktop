// Optional presentation layer. Never load user-provided CSS into Shell.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export function overlayCss(config) {
    if (config?.enabled !== true || !/^#[0-9a-f]{6}$/i.test(config.accent) ||
        typeof config.accent !== 'string' || !Number.isInteger(config.radius) ||
        config.radius < 0 || config.radius > 20 || ![28, 34, 40].includes(config.height))
        return '';
    const pad = (config.height - 20) / 2;
    let css = `.popup-menu-content { border-radius: ${config.radius}px; }
        .popup-menu .popup-menu-item { padding-top: ${pad}px; padding-bottom: ${pad}px; }`;
    if (['compact', 'large'].includes(config.osd)) {
        const large = config.osd === 'large';
        css += `.osd-window { border-radius: ${config.radius}px; padding: ${large ? 20 : 8}px; }
            .osd-window StIcon { icon-size: ${large ? 42 : 24}px; }
            .osd-window .level { min-width: ${large ? 230 : 128}px;
                -barlevel-height: ${large ? 8 : 4}px;
                -barlevel-active-background-color: ${config.accent}; }`;
    }
    return css;
}

// Zorin draws its taskbar colour and opacity inline. Add a translucent wash
// without changing those settings or the panel size on any monitor.
export function midnightCss(config) {
    if (!config || typeof config !== 'object' || Array.isArray(config))
        return '';
    const enabled = config.midnight_desktop === undefined
        ? config.midnight === undefined || config.midnight === true
        : config.midnight_desktop === true;
    if (!enabled)
        return '';
    const solid = config.enabled === true && config.material === 'solid';
    // Zorin also uses popup-menu-content on the Snap strip, outside a popup menu.
    const alpha = solid ? 1 : 0.96;
    return `
        .zorintaskbarPanel {
            box-shadow: inset 0 0 0 1px rgba(201,230,255,0.19);
            background-gradient-direction: vertical;
            background-gradient-start: rgba(35,60,83,0.39);
            background-gradient-end: rgba(25,42,59,0.52);
        }
        #panel .panel-button:hover, #panel .panel-button:active,
        #panel .panel-button:checked {
            background-color: rgba(255,255,255,0.10);
            color: #ffffff;
        }
        .popup-menu-content.snap-assistant,
        .selection-tile-preview .popup-window-preview-container,
        #preview-menu .zorin11-snap-group-card,
        .popup-menu .popup-menu-content, .quick-settings,
        .notification-banner, .osd-window, .switcher-list, .dash-background {
            background-color: rgba(32,52,72,${alpha});
            background-gradient-direction: vertical;
            background-gradient-start: rgba(35,60,83,${alpha});
            background-gradient-end: rgba(25,42,59,${alpha});
            border-color: rgba(201,230,255,0.27);
            color: #f4f7fb;
        }
        .popup-menu-content.snap-assistant .snap-assist-tile,
        #preview-menu .zorin11-snap-group-cell {
            background-color: #3d5062;
            border-color: #8199ad;
        }
        .popup-menu-content.snap-assistant .snap-assist-tile:hover {
            background-color: #60cdff;
            border-color: #bcecff;
        }
        .selection-tile-preview .popup-window-preview-container .window-caption,
        #preview-menu .zorin11-snap-group-card:hover,
        #preview-menu .zorin11-snap-group-card:focus {
            background-gradient-direction: none;
            background-color: #3d5062;
            box-shadow: inset 0 0 0 2px #60cdff;
        }
        .popup-menu .popup-menu-item, .quick-toggle, .calendar,
        .message-list .message, .osd-window StLabel { color: #f4f7fb; }
        .popup-menu .popup-menu-item:insensitive { color: #91a6c4; }
        .popup-menu .popup-menu-item:focus, .popup-menu .popup-menu-item:hover,
        .popup-menu .popup-menu-item:active, .quick-toggle:hover,
        .calendar .calendar-day-base:hover, .switcher-list .item-box:selected {
            background-color: #3d5062;
            color: #ffffff;
        }
        .quick-toggle:checked, .calendar .calendar-today,
        .calendar .calendar-day-base:selected {
            background-color: #60cdff;
            color: #041733;
        }
        .osd-window .level { -barlevel-active-background-color: #60cdff; }
    `;
}

export function nightAt(config, minute) {
    const {light, dark} = config;
    if (![light, dark].every(n => Number.isInteger(n) && n >= 0 && n < 1440) || light === dark)
        return null;
    return dark > light ? minute < light || minute >= dark : minute >= dark && minute < light;
}

export function matchingTheme(theme, night) {
    return /^Zorin[a-zA-Z]+-(Dark|Light)$/.test(theme)
        ? theme.replace(/-(Dark|Light)$/, night ? '-Dark' : '-Light') : null;
}

function optional(schema) {
    return Gio.SettingsSchemaSource.get_default().lookup(schema, true)
        ? new Gio.Settings({schema_id: schema}) : null;
}

export class AppearanceOverlay {
    constructor(context) {
        this._context = context;
        this._signals = [];
        this._alive = true;
        this._contrast = optional('org.gnome.desktop.a11y.interface');
        this._desktop = optional('org.gnome.desktop.interface');
        this._native = optional('com.zorin.desktop.auto-theme');
        this._file = Gio.File.new_for_path(GLib.build_filenamev(
            [GLib.get_home_dir(), '.config/zorin11-hub/ax-appearance.json']));
        const queue = () => {
            if (!this._reloadId)
                this._reloadId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 150, () => {
                    this._reloadId = 0;
                    this._reload();
                    return GLib.SOURCE_REMOVE;
                });
        };
        try {
            this._monitor = this._file.monitor_file(Gio.FileMonitorFlags.NONE, null);
            this._listen(this._monitor, 'changed', queue);
            this._listen(this._contrast, 'changed::high-contrast', queue);
            this._listen(this._native, 'changed::enabled', queue);
            this._listen(context, 'changed', () => {
                if (context.get_theme() !== this._theme && this._sheet)
                    queue();
            });
            const wallpaper = optional('org.gnome.desktop.background');
            for (const key of ['picture-uri', 'picture-uri-dark'])
                this._listen(wallpaper, 'changed::' + key, () => this._accent());
            this._listen(this._desktop, 'changed::color-scheme', () => this._accent());
            this._reload();
        } catch (error) {
            console.warn('Appearance preferences unavailable: ' + error.message);
        }
    }

    _listen(object, key, fn) {
        if (object)
            this._signals.push([object, object.connect(key, fn)]);
    }

    _accent() {
        if (!this._config?.enabled || this._config.wallpaper !== true || this._accentId)
            return;
        this._accentId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 450, () => {
            this._accentId = 0;
            if (this._config?.enabled && this._config.wallpaper === true) {
                const script = GLib.build_filenamev([GLib.get_home_dir(),
                    '.local/share/zorin11-hub/ax_appearance.py']);
                try {
                    Gio.Subprocess.new(['/usr/bin/python3', '-I', script, '--refresh-wallpaper'],
                        Gio.SubprocessFlags.NONE);
                } catch (e) {
                    console.warn('Wallpaper accent unavailable: ' + e.message);
                }
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    _clearStyle() {
        if (!this._sheet)
            return;
        const file = this._sheet;
        this._sheet = null;
        try {
            // A light, dark or accent change replaces the Shell theme, which copies this sheet.
            // Left there, every later theme would try to load the deleted file and fail.
            for (const theme of new Set([this._theme, this._context.get_theme()]))
                theme?.unload_stylesheet(file);
        } finally {
            file.delete(null);
        }
    }

    _render(css) {
        this._clearStyle();
        if (!css)
            return;
        const [file, stream] = Gio.File.new_tmp('axentra-appearance-XXXXXX');
        try {
            stream.get_output_stream().write_all(new TextEncoder().encode(css), null);
            stream.close(null);
            this._theme = this._context.get_theme();
            this._theme.load_stylesheet(file);
            this._sheet = file;
        } catch (error) {
            file.delete(null);
            throw error;
        }
    }

    _reload() {
        this._stopSchedule();
        this._config = null;
        try {
            if (!this._contrast?.get_boolean('high-contrast')) {
                if (!this._file.query_exists(null)) {
                    this._config = {};
                } else {
                    const [ok, bytes] = this._file.load_contents(null);
                    if (ok && bytes.length < 8192)
                        this._config = JSON.parse(new TextDecoder().decode(bytes));
                }
            }
        } catch (error) {
            console.warn('Ignoring invalid appearance configuration: ' + error.message);
        }
        try {
            this._render(midnightCss(this._config) + overlayCss(this._config));
        } catch (error) {
            console.warn('Appearance overlay unavailable: ' + error.message);
        }
        if (!this._desktop || this._native?.get_boolean('enabled'))
            return;
        const mode = this._config?.schedule;
        if (mode === 'clock') {
            const check = () => {
                const now = new Date();
                this._applyNight(nightAt(this._config, now.getHours()*60 + now.getMinutes()));
                return GLib.SOURCE_CONTINUE;
            };
            check();
            this._clockId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 30, check);
        } else if (mode === 'night-light') {
            const request = new Gio.Cancellable();
            this._request = request;
            Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                null, 'org.gnome.SettingsDaemon.Color', '/org/gnome/SettingsDaemon/Color',
                'org.gnome.SettingsDaemon.Color', request, (_source, result) => {
                    if (request !== this._request)
                        return;
                    try {
                        this._night = Gio.DBusProxy.new_for_bus_finish(result);
                        const check = () => this._applyNight(
                            this._night.get_cached_property('NightLightActive')?.deepUnpack());
                        this._nightId = this._night.connect('g-properties-changed', check);
                        check();
                    } catch (error) {
                        console.warn('Night Light unavailable: ' + error.message);
                    }
                });
        }
    }

    _applyNight(night) {
        if (typeof night !== 'boolean' || this._last === night || !this._alive)
            return;
        this._last = night;
        const system = this._desktop;
        const theme = matchingTheme(system.get_string('gtk-theme'), night);
        if (theme && GLib.file_test('/usr/share/themes/' + theme, GLib.FileTest.IS_DIR))
            system.set_string('gtk-theme', theme);
        system.set_string('color-scheme', night ? 'prefer-dark' : 'prefer-light');
    }

    _stopSchedule() {
        if (this._clockId)
            GLib.source_remove(this._clockId);
        this._clockId = 0;
        this._request?.cancel();
        this._request = null;
        if (this._nightId)
            this._night.disconnect(this._nightId);
        this._nightId = 0;
        this._night = null;
        this._last = null;
    }

    destroy() {
        this._alive = false;
        for (const [obj, id] of this._signals)
            obj.disconnect(id);
        this._signals = [];
        this._monitor?.cancel();
        if (this._reloadId)
            GLib.source_remove(this._reloadId);
        if (this._accentId)
            GLib.source_remove(this._accentId);
        this._stopSchedule();
        try {
            this._clearStyle();
        } catch (e) {
            console.warn('Could not remove appearance overlay: ' + e.message);
        }
    }
}
